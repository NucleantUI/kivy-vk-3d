# cython: annotation_typing=False
# distutils: language = c++
# Docstrings: gltf.pyi.

from cpython.buffer cimport (
    PyBUF_FORMAT, PyBUF_ND, PyBUF_SIMPLE, PyBUF_STRIDES, PyBUF_WRITABLE,
    PyBuffer_Release, PyObject_GetBuffer)
from cpython.bytes cimport PyBytes_FromStringAndSize
from libc.stdint cimport uint8_t, uint32_t

from os import PathLike, fsencode, fspath

__all__ = (
    'GltfError', 'Asset', 'Mesh', 'Primitive', 'Material', 'Texture',
    'Sampler', 'Image', 'Node', 'Scene', 'Data', 'load', 'VERTEX_SIZE',
    'VERTEX_LAYOUT', 'fastgltf_version')


cdef extern from "gltf_shim.h" nogil:
    cdef enum:
        KV3D_VERTEX_SIZE
        KV3D_VERTEX_POSITION
        KV3D_VERTEX_NORMAL
        KV3D_VERTEX_TEXCOORD
        KV3D_VERTEX_COLOR

    cdef enum:
        KV3D_ALPHA_OPAQUE
        KV3D_ALPHA_MASK
        KV3D_ALPHA_BLEND

    ctypedef struct kv3d_primitive:
        const uint8_t *vertices
        size_t vertex_count
        const uint32_t *indices
        size_t index_count
        int topology
        int material
        float bounds_min[3]
        float bounds_max[3]
        int has_normals
        int has_texcoords
        int has_colors

    ctypedef struct kv3d_mesh:
        const char *name
        const kv3d_primitive *primitives
        size_t primitive_count

    ctypedef struct kv3d_material:
        const char *name
        float base_color[4]
        float metallic
        float roughness
        float emissive[3]
        float emissive_strength
        float alpha_cutoff
        float normal_scale
        int alpha_mode
        int double_sided
        int unlit
        int base_color_texture
        int metallic_roughness_texture
        int normal_texture
        int occlusion_texture
        int emissive_texture

    ctypedef struct kv3d_sampler:
        int mag_filter
        int min_filter
        int wrap_s
        int wrap_t

    ctypedef struct kv3d_texture:
        const char *name
        int image
        int sampler

    ctypedef struct kv3d_image:
        const char *name
        const char *mime_type
        const uint8_t *data
        size_t size
        const char *path

    ctypedef struct kv3d_node:
        const char *name
        float translation[3]
        float rotation[4]
        float scale[3]
        int mesh
        const int *children
        size_t child_count
        int visible

    ctypedef struct kv3d_scene:
        const char *name
        const int *nodes
        size_t node_count

    ctypedef struct kv3d_asset:
        const kv3d_mesh *meshes
        size_t mesh_count
        const kv3d_material *materials
        size_t material_count
        const kv3d_texture *textures
        size_t texture_count
        const kv3d_sampler *samplers
        size_t sampler_count
        const kv3d_image *images
        size_t image_count
        const kv3d_node *nodes
        size_t node_count
        const kv3d_scene *scenes
        size_t scene_count
        int default_scene
        const char *generator
        const char *copyright

    kv3d_asset *kv3d_gltf_load_path(
        const char *path, char *error, size_t error_size)
    kv3d_asset *kv3d_gltf_load_bytes(
        const void *data, size_t size, const char *directory, char *error,
        size_t error_size)
    void kv3d_gltf_free(kv3d_asset *asset)
    const char *kv3d_gltf_fastgltf_version()


VERTEX_SIZE = KV3D_VERTEX_SIZE
VERTEX_LAYOUT = (
    ('position', KV3D_VERTEX_POSITION, '3f'),
    ('normal', KV3D_VERTEX_NORMAL, '3f'),
    ('texcoord', KV3D_VERTEX_TEXCOORD, '2f'),
    ('color', KV3D_VERTEX_COLOR, '4B'),
)
fastgltf_version = kv3d_gltf_fastgltf_version().decode('ascii')

# The shim's topologies are Vulkan's numbers.
cdef tuple _MODES = (
    'points', 'lines', 'line_strip', 'triangles', 'triangle_strip')
