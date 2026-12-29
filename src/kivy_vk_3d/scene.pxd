# What the scene's classes hold, for an extension that inherits one of them.
# What they are for: scene.pyi.

from kivy_vk.graphics.vk_instructions cimport (
    ShaderBuffer, VkCanvas, VkImage, VkShader)
from kivy_vk.graphics.vulkan_backend.vkgl_direct cimport (
    vkgl_attribute, vkgl_draw_call)


# What a material is told for one draw: the class `Placement` of
# kivy_vk_3d/shaders/surface.py, as std430 lays it out. Its view_projection
# has y up: PySpirv's vertex stage turns it over for Vulkan. The fourth
# number of `eye` is how many pixels wide the material draws a point.
cdef struct Placement:
    float view_projection[16]
    float model[16]
    float normal[16]
    float color[4]
    float light[4]
    float eye[4]


# What is the same for every draw of a frame.
cdef struct Frame:
    float view_projection[16]
    float light[4]
    float eye[4]


cdef class Camera:
    cdef object __weakref__
    cdef double _position[3]
    cdef double _target[3]
    cdef double _up[3]
    cdef double _fov
    cdef double _near
    cdef double _far
    cdef double _height
    cdef bint _orthographic
    # The scenes that look through it, weakly.
    cdef object _scenes

    cdef void _changed(self)
    cdef void _view(self, double *out) noexcept
    cdef void _projection(self, double aspect, double *out) noexcept


cdef class Geometry:
    cdef object __weakref__
    # The vertices and indices, where whoever gave them keeps them.
    cdef Py_buffer _vertex_view
    cdef Py_buffer _index_view
    cdef bint _has_vertices
    cdef bint _has_indices
    cdef int _vertex_count
    # Indices, or vertices when there are none.
    cdef int _count
    cdef int _index_size
    cdef int _topology
    cdef str _mode
    cdef double _low[3]
    cdef double _high[3]

    cdef int _check(self) except -1


cdef class Material:
    cdef object __weakref__
    cdef public str name
    cdef VkShader _shader
    # The bytes the buffer of `Placement` is bound to: written before each
    # draw.
    cdef ShaderBuffer _placement
    # What its vertex stage reads of a vertex, and where in the standard
    # vertex each of them is.
    cdef vkgl_attribute _attributes[4]
    cdef int _attribute_count
    # Whether the shader has a class of its own for `input`.
    cdef bint _has_input
    # What a texture that was not given is.
    cdef VkImage _white
    # What it was made of, for a copy: what was given, and the SPIR-V.
    cdef object _source
    cdef object _module
    cdef float _color[4]
    cdef object _blend_name
    cdef int _blend
    cdef int _blend_factors[6]
    cdef bint _double_sided
    cdef bint _depth_test
    # None: written unless the material is blended.
    cdef object _depth_write
    # How many pixels wide a point is drawn.
    cdef float _point_size

    cdef void _changed(self)
    cdef int _look_follows(self) except -1


cdef class Node:
    cdef object __weakref__
    cdef public str name
    cdef double _position[3]
    cdef double _quaternion[4]
    cdef double _scale[3]
    # The node in its parent, and in the world.
    cdef double _local[16]
    cdef double _world[16]
    # The world again, as the vertex stage takes it.
    cdef float _model[16]
    cdef float _normal[16]
    # A mirror: the triangles turn the other way.
    cdef bint _flipped
    # The values above changed since _local was made of them.
    cdef bint _dirty
    cdef bint _visible
    # How often _world was made, and the parent's count when it was.
    cdef unsigned long _version
    cdef unsigned long _seen
    cdef Node _parent
    cdef list _children
    # (Geometry, Material) pairs.
    cdef list _parts
    # A weak reference to the scene, on the node a scene has as its root.
    cdef object _scene

    cdef void _changed(self)
    cdef void _refresh(self) noexcept
    cdef void _refresh_up(self) noexcept
    cdef bint _bounds(self, double *low, double *high, bint found) noexcept


cdef class Scene3D(VkCanvas):
    cdef Node _root
    cdef Camera _camera
    # Where the light goes, and how much light there is without it.
    cdef double _light[3]
    cdef double _ambient
    # What the scene's pictures are drawn over: never shown.
    cdef VkImage _scratch
    # The materials of the last frame: this scene is among the users of
    # their shaders.
    cdef set _drawn
    cdef bint _moving
    # Draws of the last frame, and frames since the scene was made.
    cdef int _draws
    cdef int _frames
    # The material the bindings were last filled for, in this frame.
    cdef Material _filled
    cdef int _filled_count

    cdef int draw_content(self) except -1
    cdef bint _uses(self, VkShader shader)
    cdef void _shader_changed(self, VkShader shader)
    cdef bint _is_animated(self)
    cdef void _animate(self)
    cdef int _draw_pictures(self) except -1
    cdef int _collect(
        self, Node node, const double *view, list opaque,
        list blended) except -1
    cdef int _draw(
        self, vkgl_draw_call *call, const Frame *frame, Node node,
        Geometry geometry, Material material) except -1
