# kivy_vk_3d.gltf: what fastgltf reads of a file, as the loader hands it on.
#
# Every file is written by the test that reads it, so what it holds is
# known: as a .gltf with its buffer in it, as a .glb, and as a .gltf with
# its buffer and its image beside it.

from __future__ import annotations

import gc
import json
import struct
from pathlib import Path

import pytest

from kivy_vk_3d import gltf

from helpers import (
    BLUE, BYTE, FLOAT, GREEN, RED, SQUARE, SQUARE_INDICES, SQUARE_UV, UBYTE,
    UINT, USHORT, WHITE, GltfFile, png, square)

VERTEX = struct.Struct('<3f3f2f4B')


def vertices(primitive: gltf.Primitive) -> list[tuple]:
    data = bytes(primitive.vertices)
    assert len(data) == primitive.vertex_count * gltf.VERTEX_SIZE
    return [
        VERTEX.unpack_from(data, index * gltf.VERTEX_SIZE)
        for index in range(primitive.vertex_count)]


def indices(primitive: gltf.Primitive) -> list[int]:
    return list(memoryview(primitive.indices))


def test_the_standard_vertex() -> None:
    assert gltf.VERTEX_SIZE == VERTEX.size == 36
    assert gltf.VERTEX_LAYOUT == (
        ('position', 0, '3f'), ('normal', 12, '3f'), ('texcoord', 24, '2f'),
        ('color', 32, '4B'))
    assert gltf.fastgltf_version == '1.0.3'


def test_a_triangle_of_positions_alone() -> None:
    # No indices, no normals, no colours: all three are made.
    file = GltfFile()
    file.scene(file.node(mesh=file.mesh(file.primitive(
        (0., 0., 0., 1., 0., 0., 0., 1., 0.)))))
    asset = gltf.load(file.text().encode())

    assert len(asset.meshes) == 1
    primitive = asset.meshes[0].primitives[0]
    assert primitive.mode == 'triangles'
    assert primitive.vertex_count == 3 and primitive.index_count == 3
    assert indices(primitive) == [0, 1, 2]
    assert not primitive.has_normals
    assert not primitive.has_texcoords and not primitive.has_colors
    assert primitive.material is None
    assert primitive.bounds == ((0., 0., 0.), (1., 1., 0.))
    for vertex, position in zip(
            vertices(primitive), ((0, 0, 0), (1, 0, 0), (0, 1, 0))):
        assert vertex[0:3] == position
        # Counter-clockwise seen from +z: that is where the front is.
        assert vertex[3:6] == (0., 0., 1.)
        assert vertex[6:8] == (0., 0.)
        assert vertex[8:12] == (255, 255, 255, 255)


