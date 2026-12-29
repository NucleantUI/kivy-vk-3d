/*
 * gltf_shim.cpp - fastgltf, as the flat arrays of gltf_shim.h.
 *
 * The asset fastgltf made is kept for as long as what was made of it: the
 * names and the bytes of the images are its own, and are pointed at. The
 * vertices and indices are written anew, in the one layout the scene
 * draws.
 *
 * No exception leaves this file.
 */

#include "gltf_shim.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <exception>
#include <filesystem>
#include <limits>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

#include <fastgltf/core.hpp>
#include <fastgltf/tools.hpp>
#include <fastgltf/types.hpp>

namespace {

namespace fg = fastgltf;

/* MARK: - What is kept */

struct PrimitiveStore {
    std::vector<uint8_t> vertices;
    std::vector<uint32_t> indices;
};

struct MeshStore {
    std::vector<PrimitiveStore> data;
    std::vector<kv3d_primitive> primitives;
};

struct Store {
    /* First: what the functions hand out is a pointer to it. */
    kv3d_asset asset{};

    fg::Asset source;

    std::vector<MeshStore> meshData;
    std::vector<kv3d_mesh> meshes;
    std::vector<kv3d_material> materials;
    std::vector<kv3d_texture> textures;
    std::vector<kv3d_sampler> samplers;
    std::vector<kv3d_image> images;
    std::vector<std::string> imagePaths;
    std::vector<kv3d_node> nodes;
    std::vector<std::vector<int>> nodeChildren;
    std::vector<kv3d_scene> scenes;
    std::vector<std::vector<int>> sceneNodes;
};

struct Failure {
    std::string message;
};

[[noreturn]] void fail(std::string message) { throw Failure{std::move(message)}; }

/* MARK: - Small things */

int indexOr(const fg::optional<std::size_t> &value) { return value.has_value() ? (int)value.value() : -1; }

template <typename Info> int textureOf(const Info &info) {
    return info.has_value() ? (int)info->textureIndex : -1;
}

const char *mimeName(fg::MimeType type) {
    switch (type) {
    case fg::MimeType::JPEG: return "image/jpeg";
    case fg::MimeType::PNG: return "image/png";
    case fg::MimeType::KTX2: return "image/ktx2";
    case fg::MimeType::DDS: return "image/vnd-ms.dds";
    case fg::MimeType::WEBP: return "image/webp";
    case fg::MimeType::AVIF: return "image/avif";
    default: return "";
    }
}

/* The bytes a buffer holds, when they are in memory. */
std::span<const std::byte> loadedBytes(const fg::DataSource &data) {
    return std::visit(
        fg::visitor{
            [](const auto &) { return std::span<const std::byte>{}; },
            [](const fg::sources::Array &array) { return std::span<const std::byte>(array.bytes); },
            [](const fg::sources::Vector &vector) { return std::span<const std::byte>(vector.bytes); },
            [](const fg::sources::ByteView &view) { return view.bytes; },
        },
        data);
}

/* The bytes of a buffer view; none when it reaches outside its buffer. */
std::span<const std::byte> viewBytes(const fg::Asset &asset, std::size_t index) {
    if (index >= asset.bufferViews.size()) return {};
    const fg::BufferView &view = asset.bufferViews[index];
    if (view.bufferIndex >= asset.buffers.size()) return {};
    const std::span<const std::byte> bytes = loadedBytes(asset.buffers[view.bufferIndex].data);
    if (view.byteOffset > bytes.size() || view.byteLength > bytes.size() - view.byteOffset) return {};
    return bytes.subspan(view.byteOffset, view.byteLength);
}

/* MARK: - Primitives */

/* The accessor of an attribute that has a value for every vertex, in the
   kind asked for; NULL when the primitive has none that can be read. */
const fg::Accessor *attribute(
    const fg::Asset &asset, const fg::Primitive &primitive, std::string_view name, std::size_t count,
    std::initializer_list<fg::AccessorType> kinds) {
    const auto found = primitive.findAttribute(name);
    if (found == primitive.attributes.end() || found->accessorIndex >= asset.accessors.size()) return nullptr;
    const fg::Accessor &accessor = asset.accessors[found->accessorIndex];
    if (accessor.count != count) return nullptr;
    if (std::find(kinds.begin(), kinds.end(), accessor.type) == kinds.end()) return nullptr;
    if (fg::validateAccessorBounds(asset, accessor) != fg::Error::None) return nullptr;
    return &accessor;
}

uint8_t unitByte(float value) {
    if (!(value > 0.f)) return 0;
    if (value >= 1.f) return 255;
    return (uint8_t)std::lround(value * 255.f);
}

void readFloats(const uint8_t *from, float *out, int count) { std::memcpy(out, from, sizeof(float) * (size_t)count); }

/* Normals from the triangles: each vertex gets the sum of the normals of
   the triangles it is in, each as large as its triangle, made 1 long. */
void makeNormals(PrimitiveStore &store, int topology) {
    const std::size_t vertexCount = store.vertices.size() / KV3D_VERTEX_SIZE;
    std::vector<float> sums(vertexCount * 3, 0.f);
    auto add = [&](uint32_t a, uint32_t b, uint32_t c) {
        float pa[3], pb[3], pc[3];
        readFloats(&store.vertices[(size_t)a * KV3D_VERTEX_SIZE], pa, 3);
        readFloats(&store.vertices[(size_t)b * KV3D_VERTEX_SIZE], pb, 3);
        readFloats(&store.vertices[(size_t)c * KV3D_VERTEX_SIZE], pc, 3);
        const float u[3] = {pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]};
        const float v[3] = {pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]};
        const float normal[3] = {u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]};
        for (uint32_t index : {a, b, c}) {
            for (int axis = 0; axis < 3; axis++) sums[(size_t)index * 3 + (size_t)axis] += normal[axis];
        }
    };
    const std::vector<uint32_t> &indices = store.indices;
    if (topology == KV3D_TRIANGLES) {
        for (std::size_t at = 0; at + 2 < indices.size(); at += 3) add(indices[at], indices[at + 1], indices[at + 2]);
    } else if (topology == KV3D_TRIANGLE_STRIP) {
        /* Every other triangle of a strip is wound the other way. */
        for (std::size_t at = 0; at + 2 < indices.size(); at++) {
            if (at & 1) {
                add(indices[at + 1], indices[at], indices[at + 2]);
            } else {
                add(indices[at], indices[at + 1], indices[at + 2]);
            }
        }
    }
    for (std::size_t vertex = 0; vertex < vertexCount; vertex++) {
        float normal[3] = {sums[vertex * 3], sums[vertex * 3 + 1], sums[vertex * 3 + 2]};
        const float length = std::sqrt(normal[0] * normal[0] + normal[1] * normal[1] + normal[2] * normal[2]);
        if (length > 0.f) {
            for (float &part : normal) part /= length;
        } else {
            /* In no triangle, or only in ones without a size. */
            normal[0] = 0.f;
            normal[1] = 0.f;
            normal[2] = 1.f;
        }
        std::memcpy(&store.vertices[vertex * KV3D_VERTEX_SIZE + KV3D_VERTEX_NORMAL], normal, sizeof(normal));
    }
}

