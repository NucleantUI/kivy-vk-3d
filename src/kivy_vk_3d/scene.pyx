# cython: annotation_typing=False
# Docstrings: scene.pyi.

from cpython.buffer cimport PyBUF_SIMPLE, PyBuffer_Release, PyObject_GetBuffer
from libc.math cimport M_PI, asin, atan, atan2, cos, fabs, sin, sqrt, tan
from libc.stdint cimport uint16_t, uint32_t
from libc.string cimport memcpy, memset

import struct
from array import array
from math import pi as _PI
from os import PathLike, fspath
from pathlib import Path
from weakref import WeakSet, ref

from kivy.resources import resource_find

from kivy.graphics.instructions cimport Canvas
from kivy_vk.graphics.vk_instructions cimport (
    ShaderBuffer, VkCanvas, VkImage, VkShader)
from kivy_vk.graphics.vulkan_backend.vkgl_direct cimport *
from kivy_vk.graphics.vulkan_backend.vulkan_context cimport vulkan_direct_table

from kivy_vk_3d._spirv import class_inputs, interface

__all__ = (
    'Camera', 'Geometry', 'Look', 'Material', 'Node', 'Scene3D',
    'VERTEX_SIZE', 'SHIPPED_SHADERS')


cdef const vkgl_direct_api *_api = \
    <const vkgl_direct_api *>vulkan_direct_table()

# The standard vertex, as gltf_shim.h has it: position, normal, texture
# coordinate, colour.
cdef enum:
    _VERTEX_SIZE = 36
    _VERTEX_POSITION = 0
    _VERTEX_NORMAL = 12
    _VERTEX_TEXCOORD = 24
    _VERTEX_COLOR = 32

VERTEX_SIZE = _VERTEX_SIZE

# What a material's vertex stage may read of a vertex, by the name of the
# parameter of its `vertex`: where it is in the vertex, and Vulkan's format
# for it (3 floats, 2 floats, 4 bytes as 0 to 1).
cdef dict _ATTRIBUTES = {
    'position': (_VERTEX_POSITION, 106),
    'normal': (_VERTEX_NORMAL, 106),
    'texcoord': (_VERTEX_TEXCOORD, 103),
    'color': (_VERTEX_COLOR, 37),
}
# The class of kivy_vk_3d.shaders the scene writes at every draw, as PySpirv
# names it in a module: with the module that defines it in front.
cdef str _PLACEMENT = 'kivy_vk_3d.shaders.surface.Placement'

# Vulkan's own numbers (VkPrimitiveTopology, VkBlendFactor then VkBlendOp
# for colour and for alpha, VkCullModeFlags, VkFrontFace, VkCompareOp).
cdef dict _MODES = {
    'points': 0, 'lines': 1, 'line_strip': 2, 'triangles': 3,
    'triangle_strip': 4}
cdef dict _BLENDS = {
    'alpha': (6, 7, 0, 1, 7, 0),
    'premultiplied': (1, 7, 0, 1, 7, 0),
    'add': (1, 1, 0, 1, 1, 0),
}
cdef int _CULL_BACK = 2
cdef int _COMPARE_LESS_OR_EQUAL = 3
# The world's front faces are counter-clockwise, as glTF has them, and they
# still are for Vulkan after y was turned over for its clip space: Vulkan
# names the way round as it is seen with y up. Settled by drawing, not by
# reasoning: tests/test_scene.py has the triangle that says so.
cdef int _FRONT_FACE = 0

SHIPPED_SHADERS = ('textured', 'relief', 'unlit')

cdef object _SHADERS = Path(__file__).resolve().parent / 'shaders'
cdef dict _stages = {}
cdef object _white = None


cdef str _error():
    return _api.last_error().decode('utf-8', 'replace')


# MARK: - Numbers
#
# A matrix is 16 doubles, a column after the other, as glTF and Vulkan have
# them. A quaternion is x, y, z, w.

cdef void _identity(double *m) noexcept nogil:
    memset(m, 0, 16 * sizeof(double))
    m[0] = m[5] = m[10] = m[15] = 1.


cdef void _multiply(const double *a, const double *b, double *out) noexcept nogil:
    # a * b: b is done first. `out` is neither of them.
    cdef int column, row
    for column in range(4):
        for row in range(4):
            out[column * 4 + row] = (
                a[row] * b[column * 4] +
                a[4 + row] * b[column * 4 + 1] +
                a[8 + row] * b[column * 4 + 2] +
                a[12 + row] * b[column * 4 + 3])


cdef void _compose(
        const double *position, const double *q, const double *scale,
        double *m) noexcept nogil:
    cdef double x = q[0], y = q[1], z = q[2], w = q[3]
    m[0] = (1. - 2. * (y * y + z * z)) * scale[0]
    m[1] = (2. * (x * y + z * w)) * scale[0]
    m[2] = (2. * (x * z - y * w)) * scale[0]
    m[3] = 0.
    m[4] = (2. * (x * y - z * w)) * scale[1]
    m[5] = (1. - 2. * (x * x + z * z)) * scale[1]
    m[6] = (2. * (y * z + x * w)) * scale[1]
    m[7] = 0.
    m[8] = (2. * (x * z + y * w)) * scale[2]
    m[9] = (2. * (y * z - x * w)) * scale[2]
    m[10] = (1. - 2. * (x * x + y * y)) * scale[2]
    m[11] = 0.
    m[12] = position[0]
    m[13] = position[1]
    m[14] = position[2]
    m[15] = 1.


cdef void _cross(const double *a, const double *b, double *out) noexcept nogil:
    out[0] = a[1] * b[2] - a[2] * b[1]
    out[1] = a[2] * b[0] - a[0] * b[2]
    out[2] = a[0] * b[1] - a[1] * b[0]


cdef double _dot(const double *a, const double *b) noexcept nogil:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


cdef bint _normalize(double *v) noexcept nogil:
    # False for what has no direction, which is left as it is.
    cdef double length = sqrt(_dot(v, v))
    if length < 1e-12:
        return False
    v[0] /= length
    v[1] /= length
    v[2] /= length
    return True


cdef bint _normal_matrix(const double *m, float *out) noexcept nogil:
    # The inverse of the matrix's 3 x 3, transposed, as a 4 x 4 of floats:
    # what takes a normal where the matrix takes the surface. True when the
    # matrix is a mirror.
    cdef double columns[9]
    cdef double determinant
    cdef int index
    _cross(&m[4], &m[8], &columns[0])
    _cross(&m[8], &m[0], &columns[3])
    _cross(&m[0], &m[4], &columns[6])
    determinant = _dot(&m[0], &columns[0])
    memset(out, 0, 16 * sizeof(float))
    out[15] = 1.
    if fabs(determinant) < 1e-30:
        # Flat: nothing of it is seen, and nothing is divided by.
        out[0] = out[5] = out[10] = 1.
        return False
    for index in range(3):
        out[index] = <float>(columns[index] / determinant)
        out[4 + index] = <float>(columns[3 + index] / determinant)
        out[8 + index] = <float>(columns[6 + index] / determinant)
    return determinant < 0.


