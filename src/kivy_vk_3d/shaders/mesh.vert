#version 450

// The vertex stage of every mesh. It reads the standard vertex
// (kivy_vk_3d.gltf.VERTEX_LAYOUT) and the placement the scene writes for
// each draw, and hands the surface on to a material's fragment stage.
//
// What goes out is the class Surface of kivy_vk_3d_shaders/surface.py,
// field by field: a varying's location is its place in that class, less
// one for `position`. Change the two together.
//
// Compiled by tools/build_shaders.py into mesh.vert.spv.

layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
// As a glTF file has it: (0, 0) is the top left of the image.
layout(location = 2) in vec2 texcoord;
layout(location = 3) in vec4 color;

layout(location = 0) out vec2 v_uv;
layout(location = 1) out vec3 v_normal;
layout(location = 2) out vec3 v_world;
layout(location = 3) out vec4 v_color;
layout(location = 4) out vec4 v_light;
layout(location = 5) out vec3 v_eye;

layout(set = 0, binding = 0) uniform Placement {
    // The camera's: the world into clip space, y down and depth 0 to 1.
    mat4 view_projection;
    // The node's: the mesh into the world.
    mat4 model;
    // The same for normals: the inverse of `model`, transposed.
    mat4 normal_matrix;
    // The material's colour.
    vec4 color;
    // xyz: towards the light. w: how much light there is without it.
    vec4 light;
    // xyz: where the camera is.
    vec4 eye;
} placement;

void main() {
    vec4 world = placement.model * vec4(position, 1.0);
    // PySpirv's uv has (0, 0) at the bottom left of a picture.
    v_uv = vec2(texcoord.x, 1.0 - texcoord.y);
    v_normal = mat3(placement.normal_matrix) * normal;
    v_world = world.xyz;
    v_color = color * placement.color;
    v_light = placement.light;
    v_eye = placement.eye.xyz;
    gl_Position = placement.view_projection * world;
    // Read when points are drawn, and has no value of its own.
    gl_PointSize = 1.0;
}