/* False for a primitive that has nothing to draw. */
bool readPrimitive(
    const fg::Asset &asset, const fg::Primitive &primitive, const std::string &where, PrimitiveStore &store,
    kv3d_primitive &out) {
    const auto positions = primitive.findAttribute("POSITION");
    if (positions == primitive.attributes.end()) return false;
    if (positions->accessorIndex >= asset.accessors.size()) fail(where + ": POSITION names an accessor that is not there");
    const fg::Accessor &position = asset.accessors[positions->accessorIndex];
    if (position.type != fg::AccessorType::Vec3) fail(where + ": POSITION is not 3 numbers a vertex");
    if (position.count == 0) return false;
    if (fg::validateAccessorBounds(asset, position) != fg::Error::None) {
        fail(where + ": POSITION reaches outside its buffer");
    }
    const std::size_t count = position.count;
    if (count > std::numeric_limits<uint32_t>::max()) fail(where + ": more vertices than an index can name");

    store.vertices.assign(count * KV3D_VERTEX_SIZE, 0);
    uint8_t *vertices = store.vertices.data();
    fg::copyFromAccessor<fg::math::fvec3, KV3D_VERTEX_SIZE>(asset, position, vertices + KV3D_VERTEX_POSITION);

    const fg::Accessor *normal = attribute(asset, primitive, "NORMAL", count, {fg::AccessorType::Vec3});
    if (normal) fg::copyFromAccessor<fg::math::fvec3, KV3D_VERTEX_SIZE>(asset, *normal, vertices + KV3D_VERTEX_NORMAL);

    const fg::Accessor *texcoord = attribute(asset, primitive, "TEXCOORD_0", count, {fg::AccessorType::Vec2});
    if (texcoord) {
        fg::copyFromAccessor<fg::math::fvec2, KV3D_VERTEX_SIZE>(asset, *texcoord, vertices + KV3D_VERTEX_TEXCOORD);
    }

    const fg::Accessor *color =
        attribute(asset, primitive, "COLOR_0", count, {fg::AccessorType::Vec3, fg::AccessorType::Vec4});
    if (color && color->type == fg::AccessorType::Vec4) {
        fg::iterateAccessorWithIndex<fg::math::fvec4>(asset, *color, [&](fg::math::fvec4 value, std::size_t index) {
            uint8_t *at = vertices + index * KV3D_VERTEX_SIZE + KV3D_VERTEX_COLOR;
            for (std::size_t part = 0; part < 4; part++) at[part] = unitByte(value[part]);
        });
    } else if (color) {
        fg::iterateAccessorWithIndex<fg::math::fvec3>(asset, *color, [&](fg::math::fvec3 value, std::size_t index) {
            uint8_t *at = vertices + index * KV3D_VERTEX_SIZE + KV3D_VERTEX_COLOR;
            for (std::size_t part = 0; part < 3; part++) at[part] = unitByte(value[part]);
            at[3] = 255;
        });
    } else {
        for (std::size_t index = 0; index < count; index++) {
            std::memset(vertices + index * KV3D_VERTEX_SIZE + KV3D_VERTEX_COLOR, 255, 4);
        }
    }

    /* The indices, or every vertex as it comes. */
    std::vector<uint32_t> indices;
    if (primitive.indicesAccessor.has_value()) {
        if (primitive.indicesAccessor.value() >= asset.accessors.size()) {
            fail(where + ": its indices name an accessor that is not there");
        }
        const fg::Accessor &accessor = asset.accessors[primitive.indicesAccessor.value()];
        if (accessor.type != fg::AccessorType::Scalar || fg::validateAccessorBounds(asset, accessor) != fg::Error::None) {
            fail(where + ": its indices cannot be read");
        }
        indices.resize(accessor.count);
        fg::iterateAccessorWithIndex<std::uint32_t>(
            asset, accessor, [&](std::uint32_t value, std::size_t index) { indices[index] = value; });
        for (uint32_t index : indices) {
            if (index >= count) fail(where + ": an index names a vertex that is not there");
        }
    } else {
        indices.resize(count);
        for (std::size_t index = 0; index < count; index++) indices[index] = (uint32_t)index;
    }

    int topology = KV3D_TRIANGLES;
    switch (primitive.type) {
    case fg::PrimitiveType::Points: topology = KV3D_POINTS; break;
    case fg::PrimitiveType::Lines: topology = KV3D_LINES; break;
    case fg::PrimitiveType::LineStrip: topology = KV3D_LINE_STRIP; break;
    case fg::PrimitiveType::LineLoop:
        /* A strip that ends where it began. */
        topology = KV3D_LINE_STRIP;
        if (!indices.empty()) indices.push_back(indices.front());
        break;
    case fg::PrimitiveType::Triangles: topology = KV3D_TRIANGLES; break;
    case fg::PrimitiveType::TriangleStrip: topology = KV3D_TRIANGLE_STRIP; break;
    case fg::PrimitiveType::TriangleFan: {
        /* Every triangle of a fan has its first vertex. */
        topology = KV3D_TRIANGLES;
        std::vector<uint32_t> triangles;
        for (std::size_t at = 1; at + 1 < indices.size(); at++) {
            triangles.insert(triangles.end(), {indices[0], indices[at], indices[at + 1]});
        }
        indices = std::move(triangles);
        break;
    }
    }
    if (indices.empty()) return false;
    store.indices = std::move(indices);

    if (!normal) makeNormals(store, topology);

    out = kv3d_primitive{};
    out.vertices = store.vertices.data();
    out.vertex_count = count;
    out.indices = store.indices.data();
    out.index_count = store.indices.size();
    out.topology = topology;
    out.material = indexOr(primitive.materialIndex);
    out.has_normals = normal ? 1 : 0;
    out.has_texcoords = texcoord ? 1 : 0;
    out.has_colors = color ? 1 : 0;
    for (int axis = 0; axis < 3; axis++) {
        out.bounds_min[axis] = std::numeric_limits<float>::max();
        out.bounds_max[axis] = std::numeric_limits<float>::lowest();
    }
    for (std::size_t index = 0; index < count; index++) {
        float at[3];
        readFloats(vertices + index * KV3D_VERTEX_SIZE, at, 3);
        for (int axis = 0; axis < 3; axis++) {
            out.bounds_min[axis] = std::min(out.bounds_min[axis], at[axis]);
            out.bounds_max[axis] = std::max(out.bounds_max[axis], at[axis]);
        }
    }
    return true;
}