cdef tuple _ALPHA_MODES = ('opaque', 'mask', 'blend')
# GL's numbers, as a glTF file has them.
cdef dict _FILTERS = {
    9728: 'nearest', 9729: 'linear',
    9984: 'nearest_mipmap_nearest', 9985: 'linear_mipmap_nearest',
    9986: 'nearest_mipmap_linear', 9987: 'linear_mipmap_linear'}
cdef dict _WRAPS = {
    33071: 'clamp_to_edge', 33648: 'mirrored_repeat', 10497: 'repeat'}


class GltfError(ValueError):
    pass


cdef str _text(const char *value):
    if value == NULL:
        return ''
    return (<bytes>value).decode('utf-8', 'replace')


cdef object _index(int value):
    return value if value >= 0 else None


cdef class _Store:
    # What the shim made of one file. Everything a Data points at is in
    # it, so each Data holds it.
    cdef kv3d_asset *asset

    def __cinit__(self):
        self.asset = NULL

    def __dealloc__(self):
        if self.asset != NULL:
            kv3d_gltf_free(self.asset)
            self.asset = NULL


cdef class Data:
    cdef _Store _store
    cdef const void *_data
    cdef Py_ssize_t _size
    cdef Py_ssize_t _itemsize
    cdef Py_ssize_t _shape[1]
    cdef Py_ssize_t _strides[1]
    cdef const char *_format

    def __init__(self):
        raise TypeError('Data is made by gltf.load()')

    def __getbuffer__(self, Py_buffer *view, int flags):
        if flags & PyBUF_WRITABLE:
            raise BufferError('Data: what a file held is not written to')
        view.obj = self
        view.buf = <void *>self._data
        view.len = self._size
        view.readonly = 1
        view.itemsize = self._itemsize
        view.format = NULL
        if flags & PyBUF_FORMAT:
            view.format = <char *>self._format
        view.ndim = 1
        view.shape = NULL
        if flags & PyBUF_ND:
            view.shape = self._shape
        view.strides = NULL
        if (flags & PyBUF_STRIDES) == PyBUF_STRIDES:
            view.strides = self._strides
        view.suboffsets = NULL
        view.internal = NULL

    def __releasebuffer__(self, Py_buffer *view):
        pass

    def __len__(self):
        return self._shape[0]

    @property
    def nbytes(self):
        return self._size

    @property
    def itemsize(self):
        return self._itemsize

    def tobytes(self):
        return PyBytes_FromStringAndSize(<const char *>self._data, self._size)

    def __repr__(self):
        return '<Data: {} x {} bytes>'.format(self._shape[0], self._itemsize)


cdef Data _data(
        _Store store, const void *data, size_t size, Py_ssize_t itemsize,
        const char *format):
    cdef Data made = Data.__new__(Data)
    made._store = store
    made._data = data
    made._size = <Py_ssize_t>size
    made._itemsize = itemsize
    made._shape[0] = <Py_ssize_t>size // itemsize
    made._strides[0] = itemsize
    made._format = format
    return made


cdef class Primitive:
    cdef readonly Data vertices
    cdef readonly Data indices
    cdef readonly int vertex_count
    cdef readonly int index_count
    cdef readonly str mode
    cdef readonly object material
    cdef readonly tuple bounds
    cdef readonly bint has_normals
    cdef readonly bint has_texcoords
    cdef readonly bint has_colors

    def __repr__(self):
        return '<Primitive: {} vertices, {} indices, {}>'.format(
            self.vertex_count, self.index_count, self.mode)


cdef class Mesh:
    cdef readonly str name
    cdef readonly tuple primitives

    def __repr__(self):
        return '<Mesh {!r}: {} primitives>'.format(
            self.name, len(self.primitives))


cdef class Material:
    cdef readonly str name
    cdef readonly tuple base_color_factor
    cdef readonly float metallic_factor
    cdef readonly float roughness_factor
    cdef readonly tuple emissive_factor
    cdef readonly float emissive_strength
    cdef readonly str alpha_mode
    cdef readonly float alpha_cutoff
    cdef readonly float normal_scale
    cdef readonly bint double_sided
    cdef readonly bint unlit
    cdef readonly object base_color_texture
    cdef readonly object metallic_roughness_texture
    cdef readonly object normal_texture
    cdef readonly object occlusion_texture
    cdef readonly object emissive_texture

    def __repr__(self):
        return '<Material {!r}>'.format(self.name)