cdef void _quaternion_multiply(
        const double *a, const double *b, double *out) noexcept nogil:
    # a * b: b turns first.
    out[0] = a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1]
    out[1] = a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0]
    out[2] = a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3]
    out[3] = a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]


cdef void _quaternion_of_degrees(const double *degrees, double *q) noexcept nogil:
    # Round x, then round y, then round z.
    cdef double half
    cdef double x[4]
    cdef double y[4]
    cdef double z[4]
    cdef double zy[4]
    half = degrees[0] * M_PI / 360.
    x[0] = sin(half); x[1] = 0.; x[2] = 0.; x[3] = cos(half)
    half = degrees[1] * M_PI / 360.
    y[0] = 0.; y[1] = sin(half); y[2] = 0.; y[3] = cos(half)
    half = degrees[2] * M_PI / 360.
    z[0] = 0.; z[1] = 0.; z[2] = sin(half); z[3] = cos(half)
    _quaternion_multiply(z, y, zy)
    _quaternion_multiply(zy, x, q)


cdef void _degrees_of_quaternion(const double *q, double *degrees) noexcept nogil:
    cdef double x = q[0], y = q[1], z = q[2], w = q[3]
    cdef double sine = 2. * (w * y - z * x)
    if sine > 1.:
        sine = 1.
    elif sine < -1.:
        sine = -1.
    degrees[0] = atan2(2. * (w * x + y * z), 1. - 2. * (x * x + y * y)) \
        * 180. / M_PI
    degrees[1] = asin(sine) * 180. / M_PI
    degrees[2] = atan2(2. * (w * z + x * y), 1. - 2. * (y * y + z * z)) \
        * 180. / M_PI


cdef void _look_at(
        const double *eye, const double *target, const double *up,
        double *m) noexcept nogil:
    # The world as the camera sees it: the camera at the origin, looking
    # along -z, with x to its right and y up.
    cdef double forward[3]
    cdef double side[3]
    cdef double above[3]
    cdef double other[3]
    forward[0] = target[0] - eye[0]
    forward[1] = target[1] - eye[1]
    forward[2] = target[2] - eye[2]
    if not _normalize(forward):
        forward[0] = 0.; forward[1] = 0.; forward[2] = -1.
    _cross(forward, up, side)
    if not _normalize(side):
        # Looking along `up`: any other direction says which way is up.
        other[0] = 0.; other[1] = 0.; other[2] = 1.
        if fabs(forward[2]) > .9:
            other[0] = 1.; other[2] = 0.
        _cross(forward, other, side)
        _normalize(side)
    _cross(side, forward, above)
    m[0] = side[0]; m[1] = above[0]; m[2] = -forward[0]; m[3] = 0.
    m[4] = side[1]; m[5] = above[1]; m[6] = -forward[1]; m[7] = 0.
    m[8] = side[2]; m[9] = above[2]; m[10] = -forward[2]; m[11] = 0.
    m[12] = -_dot(side, eye)
    m[13] = -_dot(above, eye)
    m[14] = _dot(forward, eye)
    m[15] = 1.


cdef void _perspective(
        double fov, double aspect, double near, double far,
        double *m) noexcept nogil:
    # Into Vulkan's clip space: y down, depth 0 at `near` and 1 at `far`.
    cdef double focal = 1. / tan(fov * M_PI / 360.)
    memset(m, 0, 16 * sizeof(double))
    m[0] = focal / aspect
    m[5] = -focal
    m[10] = far / (near - far)
    m[11] = -1.
    m[14] = near * far / (near - far)


cdef void _orthographic(
        double height, double aspect, double near, double far,
        double *m) noexcept nogil:
    memset(m, 0, 16 * sizeof(double))
    m[0] = 2. / (height * aspect)
    m[5] = -2. / height
    m[10] = 1. / (near - far)
    m[14] = near / (near - far)
    m[15] = 1.


cdef void _transform(const double *m, const double *point, double *out) noexcept nogil:
    cdef int row
    for row in range(3):
        out[row] = m[row] * point[0] + m[4 + row] * point[1] + \
            m[8 + row] * point[2] + m[12 + row]


cdef int _three(value, double *out, str what) except -1:
    cdef int index
    if len(value) != 3:
        raise ValueError('{} is 3 numbers, not {!r}'.format(what, value))
    for index in range(3):
        out[index] = value[index]
    return 0


cdef tuple _matrix_tuple(const double *m):
    return tuple([m[index] for index in range(16)])


# MARK: - Camera