/* MARK: - The rest of a file */

void readMeshes(Store &store) {
    const fg::Asset &asset = store.source;
    store.meshData.resize(asset.meshes.size());
    store.meshes.resize(asset.meshes.size());
    for (std::size_t index = 0; index < asset.meshes.size(); index++) {
        const fg::Mesh &mesh = asset.meshes[index];
        MeshStore &kept = store.meshData[index];
        /* Room for all of them first: what is handed out points into it. */
        kept.data.reserve(mesh.primitives.size());
        kept.primitives.reserve(mesh.primitives.size());
        for (std::size_t part = 0; part < mesh.primitives.size(); part++) {
            const std::string where = "mesh " + std::to_string(index) +
                                      (mesh.name.empty() ? "" : " (\"" + mesh.name + "\")") + ", primitive " +
                                      std::to_string(part);
            kept.data.emplace_back();
            kv3d_primitive primitive{};
            if (readPrimitive(asset, mesh.primitives[part], where, kept.data.back(), primitive)) {
                if (primitive.material >= (int)asset.materials.size()) primitive.material = -1;
                kept.primitives.push_back(primitive);
            } else {
                kept.data.pop_back();
            }
        }
        store.meshes[index] = kv3d_mesh{mesh.name.c_str(), kept.primitives.data(), kept.primitives.size()};
    }
}