cdef class Sampler:
    cdef readonly object mag_filter
    cdef readonly object min_filter
    cdef readonly str wrap_s
    cdef readonly str wrap_t

    def __repr__(self):
        return '<Sampler: {}, {}, {}, {}>'.format(
            self.mag_filter, self.min_filter, self.wrap_s, self.wrap_t)


cdef class Texture:
    cdef readonly str name
    cdef readonly object image
    cdef readonly object sampler

    def __repr__(self):
        return '<Texture {!r}: image {}, sampler {}>'.format(
            self.name, self.image, self.sampler)


cdef class Image:
    cdef readonly str name
    cdef readonly str mime_type
    cdef readonly Data data
    cdef readonly object path

    def __repr__(self):
        if self.data is not None:
            return '<Image {!r}: {} bytes of {}>'.format(
                self.name, len(self.data), self.mime_type or 'something')
        return '<Image {!r}: {}>'.format(self.name, self.path)


cdef class Node:
    cdef readonly str name
    cdef readonly tuple translation
    cdef readonly tuple rotation
    cdef readonly tuple scale
    cdef readonly object mesh
    cdef readonly tuple children
    cdef readonly bint visible

    def __repr__(self):
        return '<Node {!r}: mesh {}, {} children>'.format(
            self.name, self.mesh, len(self.children))


cdef class Scene:
    cdef readonly str name
    cdef readonly tuple nodes

    def __repr__(self):
        return '<Scene {!r}: {} nodes>'.format(self.name, len(self.nodes))


cdef class Asset:
    cdef readonly tuple meshes
    cdef readonly tuple materials
    cdef readonly tuple textures
    cdef readonly tuple samplers
    cdef readonly tuple images
    cdef readonly tuple nodes
    cdef readonly tuple scenes
    cdef readonly object scene
    cdef readonly str generator
    cdef readonly str copyright

    def __repr__(self):
        return '<Asset: {} meshes, {} materials, {} images, {} nodes>'.format(
            len(self.meshes), len(self.materials), len(self.images),
            len(self.nodes))


cdef Primitive _primitive(_Store store, const kv3d_primitive *source):
    cdef Primitive made = Primitive.__new__(Primitive)
    made.vertices = _data(
        store, source.vertices, source.vertex_count * KV3D_VERTEX_SIZE, 1,
        b'B')
    made.indices = _data(
        store, source.indices, source.index_count * sizeof(uint32_t),
        sizeof(uint32_t), b'I')
    made.vertex_count = <int>source.vertex_count
    made.index_count = <int>source.index_count
    made.mode = _MODES[source.topology]
    made.material = _index(source.material)
    made.bounds = (
        (source.bounds_min[0], source.bounds_min[1], source.bounds_min[2]),
        (source.bounds_max[0], source.bounds_max[1], source.bounds_max[2]))
    made.has_normals = source.has_normals != 0
    made.has_texcoords = source.has_texcoords != 0
    made.has_colors = source.has_colors != 0
    return made


cdef Material _material(const kv3d_material *source):
    cdef Material made = Material.__new__(Material)
    made.name = _text(source.name)
    made.base_color_factor = (
        source.base_color[0], source.base_color[1], source.base_color[2],
        source.base_color[3])
    made.metallic_factor = source.metallic
    made.roughness_factor = source.roughness
    made.emissive_factor = (
        source.emissive[0], source.emissive[1], source.emissive[2])
    made.emissive_strength = source.emissive_strength
    made.alpha_mode = _ALPHA_MODES[source.alpha_mode]
    made.alpha_cutoff = source.alpha_cutoff
    made.normal_scale = source.normal_scale
    made.double_sided = source.double_sided != 0
    made.unlit = source.unlit != 0
    made.base_color_texture = _index(source.base_color_texture)
    made.metallic_roughness_texture = _index(
        source.metallic_roughness_texture)
    made.normal_texture = _index(source.normal_texture)
    made.occlusion_texture = _index(source.occlusion_texture)
    made.emissive_texture = _index(source.emissive_texture)
    return made