cdef class Camera:
    def __cinit__(self):
        self._position[0] = 0.; self._position[1] = 0.; self._position[2] = 5.
        self._target[0] = 0.; self._target[1] = 0.; self._target[2] = 0.
        self._up[0] = 0.; self._up[1] = 1.; self._up[2] = 0.
        self._fov = 50.
        self._near = .1
        self._far = 1000.
        self._height = 10.
        self._orthographic = False

    def __init__(
            self, position=(0., 0., 5.), target=(0., 0., 0.), *,
            up=(0., 1., 0.), fov=50., near=.1, far=1000.,
            orthographic=False, height=10.):
        self._scenes = WeakSet()
        self.position = position
        self.target = target
        self.up = up
        self.fov = fov
        self.near = near
        self.far = far
        self.height = height
        self.orthographic = orthographic

    cdef void _changed(self):
        for scene in tuple(self._scenes):
            scene.flag_update()

    cdef void _view(self, double *out) noexcept:
        _look_at(self._position, self._target, self._up, out)

    cdef void _projection(self, double aspect, double *out) noexcept:
        if aspect <= 0.:
            aspect = 1.
        if self._orthographic:
            _orthographic(self._height, aspect, self._near, self._far, out)
        else:
            _perspective(self._fov, aspect, self._near, self._far, out)

    @property
    def position(self):
        return (self._position[0], self._position[1], self._position[2])

    @position.setter
    def position(self, value):
        _three(value, self._position, 'Camera: position')
        self._changed()

    @property
    def target(self):
        return (self._target[0], self._target[1], self._target[2])

    @target.setter
    def target(self, value):
        _three(value, self._target, 'Camera: target')
        self._changed()

    @property
    def up(self):
        return (self._up[0], self._up[1], self._up[2])

    @up.setter
    def up(self, value):
        cdef double up[3]
        _three(value, up, 'Camera: up')
        if not _normalize(up):
            raise ValueError('Camera: up is a direction, not {!r}'.format(
                value))
        memcpy(self._up, up, sizeof(up))
        self._changed()

    @property
    def fov(self):
        return self._fov

    @fov.setter
    def fov(self, value):
        if not 0. < value < 180.:
            raise ValueError(
                'Camera: fov is between 0 and 180 degrees, not {!r}'.format(
                    value))
        self._fov = value
        self._changed()

    @property
    def near(self):
        return self._near

    @near.setter
    def near(self, value):
        if not value > 0.:
            raise ValueError('Camera: near is more than 0, not {!r}'.format(
                value))
        self._near = value
        self._changed()

    @property
    def far(self):
        return self._far

    @far.setter
    def far(self, value):
        if not value > 0.:
            raise ValueError('Camera: far is more than 0, not {!r}'.format(
                value))
        self._far = value
        self._changed()

    @property
    def height(self):
        return self._height

    @height.setter
    def height(self, value):
        if not value > 0.:
            raise ValueError(
                'Camera: height is more than 0, not {!r}'.format(value))
        self._height = value
        self._changed()

    @property
    def orthographic(self):
        return bool(self._orthographic)

    @orthographic.setter
    def orthographic(self, value):
        self._orthographic = bool(value)
        self._changed()

    @property
    def distance(self):
        cdef double away[3]
        cdef int index
        for index in range(3):
            away[index] = self._position[index] - self._target[index]
        return sqrt(_dot(away, away))

    @property
    def direction(self):
        cdef double forward[3]
        cdef int index
        for index in range(3):
            forward[index] = self._target[index] - self._position[index]
        if not _normalize(forward):
            return (0., 0., -1.)
        return (forward[0], forward[1], forward[2])

    def look_at(self, target, up=None):
        _three(target, self._target, 'Camera: target')
        if up is not None:
            self.up = up
        else:
            self._changed()

    def frame(self, bounds, direction=None, margin=1.2, aspect=1.):
        cdef double low[3]
        cdef double high[3]
        cdef double toward[3]
        cdef double radius = 0.
        cdef double away, half
        cdef int index
        if bounds is None:
            return
        _three(bounds[0], low, 'Camera: the low corner of the bounds')
        _three(bounds[1], high, 'Camera: the high corner of the bounds')
        if direction is None:
            for index in range(3):
                toward[index] = self._target[index] - self._position[index]
        else:
            _three(direction, toward, 'Camera: direction')
        if not _normalize(toward):
            toward[0] = 0.; toward[1] = 0.; toward[2] = -1.
        for index in range(3):
            self._target[index] = (low[index] + high[index]) * .5
            radius += (high[index] - low[index]) ** 2
        radius = max(sqrt(radius) * .5, 1e-6) * margin
        # A picture that is taller than wide has less room across than
        # up: the ball round the bounds has to fit there.
        cdef double narrow = aspect if 0. < aspect < 1. else 1.
        if self._orthographic:
            self._height = radius * 2. / narrow
            away = radius * 2. + self._near
        else:
            half = atan(tan(self._fov * M_PI / 360.) * narrow)
            away = radius / sin(half)
        for index in range(3):
            self._position[index] = self._target[index] - toward[index] * away
        if away + radius > self._far * .9:
            self._far = (away + radius) * 2.
        if away - radius < self._near * 2. and away - radius > 0.:
            self._near = max((away - radius) * .5, 1e-4)
        self._changed()

    def view_matrix(self):
        cdef double m[16]
        self._view(m)
        return _matrix_tuple(m)

    def projection_matrix(self, aspect=1.):
        cdef double m[16]
        self._projection(aspect, m)
        return _matrix_tuple(m)

    def project(self, point, aspect=1.):
        cdef double view[16]
        cdef double projection[16]
        cdef double both[16]
        cdef double at[3]
        cdef double x, y, z, w
        _three(point, at, 'Camera: a point')
        self._view(view)
        self._projection(aspect, projection)
        _multiply(projection, view, both)
        x = both[0] * at[0] + both[4] * at[1] + both[8] * at[2] + both[12]
        y = both[1] * at[0] + both[5] * at[1] + both[9] * at[2] + both[13]
        z = both[2] * at[0] + both[6] * at[1] + both[10] * at[2] + both[14]
        w = both[3] * at[0] + both[7] * at[1] + both[11] * at[2] + both[15]
        if w == 0.:
            return None
        # y up, as Kivy counts: the camera's own clip space has it down.
        return ((x / w + 1.) * .5, (1. - y / w) * .5, z / w)

    def __repr__(self):
        return '<Camera at {} looking at {}>'.format(
            self.position, self.target)


# MARK: - Geometry

cdef bytes _pack_vertices(list vertices):
    # (position, normal, texcoord, colour) of each vertex into the standard
    # vertex. A colour is 4 numbers from 0 to 1.
    cdef bytearray data = bytearray(len(vertices) * _VERTEX_SIZE)
    cdef Py_ssize_t index = 0
    pack = struct.Struct('<3f3f2f4B').pack_into
    for position, normal, texcoord, color in vertices:
        pack(
            data, index * _VERTEX_SIZE, position[0], position[1],
            position[2], normal[0], normal[1], normal[2], texcoord[0],
            texcoord[1],
            *[min(max(int(round(part * 255.)), 0), 255) for part in color])
        index += 1
    return bytes(data)


cdef tuple _WHITE = (1., 1., 1., 1.)

# The faces of a box: the way out, the way to the right and the way up, as
# seen from outside. right x up is the way out, so the corners go round
# counter-clockwise.
cdef tuple _BOX_FACES = (
    ((1., 0., 0.), (0., 0., -1.), (0., 1., 0.)),
    ((-1., 0., 0.), (0., 0., 1.), (0., 1., 0.)),
    ((0., 1., 0.), (1., 0., 0.), (0., 0., -1.)),
    ((0., -1., 0.), (1., 0., 0.), (0., 0., 1.)),
    ((0., 0., 1.), (1., 0., 0.), (0., 1., 0.)),
    ((0., 0., -1.), (-1., 0., 0.), (0., 1., 0.)),
)

# The corners of a face from the bottom left, counter-clockwise: how far
# right, how far up, and where of the picture that is (its top is 0).
cdef tuple _CORNERS = (
    (-1., -1., 0., 1.), (1., -1., 1., 1.), (1., 1., 1., 0.),
    (-1., 1., 0., 0.))