void readMaterials(Store &store) {
    const fg::Asset &asset = store.source;
    const int textureCount = (int)asset.textures.size();
    auto known = [&](int texture) { return texture < textureCount ? texture : -1; };
    store.materials.reserve(asset.materials.size());
    for (const fg::Material &material : asset.materials) {
        kv3d_material out{};
        out.name = material.name.c_str();
        for (std::size_t part = 0; part < 4; part++) out.base_color[part] = (float)material.pbrData.baseColorFactor[part];
        out.metallic = (float)material.pbrData.metallicFactor;
        out.roughness = (float)material.pbrData.roughnessFactor;
        for (std::size_t part = 0; part < 3; part++) out.emissive[part] = (float)material.emissiveFactor[part];
        out.emissive_strength = (float)material.emissiveStrength;
        out.alpha_cutoff = (float)material.alphaCutoff;
        out.normal_scale = material.normalTexture.has_value() ? (float)material.normalTexture->scale : 1.f;
        switch (material.alphaMode) {
        case fg::AlphaMode::Opaque: out.alpha_mode = KV3D_ALPHA_OPAQUE; break;
        case fg::AlphaMode::Mask: out.alpha_mode = KV3D_ALPHA_MASK; break;
        case fg::AlphaMode::Blend: out.alpha_mode = KV3D_ALPHA_BLEND; break;
        }
        out.double_sided = material.doubleSided ? 1 : 0;
        out.unlit = material.unlit ? 1 : 0;
        out.base_color_texture = known(textureOf(material.pbrData.baseColorTexture));
        out.metallic_roughness_texture = known(textureOf(material.pbrData.metallicRoughnessTexture));
        out.normal_texture = known(textureOf(material.normalTexture));
        out.occlusion_texture = known(textureOf(material.occlusionTexture));
        out.emissive_texture = known(textureOf(material.emissiveTexture));
        store.materials.push_back(out);
    }
}