cdef Asset _asset(_Store store):
    cdef const kv3d_asset *source = store.asset
    cdef const kv3d_mesh *mesh
    cdef const kv3d_node *node
    cdef const kv3d_image *image
    cdef Asset made = Asset.__new__(Asset)
    cdef Mesh made_mesh
    cdef Sampler made_sampler
    cdef Texture made_texture
    cdef Image made_image
    cdef Node made_node
    cdef Scene made_scene
    cdef size_t index, part
    cdef list found

    found = []
    for index in range(source.mesh_count):
        mesh = &source.meshes[index]
        made_mesh = Mesh.__new__(Mesh)
        made_mesh.name = _text(mesh.name)
        made_mesh.primitives = tuple([
            _primitive(store, &mesh.primitives[part])
            for part in range(mesh.primitive_count)])
        found.append(made_mesh)
    made.meshes = tuple(found)

    made.materials = tuple([
        _material(&source.materials[index])
        for index in range(source.material_count)])

    found = []
    for index in range(source.sampler_count):
        made_sampler = Sampler.__new__(Sampler)
        made_sampler.mag_filter = _FILTERS.get(
            source.samplers[index].mag_filter)
        made_sampler.min_filter = _FILTERS.get(
            source.samplers[index].min_filter)
        made_sampler.wrap_s = _WRAPS.get(
            source.samplers[index].wrap_s, 'repeat')
        made_sampler.wrap_t = _WRAPS.get(
            source.samplers[index].wrap_t, 'repeat')
        found.append(made_sampler)
    made.samplers = tuple(found)

    found = []
    for index in range(source.texture_count):
        made_texture = Texture.__new__(Texture)
        made_texture.name = _text(source.textures[index].name)
        made_texture.image = _index(source.textures[index].image)
        made_texture.sampler = _index(source.textures[index].sampler)
        found.append(made_texture)
    made.textures = tuple(found)

    found = []
    for index in range(source.image_count):
        image = &source.images[index]
        made_image = Image.__new__(Image)
        made_image.name = _text(image.name)
        made_image.mime_type = _text(image.mime_type)
        made_image.data = None
        if image.data != NULL and image.size > 0:
            made_image.data = _data(store, image.data, image.size, 1, b'B')
        made_image.path = _text(image.path) or None
        found.append(made_image)
    made.images = tuple(found)

    found = []
    for index in range(source.node_count):
        node = &source.nodes[index]
        made_node = Node.__new__(Node)
        made_node.name = _text(node.name)
        made_node.translation = (
            node.translation[0], node.translation[1], node.translation[2])
        made_node.rotation = (
            node.rotation[0], node.rotation[1], node.rotation[2],
            node.rotation[3])
        made_node.scale = (node.scale[0], node.scale[1], node.scale[2])
        made_node.mesh = _index(node.mesh)
        made_node.children = tuple([
            node.children[part] for part in range(node.child_count)])
        made_node.visible = node.visible != 0
        found.append(made_node)
    made.nodes = tuple(found)

    found = []
    for index in range(source.scene_count):
        made_scene = Scene.__new__(Scene)
        made_scene.name = _text(source.scenes[index].name)
        made_scene.nodes = tuple([
            source.scenes[index].nodes[part]
            for part in range(source.scenes[index].node_count)])
        found.append(made_scene)
    made.scenes = tuple(found)

    made.scene = _index(source.default_scene)
    made.generator = _text(source.generator)
    made.copyright = _text(source.copyright)
    return made


def load(source, directory=None):
    cdef _Store store = _Store.__new__(_Store)
    cdef char error[512]
    cdef Py_buffer view
    cdef bytes path, folder
    cdef const char *path_text = NULL
    cdef const char *folder_text = NULL
    error[0] = 0
    if isinstance(source, (str, PathLike)):
        path = fsencode(fspath(source))
        path_text = path
        with nogil:
            store.asset = kv3d_gltf_load_path(
                path_text, error, sizeof(error))
        described = fspath(source)
    else:
        if directory is not None:
            folder = fsencode(fspath(directory))
            folder_text = folder
        PyObject_GetBuffer(source, &view, PyBUF_SIMPLE)
        try:
            with nogil:
                store.asset = kv3d_gltf_load_bytes(
                    view.buf, <size_t>view.len, folder_text, error,
                    sizeof(error))
        finally:
            PyBuffer_Release(&view)
        described = '{} bytes'.format(len(source))
    if store.asset == NULL:
        raise GltfError('{}: {}'.format(
            described, _text(error) or 'the file could not be read'))
    return _asset(store)
