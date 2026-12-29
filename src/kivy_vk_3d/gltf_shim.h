/*
 * gltf_shim.h - a glTF file as flat arrays.
 *
 * fastgltf reads the file; everything of fastgltf stays in gltf_shim.cpp.
 * What comes out is plain C: arrays of structures that point into memory
 * the asset owns, all of it valid until kv3d_gltf_free().
 *
 * Every primitive comes as one array of vertices, all of the same layout
 * (KV3D_VERTEX_*), and one array of 32-bit indices, whatever the file held
 * them as. An index of another object is -1 where the file names none.
 */

#ifndef KV3D_GLTF_SHIM_H
#define KV3D_GLTF_SHIM_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* MARK: - The vertex */

/* One vertex, 36 bytes: the position and the normal as 3 floats each, the
   texture coordinate as 2 floats, as the file has it ((0, 0) is the top
   left of the image), and the colour as 4 bytes, 0...255 for 0...1. */
enum {
    KV3D_VERTEX_SIZE = 36,
    KV3D_VERTEX_POSITION = 0,
    KV3D_VERTEX_NORMAL = 12,
    KV3D_VERTEX_TEXCOORD = 24,
    KV3D_VERTEX_COLOR = 32
};

/* How the indices make up what is drawn: the numbers of
   VkPrimitiveTopology. A triangle fan and a line loop of the file are
   rewritten as triangles and as a line strip. */
enum {
    KV3D_POINTS = 0,
    KV3D_LINES = 1,
    KV3D_LINE_STRIP = 2,
    KV3D_TRIANGLES = 3,
    KV3D_TRIANGLE_STRIP = 4
};

enum {
    KV3D_ALPHA_OPAQUE = 0,
    KV3D_ALPHA_MASK = 1,
    KV3D_ALPHA_BLEND = 2
};

/* MARK: - What a file holds */

typedef struct kv3d_primitive {
    const uint8_t *vertices;
    size_t vertex_count;
    const uint32_t *indices;
    size_t index_count;
    int topology;
    int material;
    /* The box the positions are in. */
    float bounds_min[3];
    float bounds_max[3];
    /* What the file had; the rest was made up: normals from the
       triangles, texture coordinates of 0, white. */
    int has_normals;
    int has_texcoords;
    int has_colors;
} kv3d_primitive;

typedef struct kv3d_mesh {
    const char *name;
    const kv3d_primitive *primitives;
    size_t primitive_count;
} kv3d_mesh;

typedef struct kv3d_material {
    const char *name;
    float base_color[4];
    float metallic;
    float roughness;
    float emissive[3];
    float emissive_strength;
    float alpha_cutoff;
    /* What the normal map's leaning is multiplied by; 1 without one. */
    float normal_scale;
    int alpha_mode;
    int double_sided;
    int unlit;
    /* Textures. */
    int base_color_texture;
    int metallic_roughness_texture;
    int normal_texture;
    int occlusion_texture;
    int emissive_texture;
} kv3d_material;

/* The numbers of OpenGL, as glTF has them: GL_NEAREST 9728, GL_LINEAR
   9729 and the four with mipmaps, GL_REPEAT 10497, GL_CLAMP_TO_EDGE
   33071, GL_MIRRORED_REPEAT 33648. A filter the file leaves out is 0. */
typedef struct kv3d_sampler {
    int mag_filter;
    int min_filter;
    int wrap_s;
    int wrap_t;
} kv3d_sampler;

typedef struct kv3d_texture {
    const char *name;
    int image;
    int sampler;
} kv3d_texture;

/* An image as the file has it, still encoded: its bytes, or for a file of
   its own beside the glTF its path, with `data` NULL. `mime_type` is "" where
   the file does not say. */
typedef struct kv3d_image {
    const char *name;
    const char *mime_type;
    const uint8_t *data;
    size_t size;
    const char *path;
} kv3d_image;

typedef struct kv3d_node {
    const char *name;
    /* Where it is in its parent. `rotation` is a quaternion, x y z w. */
    float translation[3];
    float rotation[4];
    float scale[3];
    int mesh;
    const int *children;
    size_t child_count;
    int visible;
} kv3d_node;

typedef struct kv3d_scene {
    const char *name;
    const int *nodes;
    size_t node_count;
} kv3d_scene;

typedef struct kv3d_asset {
    const kv3d_mesh *meshes;
    size_t mesh_count;
    const kv3d_material *materials;
    size_t material_count;
    const kv3d_texture *textures;
    size_t texture_count;
    const kv3d_sampler *samplers;
    size_t sampler_count;
    const kv3d_image *images;
    size_t image_count;
    const kv3d_node *nodes;
    size_t node_count;
    const kv3d_scene *scenes;
    size_t scene_count;
    /* The scene to show; -1 when the file has no scenes. */
    int default_scene;
    const char *generator;
    const char *copyright;
} kv3d_asset;

/* MARK: - The functions */

/* The file at `path`, a .gltf or a .glb. The buffers a .gltf names are
   read from beside it. NULL on failure, with the reason in `error` (at
   most `error_size` bytes, ended by a 0). */
kv3d_asset *kv3d_gltf_load_path(const char *path, char *error, size_t error_size);

/* The same from memory: the bytes of a .glb, or of a .gltf that holds its
   buffers itself. `directory` is where what it names is looked for; NULL
   for nowhere. */
kv3d_asset *kv3d_gltf_load_bytes(
    const void *data, size_t size, const char *directory, char *error, size_t error_size);

void kv3d_gltf_free(kv3d_asset *asset);

/* The version of fastgltf this was built with, "1.0.3". */
const char *kv3d_gltf_fastgltf_version(void);

#ifdef __cplusplus
}
#endif

#endif /* KV3D_GLTF_SHIM_H */