void readTextures(Store &store, const std::filesystem::path &directory) {
    const fg::Asset &asset = store.source;
    store.samplers.reserve(asset.samplers.size());
    for (const fg::Sampler &sampler : asset.samplers) {
        kv3d_sampler out{};
        out.mag_filter = sampler.magFilter.has_value() ? (int)sampler.magFilter.value() : 0;
        out.min_filter = sampler.minFilter.has_value() ? (int)sampler.minFilter.value() : 0;
        out.wrap_s = (int)sampler.wrapS;
        out.wrap_t = (int)sampler.wrapT;
        store.samplers.push_back(out);
    }

    store.textures.reserve(asset.textures.size());
    for (const fg::Texture &texture : asset.textures) {
        kv3d_texture out{};
        out.name = texture.name.c_str();
        /* The plain image, else the WebP one: both are decoded by what
           decodes images here. */
        out.image = indexOr(texture.imageIndex);
        if (out.image < 0) out.image = indexOr(texture.webpImageIndex);
        if (out.image >= (int)asset.images.size()) out.image = -1;
        out.sampler = indexOr(texture.samplerIndex);
        if (out.sampler >= (int)asset.samplers.size()) out.sampler = -1;
        store.textures.push_back(out);
    }

    store.images.reserve(asset.images.size());
    /* Room for all of them first: what is handed out points into it. */
    store.imagePaths.resize(asset.images.size());
    for (std::size_t index = 0; index < asset.images.size(); index++) {
        const fg::Image &image = asset.images[index];
        kv3d_image out{};
        out.name = image.name.c_str();
        out.mime_type = "";
        out.path = "";
        auto bytes = [&](std::span<const std::byte> data, fg::MimeType type) {
            out.data = data.empty() ? nullptr : (const uint8_t *)data.data();
            out.size = data.size();
            out.mime_type = mimeName(type);
        };
        std::visit(
            fg::visitor{
                [](const auto &) {},
                [&](const fg::sources::BufferView &view) {
                    bytes(viewBytes(asset, view.bufferViewIndex), view.mimeType);
                },
                [&](const fg::sources::Array &array) { bytes(std::span<const std::byte>(array.bytes), array.mimeType); },
                [&](const fg::sources::Vector &vector) {
                    bytes(std::span<const std::byte>(vector.bytes), vector.mimeType);
                },
                [&](const fg::sources::ByteView &view) { bytes(view.bytes, view.mimeType); },
                [&](const fg::sources::URI &uri) {
                    out.mime_type = mimeName(uri.mimeType);
                    if (!uri.uri->isLocalPath()) return;
                    std::filesystem::path path = uri.uri->fspath();
                    if (path.is_relative() && !directory.empty()) path = directory / path;
                    store.imagePaths[index] = path.lexically_normal().string();
                    out.path = store.imagePaths[index].c_str();
                },
            },
            image.data);
        store.images.push_back(out);
    }
}

void readNodes(Store &store) {
    const fg::Asset &asset = store.source;
    const int nodeCount = (int)asset.nodes.size();
    store.nodes.reserve(asset.nodes.size());
    store.nodeChildren.resize(asset.nodes.size());
    for (std::size_t index = 0; index < asset.nodes.size(); index++) {
        const fg::Node &node = asset.nodes[index];
        kv3d_node out{};
        out.name = node.name.c_str();
        /* Every node was taken apart when it was read: see load(). */
        fg::TRS place;
        if (const fg::TRS *given = std::get_if<fg::TRS>(&node.transform)) {
            place = *given;
        } else {
            fg::math::decomposeTransformMatrix(
                std::get<fg::math::nmat4x4>(node.transform), place.scale, place.rotation, place.translation);
        }
        for (std::size_t part = 0; part < 3; part++) {
            out.translation[part] = (float)place.translation[part];
            out.scale[part] = (float)place.scale[part];
        }
        for (std::size_t part = 0; part < 4; part++) out.rotation[part] = (float)place.rotation[part];
        out.mesh = indexOr(node.meshIndex);
        if (out.mesh >= (int)asset.meshes.size()) out.mesh = -1;
        out.visible = node.visible ? 1 : 0;
        std::vector<int> &children = store.nodeChildren[index];
        for (std::size_t child : node.children) {
            if ((int)child < nodeCount && child != index) children.push_back((int)child);
        }
        out.children = children.data();
        out.child_count = children.size();
        store.nodes.push_back(out);
    }

    store.scenes.reserve(asset.scenes.size());
    store.sceneNodes.resize(asset.scenes.size());
    for (std::size_t index = 0; index < asset.scenes.size(); index++) {
        const fg::Scene &scene = asset.scenes[index];
        std::vector<int> &nodes = store.sceneNodes[index];
        for (std::size_t node : scene.nodeIndices) {
            if ((int)node < nodeCount) nodes.push_back((int)node);
        }
        store.scenes.push_back(kv3d_scene{scene.name.c_str(), nodes.data(), nodes.size()});
    }
}