def test_everything_a_vertex_has() -> None:
    file = GltfFile()
    normals = (0., 0., 1.) * 4
    colors = (1., 0., 0., 0., 1., 0., 0., 0., 1., 1., 1., 1.)
    file.scene(file.node(mesh=file.mesh(file.primitive(
        SQUARE, indices=SQUARE_INDICES,
        NORMAL=file.accessor(normals, 'VEC3'),
        TEXCOORD_0=file.accessor(SQUARE_UV, 'VEC2'),
        COLOR_0=file.accessor(colors, 'VEC3')))))
    primitive = gltf.load(file.binary()).meshes[0].primitives[0]

    assert primitive.has_normals and primitive.has_texcoords
    assert primitive.has_colors
    assert indices(primitive) == list(SQUARE_INDICES)
    got = vertices(primitive)
    assert [vertex[0:3] for vertex in got] == [
        (-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]
    assert all(vertex[3:6] == (0, 0, 1) for vertex in got)
    # As the file has them: (0, 0) is the top left of the image.
    assert [vertex[6:8] for vertex in got] == [
        (0, 1), (1, 1), (1, 0), (0, 0)]
    assert [vertex[8:12] for vertex in got] == [RED, GREEN, BLUE, WHITE]


def test_accessors_of_other_types_are_converted() -> None:
    # Texture coordinates as bytes from 0 to 255 for 0 to 1, colours as
    # bytes with their alpha, indices of 8 and of 32 bits.
    for index_type in (UBYTE, UINT):
        file = GltfFile()
        file.scene(file.node(mesh=file.mesh(file.primitive(
            SQUARE, indices=SQUARE_INDICES, index_type=index_type,
            TEXCOORD_0=file.accessor(
                (0, 255, 255, 255, 255, 0, 0, 0), 'VEC2', UBYTE, True),
            COLOR_0=file.accessor(
                (255, 0, 0, 128, 0, 255, 0, 255, 0, 0, 255, 255,
                 255, 255, 255, 0), 'VEC4', UBYTE, True)))))
        primitive = gltf.load(file.text().encode()).meshes[0].primitives[0]
        assert indices(primitive) == list(SQUARE_INDICES)
        got = vertices(primitive)
        assert [vertex[6:8] for vertex in got] == [
            (0, 1), (1, 1), (1, 0), (0, 0)]
        assert [vertex[8:12] for vertex in got] == [
            (255, 0, 0, 128), (0, 255, 0, 255), (0, 0, 255, 255),
            (255, 255, 255, 0)]


def test_fans_and_loops_are_rewritten() -> None:
    file = GltfFile()
    fan = file.primitive(SQUARE, mode=6)
    loop = file.primitive(SQUARE, mode=2)
    strip = file.primitive(SQUARE, indices=(0, 1, 3, 2), mode=5)
    points = file.primitive(SQUARE, mode=0)
    lines = file.primitive(SQUARE, mode=1)
    file.scene(file.node(mesh=file.mesh(fan, loop, strip, points, lines)))
    primitives = gltf.load(file.text().encode()).meshes[0].primitives

    assert [primitive.mode for primitive in primitives] == [
        'triangles', 'line_strip', 'triangle_strip', 'points', 'lines']
    # Every triangle of a fan has its first vertex.
    assert indices(primitives[0]) == [0, 1, 2, 0, 2, 3]
    # A loop is a strip that ends where it began.
    assert indices(primitives[1]) == [0, 1, 2, 3, 0]
    assert indices(primitives[2]) == [0, 1, 3, 2]
    # A fan and a strip without normals get them from their triangles.
    for primitive in primitives[0], primitives[2]:
        assert all(
            vertex[3:6] == (0., 0., 1.) for vertex in vertices(primitive))


def test_materials_textures_and_images() -> None:
    picture = png(2, 2, ((RED, GREEN), (BLUE, WHITE)))
    file = square(uv=True, image=picture, material={
        'name': 'painted',
        'pbrMetallicRoughness': {
            'baseColorFactor': [.5, .25, 1., .75], 'metallicFactor': .25,
            'roughnessFactor': .5},
        'emissiveFactor': [1., .5, 0.], 'alphaMode': 'MASK',
        'alphaCutoff': .25, 'doubleSided': True})
    asset = gltf.load(file.binary())

    assert asset.meshes[0].primitives[0].material == 0
    material = asset.materials[0]
    assert material.name == 'painted'
    assert material.base_color_factor == (.5, .25, 1., .75)
    assert material.metallic_factor == .25
    assert material.roughness_factor == .5
    assert material.emissive_factor == (1., .5, 0.)
    assert material.emissive_strength == 1.
    assert material.alpha_mode == 'mask' and material.alpha_cutoff == .25
    assert material.double_sided and not material.unlit
    assert material.base_color_texture == 0
    assert material.normal_texture is None

    texture = asset.textures[0]
    assert texture.image == 0 and texture.sampler == 0
    sampler = asset.samplers[0]
    assert sampler.mag_filter == 'nearest' and sampler.min_filter == 'nearest'
    assert sampler.wrap_s == 'clamp_to_edge'
    assert sampler.wrap_t == 'clamp_to_edge'
    image = asset.images[0]
    assert image.mime_type == 'image/png'
    assert image.path is None
    assert bytes(image.data) == picture
    assert image.data.tobytes() == picture


def test_the_defaults_of_a_material() -> None:
    asset = gltf.load(square(material={}).text().encode())
    material = asset.materials[0]
    assert material.base_color_factor == (1., 1., 1., 1.)
    assert material.alpha_mode == 'opaque'
    assert not material.double_sided
    assert material.base_color_texture is None
    assert asset.textures == () and asset.images == ()


def test_nodes_and_scenes() -> None:
    file = GltfFile()
    mesh = file.mesh(file.primitive(SQUARE, indices=SQUARE_INDICES))
    child = file.node(
        name='child', mesh=mesh, translation=[1., 2., 3.],
        rotation=[0., 0., 0.7071068, 0.7071068], scale=[2., 2., 2.])
    # A matrix: moved by (4, 5, 6) and twice as large along x.
    by_matrix = file.node(name='matrix', matrix=[
        2., 0., 0., 0., 0., 1., 0., 0., 0., 0., 1., 0., 4., 5., 6., 1.])
    parent = file.node(name='parent', children=[child, by_matrix])
    other = file.node(name='elsewhere')
    file.scene(parent)
    file.scene(other)
    file.json['scene'] = 0
    asset = gltf.load(file.text().encode())

    assert [node.name for node in asset.nodes] == [
        'child', 'matrix', 'parent', 'elsewhere']
    assert asset.scene == 0
    assert [scene.nodes for scene in asset.scenes] == [(parent, ), (other, )]
    assert asset.nodes[parent].children == (child, by_matrix)
    assert asset.nodes[parent].mesh is None
    assert asset.nodes[parent].translation == (0., 0., 0.)
    assert asset.nodes[parent].rotation == (0., 0., 0., 1.)
    assert asset.nodes[parent].scale == (1., 1., 1.)

    node = asset.nodes[child]
    assert node.mesh == mesh and node.visible
    assert node.translation == (1., 2., 3.)
    assert node.rotation == pytest.approx((0., 0., 0.7071068, 0.7071068))
    assert node.scale == (2., 2., 2.)

    node = asset.nodes[by_matrix]
    assert node.translation == pytest.approx((4., 5., 6.))
    assert node.rotation == pytest.approx((0., 0., 0., 1.))
    assert node.scale == pytest.approx((2., 1., 1.))
    assert asset.generator == 'kivy-vk-3d tests'


def test_a_file_with_its_buffer_and_image_beside_it(tmp_path: Path) -> None:
    file = square(uv=True, material={})
    file.json['materials'][0]['pbrMetallicRoughness'] = {
        'baseColorTexture': {'index': file.add('textures', {
            'source': file.add('images', {'uri': 'skin/wood.png'})})}}
    path = file.write(tmp_path)
    asset = gltf.load(path)
    assert asset.meshes[0].primitives[0].vertex_count == 4
    image = asset.images[0]
    assert image.data is None
    assert Path(image.path) == tmp_path / 'skin' / 'wood.png'
    # A path as text is the same file.
    assert gltf.load(str(path)).meshes[0].primitives[0].index_count == 6

    # From its bytes the file has no folder, unless it is told one.
    with pytest.raises(gltf.GltfError):
        gltf.load(path.read_bytes())
    asset = gltf.load(path.read_bytes(), directory=tmp_path)
    assert asset.meshes[0].primitives[0].vertex_count == 4


def test_what_was_read_outlives_the_asset() -> None:
    picture = png(1, 1, ((RED, ), ))
    asset = gltf.load(square(uv=True, image=picture, material={}).binary())
    primitive = asset.meshes[0].primitives[0]
    held = memoryview(primitive.vertices)
    image = asset.images[0].data
    before = bytes(held)
    del asset, primitive
    gc.collect()
    assert bytes(held) == before
    assert bytes(image) == picture
    assert held.readonly
    with pytest.raises((TypeError, BufferError)):
        held[0] = 1


def test_what_cannot_be_read_says_so(tmp_path: Path) -> None:
    with pytest.raises(gltf.GltfError, match='nowhere.glb'):
        gltf.load(tmp_path / 'nowhere.glb')
    with pytest.raises(gltf.GltfError):
        gltf.load(b'this is no glTF file')
    with pytest.raises(gltf.GltfError):
        gltf.load(b'')
    with pytest.raises(TypeError):
        gltf.load(12)

    # An index that names a vertex that is not there.
    file = GltfFile()
    file.scene(file.node(mesh=file.mesh(file.primitive(
        SQUARE, indices=(0, 1, 7)))))
    with pytest.raises(gltf.GltfError, match='not there'):
        gltf.load(file.text().encode())

    # An accessor that reaches outside its buffer.
    file = square()
    file.json['accessors'][0]['count'] = 400
    with pytest.raises(gltf.GltfError):
        gltf.load(file.text().encode())

    # Meshes that are compressed are not read, and the file says it needs
    # that.
    file = square()
    file.json['extensionsRequired'] = ['KHR_draco_mesh_compression']
    file.json['extensionsUsed'] = ['KHR_draco_mesh_compression']
    with pytest.raises(gltf.GltfError, match='Draco'):
        gltf.load(file.text().encode())

    # A node under itself would be walked without end.
    file = square()
    file.json['nodes'].append({'children': [2]})
    file.json['nodes'].append({'children': [1]})
    with pytest.raises(gltf.GltfError):
        gltf.load(file.text().encode())


def test_a_primitive_with_nothing_to_draw_is_left_out() -> None:
    file = GltfFile()
    file.accessor((0., 0., 1.) * 3, 'VEC3')
    file.scene(file.node(mesh=file.add('meshes', {'primitives': [
        {'attributes': {'NORMAL': 0}},
        file.primitive(SQUARE, indices=SQUARE_INDICES)]})))
    asset = gltf.load(file.text().encode())
    assert len(asset.meshes[0].primitives) == 1
    assert asset.meshes[0].primitives[0].vertex_count == 4


def test_signed_bytes_as_positions_are_read() -> None:
    # KHR_mesh_quantization: positions that are no floats.
    file = GltfFile()
    file.json['extensionsUsed'] = ['KHR_mesh_quantization']
    file.json['extensionsRequired'] = ['KHR_mesh_quantization']
    position = file.accessor(
        (-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0), 'VEC3', BYTE)
    file.json['accessors'][position]['min'] = [-1, -1, 0]
    file.json['accessors'][position]['max'] = [1, 1, 0]
    file.scene(file.node(mesh=file.add('meshes', {'primitives': [{
        'attributes': {'POSITION': position},
        'indices': file.accessor(SQUARE_INDICES, 'SCALAR', USHORT)}]})))
    primitive = gltf.load(file.text().encode()).meshes[0].primitives[0]
    assert [vertex[0:3] for vertex in vertices(primitive)] == [
        (-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]
    assert json.loads(file.text())['accessors'][position][
        'componentType'] == BYTE != FLOAT