cdef class Geometry:
    def __cinit__(self):
        self._has_vertices = False
        self._has_indices = False

    def __init__(self, vertices, indices=None, mode='triangles'):
        if mode not in _MODES:
            raise ValueError('Geometry: mode is one of {}'.format(
                ', '.join(_MODES)))
        self._mode = mode
        self._topology = _MODES[mode]
        PyObject_GetBuffer(vertices, &self._vertex_view, PyBUF_SIMPLE)
        self._has_vertices = True
        if self._vertex_view.len == 0 or \
                self._vertex_view.len % _VERTEX_SIZE:
            raise ValueError(
                'Geometry: {} bytes of vertices, which are {} bytes '
                'each'.format(self._vertex_view.len, _VERTEX_SIZE))
        self._vertex_count = <int>(self._vertex_view.len // _VERTEX_SIZE)
        self._index_size = 0
        self._count = self._vertex_count
        if indices is not None:
            PyObject_GetBuffer(indices, &self._index_view, PyBUF_SIMPLE)
            self._has_indices = True
            # 16-bit numbers when what holds them says so; else 32-bit.
            self._index_size = 2 if self._index_view.itemsize == 2 else 4
            if self._index_view.len == 0 or \
                    self._index_view.len % self._index_size:
                raise ValueError(
                    'Geometry: {} bytes of indices, which are {} bytes '
                    'each'.format(self._index_view.len, self._index_size))
            self._count = <int>(self._index_view.len // self._index_size)
        self._check()

    def __dealloc__(self):
        if self._has_vertices:
            PyBuffer_Release(&self._vertex_view)
            self._has_vertices = False
        if self._has_indices:
            PyBuffer_Release(&self._index_view)
            self._has_indices = False

    cdef int _check(self) except -1:
        # Every index names a vertex that is there; and where the vertices
        # are, for whoever aims a camera at them.
        cdef const char *vertices = <const char *>self._vertex_view.buf
        cdef const char *indices
        cdef float position[3]
        cdef uint32_t wide
        cdef uint16_t narrow
        cdef int index, axis
        for index in range(self._vertex_count):
            memcpy(position, vertices + <Py_ssize_t>index * _VERTEX_SIZE,
                   sizeof(position))
            for axis in range(3):
                if index == 0 or position[axis] < self._low[axis]:
                    self._low[axis] = position[axis]
                if index == 0 or position[axis] > self._high[axis]:
                    self._high[axis] = position[axis]
        if self._has_indices:
            indices = <const char *>self._index_view.buf
            for index in range(self._count):
                if self._index_size == 2:
                    memcpy(&narrow, indices + <Py_ssize_t>index * 2, 2)
                    wide = narrow
                else:
                    memcpy(&wide, indices + <Py_ssize_t>index * 4, 4)
                if wide >= <uint32_t>self._vertex_count:
                    raise ValueError(
                        'Geometry: index {} names vertex {}, and there are '
                        '{}'.format(index, wide, self._vertex_count))
        return 0

    @property
    def vertices(self):
        return <object>self._vertex_view.obj

    @property
    def indices(self):
        if not self._has_indices:
            return None
        return <object>self._index_view.obj

    @property
    def vertex_count(self):
        return self._vertex_count

    @property
    def count(self):
        return self._count

    @property
    def index_size(self):
        return self._index_size

    @property
    def mode(self):
        return self._mode

    @property
    def bounds(self):
        return (
            (self._low[0], self._low[1], self._low[2]),
            (self._high[0], self._high[1], self._high[2]))

    @staticmethod
    def from_arrays(
            positions, normals=None, texcoords=None, colors=None,
            indices=None, mode='triangles'):
        cdef Py_ssize_t count = len(positions) // 3
        cdef Py_ssize_t index, at
        cdef list vertices = []
        cdef list made = None
        cdef double a[3]
        cdef double b[3]
        cdef double c[3]
        cdef double u[3]
        cdef double v[3]
        cdef double n[3]
        cdef int axis
        if count == 0 or len(positions) % 3:
            raise ValueError(
                'Geometry: positions are 3 numbers a vertex, and there are '
                '{} numbers'.format(len(positions)))
        for given, each, what in (
                (normals, 3, 'normals'), (texcoords, 2, 'texcoords'),
                (colors, 4, 'colors')):
            if given is not None and len(given) != count * each:
                raise ValueError(
                    'Geometry: {} are {} numbers a vertex: {} for {} '
                    'vertices, not {}'.format(
                        what, each, count * each, count, len(given)))
        if indices is not None:
            indices = [int(number) for number in indices]
            for number in indices:
                if not 0 <= number < count:
                    raise ValueError(
                        'Geometry: an index names vertex {}, and there are '
                        '{}'.format(number, count))
        if normals is None:
            # From the triangles: each vertex gets the sum of the normals
            # of the triangles it is in, each as large as its triangle.
            made = [0.] * (count * 3)
            order = indices if indices is not None else range(count)
            if mode == 'triangles':
                triangles = [
                    (order[at], order[at + 1], order[at + 2])
                    for at in range(0, len(order) - 2, 3)]
            elif mode == 'triangle_strip':
                triangles = [
                    (order[at + 1], order[at], order[at + 2]) if at & 1
                    else (order[at], order[at + 1], order[at + 2])
                    for at in range(len(order) - 2)]
            else:
                triangles = []
            for first, second, third in triangles:
                for axis in range(3):
                    a[axis] = positions[first * 3 + axis]
                    b[axis] = positions[second * 3 + axis]
                    c[axis] = positions[third * 3 + axis]
                    u[axis] = b[axis] - a[axis]
                    v[axis] = c[axis] - a[axis]
                _cross(u, v, n)
                for corner in (first, second, third):
                    for axis in range(3):
                        made[corner * 3 + axis] += n[axis]
            for index in range(count):
                for axis in range(3):
                    n[axis] = made[index * 3 + axis]
                if not _normalize(n):
                    n[0] = 0.; n[1] = 0.; n[2] = 1.
                for axis in range(3):
                    made[index * 3 + axis] = n[axis]
            normals = made
        for index in range(count):
            vertices.append((
                positions[index * 3:index * 3 + 3],
                normals[index * 3:index * 3 + 3],
                texcoords[index * 2:index * 2 + 2]
                if texcoords is not None else (0., 0.),
                colors[index * 4:index * 4 + 4]
                if colors is not None else _WHITE))
        return Geometry(
            _pack_vertices(vertices),
            array('I', indices) if indices is not None else None, mode)

    @staticmethod
    def box(size=1.):
        cdef list vertices = []
        cdef list indices = []
        cdef int face, first
        if isinstance(size, (int, float)):
            size = (size, size, size)
        if len(size) != 3:
            raise ValueError(
                'Geometry: the size of a box is a number or 3, not '
                '{!r}'.format(size))
        half = [part * .5 for part in size]
        for face in range(6):
            out, right, up = _BOX_FACES[face]
            first = len(vertices)
            for across, along, u, v in _CORNERS:
                vertices.append((
                    [(out[axis] + right[axis] * across + up[axis] * along)
                     * half[axis] for axis in range(3)],
                    out, (u, v), _WHITE))
            indices += [
                first, first + 1, first + 2, first, first + 2, first + 3]
        return Geometry(_pack_vertices(vertices), array('H', indices))

    @staticmethod
    def plane(width=1., height=1.):
        cdef list vertices = []
        for across, along, u, v in _CORNERS:
            vertices.append((
                (across * width * .5, along * height * .5, 0.),
                (0., 0., 1.), (u, v), _WHITE))
        return Geometry(
            _pack_vertices(vertices), array('H', (0, 1, 2, 0, 2, 3)))

    @staticmethod
    def sphere(radius=.5, segments=32, rings=16):
        cdef list vertices = []
        cdef list indices = []
        cdef int ring, segment, first, below
        cdef double down, around
        if segments < 3 or rings < 2:
            raise ValueError(
                'Geometry: a sphere has 3 segments and 2 rings or more')
        if (rings + 1) * (segments + 1) > 65536:
            raise ValueError('Geometry: a sphere of that many vertices')
        for ring in range(rings + 1):
            # From the top down, and round from +z towards +x.
            down = _PI * ring / rings
            for segment in range(segments + 1):
                around = 2. * _PI * segment / segments
                normal = (
                    sin(down) * sin(around), cos(down),
                    sin(down) * cos(around))
                vertices.append((
                    [part * radius for part in normal], normal,
                    (<double>segment / segments, <double>ring / rings),
                    _WHITE))
        for ring in range(rings):
            for segment in range(segments):
                first = ring * (segments + 1) + segment
                below = first + segments + 1
                # The top and the bottom rows are triangles: the other
                # half of each square there has no size.
                if ring != rings - 1:
                    indices += [first, below, below + 1]
                if ring != 0:
                    indices += [first, below + 1, first + 1]
        return Geometry(_pack_vertices(vertices), array('H', indices))

    def __repr__(self):
        return '<Geometry: {} vertices, {} {}>'.format(
            self._vertex_count, self._count,
            'indices' if self._has_indices else 'drawn', )


# MARK: - Material

class Look:
    def __init__(
            self, emissive=(0., 0., 0.), cutoff=0., blended=False, bump=1.,
            height=.02, parallax=0, mapped=False, raised=False):
        self.emissive = emissive
        self.cutoff = cutoff
        self.blended = blended
        self.bump = bump
        self.height = height
        self.parallax = parallax
        self.mapped = mapped
        self.raised = raised

    def packed_size(self):
        return 48

    def pack(self, buffer):
        emissive = self.emissive
        raised = self.raised
        buffer.pack_floats((
            emissive[0], emissive[1], emissive[2], 0.,
            1. if self.blended else 0., self.cutoff, 0., 0.,
            self.bump if self.mapped else 0.,
            self.height if raised else 0.,
            max(float(self.parallax), 0.) if raised else 0., 0.))

    def copy(self):
        return Look(
            tuple(self.emissive), self.cutoff, self.blended, self.bump,
            self.height, self.parallax, self.mapped, self.raised)

    def __repr__(self):
        return (
            'Look(emissive={!r}, cutoff={!r}, blended={!r}, bump={!r}, '
            'height={!r}, parallax={!r})'.format(
                tuple(self.emissive), self.cutoff, self.blended, self.bump,
                self.height, self.parallax))


cdef bytes _stage(str name):
    # A shader that comes with the library, read once.
    cdef bytes data = _stages.get(name)
    if data is None:
        path = _SHADERS / (name + '.spv')
        try:
            data = path.read_bytes()
        except OSError as error:
            raise RuntimeError(
                'kivy_vk_3d: its shader {} is missing ({}). In a checkout, '
                'tools/build_shaders.py writes it.'.format(
                    path.name, error)) from None
        _stages[name] = data
    return data


cdef bytes _module(shader):
    # The SPIR-V of a material: both of its stages.
    if isinstance(shader, str) and shader in SHIPPED_SHADERS:
        return _stage(shader)
    if isinstance(shader, (bytes, bytearray, memoryview)):
        return bytes(shader)
    if isinstance(shader, (str, PathLike)):
        path = fspath(shader)
        if path.endswith('.py'):
            from kivy_vk_3d.compile import compile_material
            return compile_material(resource_find(path) or path)
        try:
            with open(resource_find(path) or path, 'rb') as file:
                return file.read()
        except OSError as error:
            raise ValueError(
                'Material: "{}" is neither a shader that comes with the '
                'library ({}) nor a file that can be read: {}'.format(
                    path, ', '.join(SHIPPED_SHADERS), error)) from None
    raise TypeError(
        'Material: a shader is a name, a path or SPIR-V as bytes, not '
        '{}'.format(type(shader).__name__))


cdef VkImage _white_image():
    # One white pixel, for every material that has it at the moment.
    global _white
    cdef VkImage image = _white() if _white is not None else None
    if image is None:
        image = VkImage(1, 1)
        image.clear((1., 1., 1., 1.))
        _white = ref(image)
    return image


cdef class Material:
    def __init__(
            self, shader='textured', *, input=None, textures=None,
            color=(1., 1., 1., 1.), blend=None, double_sided=False,
            depth_test=True, depth_write=None, point_size=1.,
            animated=False, name=''):
        cdef dict resource
        cdef dict blocks = {}
        cdef int placement = -1
        cdef int own = -1
        self.name = name
        self._source = shader
        self._module = _module(shader)
        try:
            attributes = interface(self._module, 'vertex_main')[0]
            interface(self._module, 'fragment_main')
            classes = class_inputs(self._module)
        except ValueError as error:
            raise ValueError(
                'Material: {} (a material is a PySpirv shader with a '
                '`vertex` and a `fragment`, compiled with target = '
                '"graphics")'.format(error)) from None

        # What the vertex stage reads of a vertex, by name.
        self._attribute_count = 0
        for attribute, location in sorted(
                attributes.items(), key=lambda item: item[1]):
            if attribute not in _ATTRIBUTES:
                raise ValueError(
                    'Material: its `vertex` takes `{}`, which a vertex '
                    'here does not have: only {}. (A misspelled input is '
                    'taken for one too.)'.format(
                        attribute, ', '.join(_ATTRIBUTES)))
            self._attributes[self._attribute_count].location = location
            self._attributes[self._attribute_count].offset = \
                _ATTRIBUTES[attribute][0]
            self._attributes[self._attribute_count].format = \
                _ATTRIBUTES[attribute][1]
            self._attribute_count += 1
        if 'position' not in attributes:
            raise ValueError(
                'Material: its `vertex` takes no `position`, so it places '
                'nothing. It takes what it needs of a vertex and the '
                'scene\'s Placement, as the `vertex` of kivy_vk_3d.shaders '
                'does, which a material can take as it is: from '
                'kivy_vk_3d.shaders import Surface, vertex')

        if input is None and isinstance(shader, str) and \
                shader in SHIPPED_SHADERS:
            input = Look()
        self._shader = VkShader(self._module, animated=animated)

        # The scene's buffer and the material's own, told apart by the
        # class each holds: which binding a class has depends on what else
        # the shader takes.
        for resource in self._shader.resources:
            if resource['kind'] in ('storage_block', 'uniform_block'):
                blocks[resource['binding']] = resource
        for binding in sorted(classes):
            if binding not in blocks:
                continue
            if classes[binding] == _PLACEMENT:
                placement = binding
            elif own < 0:
                own = binding
        if placement < 0:
            raise ValueError(
                'Material: its shader does not take the scene\'s '
                'Placement (it takes {}). Its `vertex` has a parameter '
                '`placement: Placement`, the class of '
                'kivy_vk_3d.shaders.'.format(
                    ', '.join(classes[binding] for binding in sorted(classes))
                    or 'no class'))
        if blocks[placement]['size'] != sizeof(Placement):
            raise RuntimeError(
                'kivy_vk_3d: the shader and the library do not agree on '
                'Placement ({} bytes there, {} here)'.format(
                    blocks[placement]['size'], sizeof(Placement)))
        self._has_input = own >= 0
        self._shader.input_block = blocks[own]['index'] if own >= 0 else None
        self._placement = ShaderBuffer(sizeof(Placement))
        self._shader.set_block(blocks[placement]['index'], self._placement)

        self._white = _white_image()
        for resource in self._shader.resources:
            if resource['kind'] == 'sampler':
                self._shader.set_texture(resource['index'], self._white)
        if input is not None:
            self.input = input
        if textures:
            for key, texture in textures.items():
                self.set_texture(key, texture)

        self._depth_test = True
        self._depth_write = None
        self._point_size = 1.
        self.color = color
        self.blend = blend
        self.double_sided = double_sided
        self.depth_test = depth_test
        self.depth_write = depth_write
        self.point_size = point_size

    cdef void _changed(self):
        # The scenes that drew with it are among the users of its shader.
        self._shader._changed()

    cdef int _look_follows(self) except -1:
        # The shaders that come with the library write alpha 1 unless they
        # are told the material is blended, and read a map of bumps only
        # when they are told there is one.
        look = self._shader.input
        if not isinstance(look, Look):
            return 0
        textures = self.textures
        told = (self._blend != 0, 'normal' in textures, 'height' in textures)
        if (look.blended, look.mapped, look.raised) != told:
            look.blended, look.mapped, look.raised = told
            self._shader.update()
        return 0

    @property
    def shader(self):
        return self._shader

    @property
    def input(self):
        return self._shader.input

    @input.setter
    def input(self, value):
        if value is not None and not self._has_input:
            raise ValueError(
                'Material: its shader takes no input: neither stage has a '
                'parameter of a class of its own')
        self._shader.input = value
        self._look_follows()

    @property
    def textures(self):
        return {
            (name[5:] if name.startswith('uTex_') else name): texture
            for name, texture in self._shader.textures.items()
            if texture is not self._white}

    def set_texture(self, name, texture):
        self._shader.set_texture(
            name, texture if texture is not None else self._white)
        self._look_follows()

    def update(self):
        self._shader.update()

    @property
    def animated(self):
        return self._shader.animated

    @animated.setter
    def animated(self, value):
        self._shader.animated = value

    @property
    def color(self):
        return (
            self._color[0], self._color[1], self._color[2], self._color[3])

    @color.setter
    def color(self, value):
        cdef int index
        if len(value) not in (3, 4):
            raise ValueError(
                'Material: color is 3 or 4 numbers, not {!r}'.format(value))
        self._color[3] = 1.
        for index in range(len(value)):
            self._color[index] = value[index]
        self._changed()

    @property
    def blend(self):
        return self._blend_name

    @blend.setter
    def blend(self, value):
        cdef int index
        if value is None or value == 'none':
            self._blend = 0
            value = None
        else:
            if isinstance(value, str) and value not in _BLENDS:
                raise ValueError(
                    'Material: blend is None or one of {}, or the 6 '
                    'numbers of Vulkan'.format(', '.join(_BLENDS)))
            factors = _BLENDS[value] if isinstance(value, str) else value
            if len(factors) != 6:
                raise ValueError(
                    'Material: blend is a name or the 6 numbers of Vulkan')
            for index in range(6):
                self._blend_factors[index] = factors[index]
            self._blend = 1
        self._blend_name = value
        self._look_follows()
        self._changed()

    @property
    def double_sided(self):
        return bool(self._double_sided)

    @double_sided.setter
    def double_sided(self, value):
        self._double_sided = bool(value)
        self._changed()

    @property
    def depth_test(self):
        return bool(self._depth_test)

    @depth_test.setter
    def depth_test(self, value):
        self._depth_test = bool(value)
        self._changed()

    @property
    def depth_write(self):
        if self._depth_write is None:
            return self._blend == 0
        return self._depth_write

    @depth_write.setter
    def depth_write(self, value):
        self._depth_write = None if value is None else bool(value)
        self._changed()

    @property
    def point_size(self):
        return self._point_size

    @point_size.setter
    def point_size(self, value):
        value = float(value)
        if not value > 0.:
            raise ValueError(
                'Material: point_size is a number of pixels over 0, not '
                '{!r}'.format(value))
        self._point_size = value
        self._changed()

    def copy(self, **changes):
        cdef Material made
        look = self._shader.input
        given = dict(
            input=look.copy() if isinstance(look, Look) else look,
            textures=self.textures, color=self.color, blend=self._blend_name,
            double_sided=self.double_sided, depth_test=self.depth_test,
            depth_write=self._depth_write, point_size=self._point_size,
            animated=self.animated, name=self.name)
        given.update(changes)
        made = Material(self._module, **given)
        made._source = self._source
        return made

    def __repr__(self):
        source = self._source if isinstance(self._source, (str, PathLike)) \
            else 'SPIR-V'
        return '<Material {!r}: {}>'.format(self.name, source)


# MARK: - Node

cdef class Node:
    def __cinit__(self):
        self._position[0] = 0.; self._position[1] = 0.; self._position[2] = 0.
        self._quaternion[0] = 0.; self._quaternion[1] = 0.
        self._quaternion[2] = 0.; self._quaternion[3] = 1.
        self._scale[0] = 1.; self._scale[1] = 1.; self._scale[2] = 1.
        _identity(self._local)
        _identity(self._world)
        self._dirty = True
        self._visible = True
        self._flipped = False
        self._version = 0
        self._seen = 0
        self._children = []
        self._parts = []
        self.name = ''

    def __init__(
            self, name='', *, position=None, rotation=None, quaternion=None,
            scale=None, visible=True, geometry=None, material=None):
        self.name = name
        if position is not None:
            self.position = position
        if rotation is not None:
            self.rotation = rotation
        if quaternion is not None:
            self.quaternion = quaternion
        if scale is not None:
            self.scale = scale
        self._visible = bool(visible)
        if geometry is not None:
            self.add_part(geometry, material)

    cdef void _changed(self):
        cdef Node node = self
        while node._parent is not None:
            node = node._parent
        if node._scene is not None:
            scene = node._scene()
            if scene is not None:
                scene.flag_update()

    cdef void _refresh(self) noexcept:
        # The node in the world, when it moved or what it is in did. What
        # it is in has been asked already.
        cdef Node parent = self._parent
        cdef unsigned long seen = parent._version if parent is not None else 0
        cdef bint moved = self._dirty
        cdef int index
        if moved:
            _compose(
                self._position, self._quaternion, self._scale, self._local)
            self._dirty = False
        if not moved and self._version != 0 and self._seen == seen:
            return
        if parent is None:
            memcpy(self._world, self._local, sizeof(self._world))
        else:
            _multiply(parent._world, self._local, self._world)
        self._seen = seen
        self._version += 1
        if self._version == 0:
            self._version = 1
        for index in range(16):
            self._model[index] = <float>self._world[index]
        self._flipped = _normal_matrix(self._world, self._normal)

    cdef void _refresh_up(self) noexcept:
        if self._parent is not None:
            self._parent._refresh_up()
        self._refresh()

    cdef bint _bounds(self, double *low, double *high, bint found) noexcept:
        # Makes the box (low, high) of the world large enough for what is
        # drawn at this node and under it. The node itself is up to date.
        cdef Geometry geometry
        cdef Node child
        cdef double corner[3]
        cdef double at[3]
        cdef int which, axis
        for part in self._parts:
            geometry = part[0]
            for which in range(8):
                for axis in range(3):
                    corner[axis] = geometry._high[axis] \
                        if which & (1 << axis) else geometry._low[axis]
                _transform(self._world, corner, at)
                for axis in range(3):
                    if not found or at[axis] < low[axis]:
                        low[axis] = at[axis]
                    if not found or at[axis] > high[axis]:
                        high[axis] = at[axis]
                found = True
        for child in self._children:
            child._refresh()
            found = child._bounds(low, high, found)
        return found

    @property
    def position(self):
        return (self._position[0], self._position[1], self._position[2])

    @position.setter
    def position(self, value):
        _three(value, self._position, 'Node: position')
        self._dirty = True
        self._changed()

    @property
    def rotation(self):
        cdef double degrees[3]
        _degrees_of_quaternion(self._quaternion, degrees)
        return (degrees[0], degrees[1], degrees[2])

    @rotation.setter
    def rotation(self, value):
        cdef double degrees[3]
        _three(value, degrees, 'Node: rotation')
        _quaternion_of_degrees(degrees, self._quaternion)
        self._dirty = True
        self._changed()

    @property
    def quaternion(self):
        return (
            self._quaternion[0], self._quaternion[1], self._quaternion[2],
            self._quaternion[3])

    @quaternion.setter
    def quaternion(self, value):
        cdef double q[4]
        cdef double length
        cdef int index
        if len(value) != 4:
            raise ValueError(
                'Node: quaternion is x, y, z, w, not {!r}'.format(value))
        for index in range(4):
            q[index] = value[index]
        length = sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3])
        if length < 1e-12:
            raise ValueError('Node: a quaternion of no length turns nothing')
        for index in range(4):
            self._quaternion[index] = q[index] / length
        self._dirty = True
        self._changed()

    @property
    def scale(self):
        return (self._scale[0], self._scale[1], self._scale[2])

    @scale.setter
    def scale(self, value):
        if isinstance(value, (int, float)):
            value = (value, value, value)
        _three(value, self._scale, 'Node: scale')
        self._dirty = True
        self._changed()

    @property
    def visible(self):
        return bool(self._visible)

    @visible.setter
    def visible(self, value):
        self._visible = bool(value)
        self._changed()

    @property
    def parent(self):
        return self._parent

    @property
    def children(self):
        return tuple(self._children)

    @property
    def parts(self):
        return tuple(self._parts)

    @property
    def scene(self):
        cdef Node node = self
        while node._parent is not None:
            node = node._parent
        return node._scene() if node._scene is not None else None

    def add(self, Node child not None):
        cdef Node node = self
        while node is not None:
            if node is child:
                raise ValueError('Node: a node is not put under itself')
            node = node._parent
        if child._scene is not None:
            raise ValueError('Node: the root of a scene stays where it is')
        if child._parent is not None:
            child._parent.remove(child)
        child._parent = self
        child._dirty = True
        self._children.append(child)
        self._changed()
        return child

    def remove(self, Node child not None):
        if child._parent is not self:
            raise ValueError('Node: not a child of this node')
        self._children.remove(child)
        child._parent = None
        child._dirty = True
        self._changed()

    def clear(self):
        cdef Node child
        for child in self._children:
            child._parent = None
            child._dirty = True
        self._children = []
        self._changed()

    def add_part(self, Geometry geometry not None, material=None):
        if material is None:
            material = Material()
        elif not isinstance(material, Material):
            raise TypeError(
                'Node: a part is painted by a Material, not {}'.format(
                    type(material).__name__))
        self._parts.append((geometry, material))
        self._changed()
        return material

    def clear_parts(self):
        self._parts = []
        self._changed()

    @property
    def geometry(self):
        cdef Node child
        if self._parts:
            return self._parts[0][0]
        for child in self._children:
            found = child.geometry
            if found is not None:
                return found
        return None

    @property
    def material(self):
        cdef Node child
        if self._parts:
            return self._parts[0][1]
        for child in self._children:
            found = child.material
            if found is not None:
                return found
        return None

    @material.setter
    def material(self, Material material not None):
        cdef Node child
        self._parts = [(part[0], material) for part in self._parts]
        for child in self._children:
            child.material = material
        self._changed()

    @property
    def materials(self):
        cdef list found = []
        for node in self.walk():
            for part in (<Node>node)._parts:
                if part[1] not in found:
                    found.append(part[1])
        return tuple(found)

    def walk(self):
        cdef Node child
        yield self
        for child in tuple(self._children):
            yield from child.walk()

    def find(self, name):
        for node in self.walk():
            if node.name == name:
                return node
        return None

    def copy(self):
        cdef Node made = Node(self.name)
        cdef Node child
        memcpy(made._position, self._position, sizeof(self._position))
        memcpy(made._quaternion, self._quaternion, sizeof(self._quaternion))
        memcpy(made._scale, self._scale, sizeof(self._scale))
        made._visible = self._visible
        made._parts = list(self._parts)
        for child in self._children:
            made.add(child.copy())
        return made

    @property
    def local_matrix(self):
        cdef double m[16]
        _compose(self._position, self._quaternion, self._scale, m)
        return _matrix_tuple(m)

    @property
    def world_matrix(self):
        self._refresh_up()
        return _matrix_tuple(self._world)

    @property
    def world_position(self):
        self._refresh_up()
        return (self._world[12], self._world[13], self._world[14])

    @property
    def bounds(self):
        cdef double low[3]
        cdef double high[3]
        self._refresh_up()
        if not self._bounds(low, high, False):
            return None
        return ((low[0], low[1], low[2]), (high[0], high[1], high[2]))

    def __repr__(self):
        return '<Node {!r}: {} parts, {} children>'.format(
            self.name, len(self._parts), len(self._children))