/* A tree has no node twice. A file that has one under itself would be
   walked without end by whoever places it. */
void checkTree(const Store &store) {
    const std::size_t count = store.nodes.size();
    /* 0 not seen, 1 being walked, 2 done. */
    std::vector<uint8_t> state(count, 0);
    std::vector<std::pair<int, std::size_t>> stack;
    for (std::size_t root = 0; root < count; root++) {
        if (state[root]) continue;
        stack.push_back({(int)root, 0});
        state[root] = 1;
        while (!stack.empty()) {
            auto &[node, next] = stack.back();
            const std::vector<int> &children = store.nodeChildren[(size_t)node];
            if (next == children.size()) {
                state[(size_t)node] = 2;
                stack.pop_back();
                continue;
            }
            const int child = children[next++];
            if (state[(size_t)child] == 1) fail("node " + std::to_string(child) + " is under itself");
            if (state[(size_t)child] == 0) {
                state[(size_t)child] = 1;
                stack.push_back({child, 0});
            }
        }
    }
}

/* MARK: - Loading */

/* What a file may use and still be read. What is not listed and is
   required by a file stops the load: its meshes could not be read
   (Draco, meshopt) or its images not decoded (KTX2). */
constexpr fg::Extensions kExtensions =
    fg::Extensions::KHR_texture_transform | fg::Extensions::KHR_mesh_quantization |
    fg::Extensions::KHR_lights_punctual | fg::Extensions::EXT_texture_webp |
    fg::Extensions::KHR_materials_specular | fg::Extensions::KHR_materials_ior |
    fg::Extensions::KHR_materials_iridescence | fg::Extensions::KHR_materials_volume |
    fg::Extensions::KHR_materials_transmission | fg::Extensions::KHR_materials_clearcoat |
    fg::Extensions::KHR_materials_emissive_strength | fg::Extensions::KHR_materials_sheen |
    fg::Extensions::KHR_materials_unlit | fg::Extensions::KHR_materials_anisotropy |
    fg::Extensions::KHR_materials_pbrSpecularGlossiness | fg::Extensions::KHR_materials_dispersion |
    fg::Extensions::KHR_materials_variants | fg::Extensions::KHR_materials_diffuse_transmission |
    fg::Extensions::KHR_node_visibility | fg::Extensions::GODOT_single_root;

kv3d_asset *load(fg::GltfDataGetter &data, const std::filesystem::path &directory) {
    fg::Parser parser(kExtensions);
    /* Every node comes as a translation, a rotation and a scale. The
       buffers beside a .gltf are read when there is a folder to find them
       in (fastgltf refuses to look for them without one); its images are
       left as the paths they are, for whoever decodes them to open. */
    fg::Options options = fg::Options::DecomposeNodeMatrices;
    if (!directory.empty()) options = options | fg::Options::LoadExternalBuffers;
    auto parsed = parser.loadGltf(data, directory, options, fg::Category::OnlyRenderable);
    if (parsed.error() != fg::Error::None) {
        std::string message(fg::getErrorMessage(parsed.error()));
        if (message.empty()) message = std::string(fg::getErrorName(parsed.error()));
        if (parsed.error() == fg::Error::MissingExtensions || parsed.error() == fg::Error::UnknownRequiredExtension) {
            message += " (meshes compressed with Draco or meshopt, and images as KTX2, are not read)";
        }
        fail(message);
    }

    auto store = std::make_unique<Store>();
    store->source = std::move(parsed.get());
    /* What the meshes are read from has to be in memory by now. */
    for (const fg::Buffer &buffer : store->source.buffers) {
        if (buffer.byteLength > 0 && loadedBytes(buffer.data).empty()) {
            std::string named = buffer.name.empty() ? "" : " \"" + std::string(buffer.name) + "\"";
            if (const auto *uri = std::get_if<fg::sources::URI>(&buffer.data)) {
                named = " \"" + std::string(uri->uri->string()) + "\"";
            }
            fail(
                "the buffer" + named + " is not in the file, and " +
                (directory.empty() ? "the file was given as bytes: say which folder it is from"
                                   : "could not be read from beside it"));
        }
    }
    readMeshes(*store);
    readMaterials(*store);
    readTextures(*store, directory);
    readNodes(*store);
    checkTree(*store);

    const fg::Asset &asset = store->source;
    kv3d_asset &out = store->asset;
    out.meshes = store->meshes.data();
    out.mesh_count = store->meshes.size();
    out.materials = store->materials.data();
    out.material_count = store->materials.size();
    out.textures = store->textures.data();
    out.texture_count = store->textures.size();
    out.samplers = store->samplers.data();
    out.sampler_count = store->samplers.size();
    out.images = store->images.data();
    out.image_count = store->images.size();
    out.nodes = store->nodes.data();
    out.node_count = store->nodes.size();
    out.scenes = store->scenes.data();
    out.scene_count = store->scenes.size();
    out.default_scene = -1;
    if (!store->scenes.empty()) {
        out.default_scene = asset.defaultScene.has_value() ? (int)asset.defaultScene.value() : 0;
        if (out.default_scene >= (int)store->scenes.size()) out.default_scene = 0;
    }
    out.generator = asset.assetInfo.generator.c_str();
    out.copyright = asset.assetInfo.copyright.c_str();
    return &store.release()->asset;
}

void report(char *error, size_t size, const std::string &message) {
    if (error && size) std::snprintf(error, size, "%s", message.c_str());
}

template <typename Load> kv3d_asset *guarded(char *error, size_t size, Load &&work) {
    try {
        return work();
    } catch (const Failure &failure) {
        report(error, size, failure.message);
    } catch (const std::exception &exception) {
        report(error, size, exception.what());
    } catch (...) {
        report(error, size, "the file could not be read");
    }
    return nullptr;
}

#define KV3D_TEXT_(value) #value
#define KV3D_TEXT(value) KV3D_TEXT_(value)

} // namespace

/* MARK: - The functions */

extern "C" kv3d_asset *kv3d_gltf_load_path(const char *path, char *error, size_t error_size) {
    return guarded(error, error_size, [&]() -> kv3d_asset * {
        if (!path) fail("no path was given");
        const std::filesystem::path file =
            std::filesystem::path(std::u8string_view((const char8_t *)path, std::strlen(path)));
        auto data = fg::GltfDataBuffer::FromPath(file);
        if (data.error() != fg::Error::None) fail("the file could not be opened");
        /* A file named without a folder is in the one the process is in. */
        const std::filesystem::path folder = file.parent_path();
        return load(data.get(), folder.empty() ? std::filesystem::path(".") : folder);
    });
}

extern "C" kv3d_asset *kv3d_gltf_load_bytes(
    const void *bytes, size_t size, const char *directory, char *error, size_t error_size) {
    return guarded(error, error_size, [&]() -> kv3d_asset * {
        if (!bytes || size == 0) fail("no bytes were given");
        auto data = fg::GltfDataBuffer::FromBytes((const std::byte *)bytes, size);
        if (data.error() != fg::Error::None) fail("out of memory for the file");
        std::filesystem::path folder;
        if (directory && *directory) {
            folder = std::filesystem::path(std::u8string_view((const char8_t *)directory, std::strlen(directory)));
        }
        return load(data.get(), folder);
    });
}

extern "C" void kv3d_gltf_free(kv3d_asset *asset) {
    /* The asset is the first thing its store holds. */
    delete reinterpret_cast<Store *>(asset);
}

extern "C" const char *kv3d_gltf_fastgltf_version(void) { return KV3D_TEXT(FASTGLTF_VERSION); }