# MARK: - Scene

cdef class Scene3D(VkCanvas):
    def __init__(self, *, rect=None, camera=None, **kwargs):
        self._root = Node('root')
        self._root._scene = ref(self)
        self._light[0] = -.4; self._light[1] = -1.; self._light[2] = -.6
        self._ambient = .35
        self._drawn = set()
        self._moving = False
        self._draws = 0
        self._frames = 0
        VkCanvas.__init__(self, rect=rect, **kwargs)
        self.camera = camera if camera is not None else Camera()

    @property
    def root(self):
        return self._root

    @property
    def camera(self):
        return self._camera

    @camera.setter
    def camera(self, Camera camera not None):
        if self._camera is not None:
            self._camera._scenes.discard(self)
        self._camera = camera
        camera._scenes.add(self)
        self.flag_update()

    @property
    def light_direction(self):
        return (self._light[0], self._light[1], self._light[2])

    @light_direction.setter
    def light_direction(self, value):
        cdef double light[3]
        _three(value, light, 'Scene3D: light_direction')
        if not _normalize(light):
            raise ValueError(
                'Scene3D: light_direction is a direction, not {!r}'.format(
                    value))
        memcpy(self._light, light, sizeof(light))
        self.flag_update()

    @property
    def ambient(self):
        return self._ambient

    @ambient.setter
    def ambient(self, value):
        self._ambient = min(max(float(value), 0.), 1.)
        self.flag_update()

    @property
    def draw_count(self):
        return self._draws

    @property
    def frame_count(self):
        return self._frames

    def place(
            self, what, position=None, rotation=None, scale=None, *,
            quaternion=None, material=None, parent=None, name=None):
        cdef Node node
        if isinstance(what, Node):
            node = what
        elif isinstance(what, Geometry):
            node = Node(geometry=what, material=material)
            material = None
        elif callable(getattr(what, 'instance', None)):
            node = what.instance()
        else:
            raise TypeError(
                'Scene3D: what is placed is a Model, a Geometry or a Node, '
                'not {}'.format(type(what).__name__))
        if material is not None:
            node.material = material
        if name is not None:
            node.name = name
        if position is not None:
            node.position = position
        if rotation is not None:
            node.rotation = rotation
        if quaternion is not None:
            node.quaternion = quaternion
        if scale is not None:
            node.scale = scale
        if parent is None:
            parent = self._root
        elif not isinstance(parent, Node):
            raise TypeError('Scene3D: parent is a Node')
        parent.add(node)
        return node

    def frame(self, node=None, direction=None, margin=1.2):
        cdef Node target = node if node is not None else self._root
        # Without a rectangle the scene is as large as what it is drawn
        # into, which is not known before it is drawn.
        rect = self.rect
        cdef double aspect = 1.
        if rect is not None and rect[2] > 0 and rect[3] > 0:
            aspect = rect[2] / rect[3]
        self._camera.frame(target.bounds, direction, margin, aspect)

    cdef bint _uses(self, VkShader shader):
        cdef Material material
        for material in self._drawn:
            if material._shader is shader:
                return True
        return VkCanvas._uses(self, shader)

    cdef void _shader_changed(self, VkShader shader):
        # A material this scene drew with: what it draws is to be drawn
        # again. (A post shader works on the picture there is.)
        cdef Material material
        for material in self._drawn:
            if material._shader is shader:
                self.flag_update()
                return
        VkCanvas._shader_changed(self, shader)

    cdef bint _is_animated(self):
        return self._moving or VkCanvas._is_animated(self)

    cdef void _animate(self):
        if self._moving:
            self.flag_update()
        else:
            VkCanvas._animate(self)

    cdef int _draw_pictures(self) except -1:
        # What was added to the scene as to any canvas of Kivy's: drawn
        # for the images it makes, which materials take as textures, over
        # an image nobody sees.
        if not self.children:
            return Canvas.apply(self)
        if self._scratch is None:
            self._scratch = VkImage(1, 1)
        if not _api.target_begin(
                self._scratch._target, self._px[0], self._px[1]):
            raise RuntimeError('Scene3D: ' + _error())
        try:
            Canvas.apply(self)
        finally:
            _api.target_end(self._scratch._target)
        return 0

    cdef int _collect(
            self, Node node, const double *view, list opaque,
            list blended) except -1:
        cdef Geometry geometry
        cdef Material material
        cdef Node child
        cdef double centre[3]
        cdef double at[3]
        cdef double depth
        cdef int axis
        if not node._visible:
            return 0
        node._refresh()
        for part in node._parts:
            geometry = part[0]
            material = part[1]
            if material._blend:
                # How far in front of the camera its middle is: a negative
                # number, the more so the further away.
                for axis in range(3):
                    centre[axis] = (
                        geometry._low[axis] + geometry._high[axis]) * .5
                _transform(node._world, centre, at)
                depth = view[2] * at[0] + view[6] * at[1] + \
                    view[10] * at[2] + view[14]
                blended.append(
                    (depth, len(blended), node, geometry, material))
            else:
                opaque.append((node, geometry, material))
        for child in node._children:
            self._collect(child, view, opaque, blended)
        return 0

    cdef int _draw(
            self, vkgl_draw_call *call, const Frame *frame, Node node,
            Geometry geometry, Material material) except -1:
        cdef VkShader shader = material._shader
        cdef Placement *placement = <Placement *>material._placement._data
        cdef int index
        memcpy(placement.view_projection, frame.view_projection,
               sizeof(placement.view_projection))
        memcpy(placement.model, node._model, sizeof(placement.model))
        memcpy(placement.normal, node._normal, sizeof(placement.normal))
        memcpy(placement.color, material._color, sizeof(placement.color))
        memcpy(placement.light, frame.light, sizeof(placement.light))
        memcpy(placement.eye, frame.eye, sizeof(placement.eye))
        placement.eye[3] = material._point_size
        if material is not self._filled:
            # The bindings stay as they are from one draw with a material
            # to the next: only the bytes of the placement differ, and
            # those are read where they are when the draw is recorded.
            self._filled_count = shader.fill(self._px, None, None)
            self._filled = material

        memset(call, 0, sizeof(vkgl_draw_call))
        call.program = shader._program
        call.bindings = shader._bindings
        call.binding_count = self._filled_count
        call.vertices = geometry._vertex_view.buf
        call.vertices_size = <size_t>geometry._vertex_view.len
        call.vertex_stride = _VERTEX_SIZE
        call.attributes = material._attributes
        call.attribute_count = material._attribute_count
        if geometry._has_indices:
            call.indices = geometry._index_view.buf
            call.index_size = geometry._index_size
        call.count = geometry._count
        call.instances = 1
        call.topology = geometry._topology
        call.area = VKGL_AREA_RECT
        for index in range(4):
            call.rect[index] = self._px[index]
        call.blend = material._blend
        for index in range(6):
            call.blend_factors[index] = material._blend_factors[index]
        call.cull = 0 if material._double_sided else _CULL_BACK
        call.front_face = _FRONT_FACE ^ (1 if node._flipped else 0)
        call.depth_test = material._depth_test
        if material._depth_write is None:
            call.depth_write = material._blend == 0
        else:
            call.depth_write = 1 if material._depth_write else 0
        call.depth_compare = _COMPARE_LESS_OR_EQUAL
        if not _api.draw(call):
            raise RuntimeError('Scene3D: ' + _error())
        self._draws += 1
        return 0

    cdef int draw_content(self) except -1:
        cdef double view[16]
        cdef double projection[16]
        cdef double both[16]
        cdef double light[3]
        cdef Frame frame
        cdef vkgl_draw_call call
        cdef list opaque = []
        cdef list blended = []
        cdef set drawn = set()
        cdef Material material
        cdef bint moving = False
        cdef int index

        self._draw_pictures()
        self._draws = 0
        self._frames += 1
        if self._px[2] <= 0 or self._px[3] <= 0:
            return 0

        self._camera._view(view)
        self._camera._projection(
            <double>self._px[2] / <double>self._px[3], projection)
        _multiply(projection, view, both)
        for index in range(16):
            frame.view_projection[index] = <float>both[index]
        # The camera's projection is made for Vulkan, y down. A vertex
        # stage of PySpirv's is handed y up, and turns it over itself.
        for index in range(1, 16, 4):
            frame.view_projection[index] = -frame.view_projection[index]
        for index in range(3):
            light[index] = -self._light[index]
            frame.eye[index] = <float>self._camera._position[index]
        _normalize(light)
        for index in range(3):
            frame.light[index] = <float>light[index]
        frame.light[3] = <float>self._ambient
        frame.eye[3] = 1.

        # What hides what is behind it first; then what lets it show, from
        # the back to the front.
        self._collect(self._root, view, opaque, blended)
        blended.sort()
        self._filled = None
        try:
            for node, geometry, material in opaque:
                self._draw(&call, &frame, node, geometry, material)
                drawn.add(material)
            for _, _, node, geometry, material in blended:
                self._draw(&call, &frame, node, geometry, material)
                drawn.add(material)
        finally:
            self._filled = None

        # This scene is told when one of them changes, and no longer when
        # one it does not draw does.
        for material in self._drawn:
            if material not in drawn:
                material._shader._users.discard(self)
        for material in drawn:
            if material not in self._drawn:
                material._shader._users.add(self)
            if material._shader._animated:
                moving = True
        self._drawn = drawn
        self._moving = moving
        return 0
