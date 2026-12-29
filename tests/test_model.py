# kivy_vk_3d.load: a glTF file as what a scene places, with its images as
# the textures of its materials.

from __future__ import annotations

from math import radians, tan
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from kivy.graphics.texture import Texture
from kivy_vk_3d import (
    Geometry, Look, Material, Model, Scene3D, gltf, load)

from helpers import (
    BLACK, BLUE, GREEN, RED, SQUARE, SQUARE_INDICES, WHITE, GltfFile, at,
    make_fbo, near, png, square)

if TYPE_CHECKING:
    from kivy.core.window import WindowBase
    from kivy.graphics import Fbo

SIZE: int = 200

#: Red and green in the top row, blue and white under them.
PICTURE: bytes = png(2, 2, ((RED, GREEN), (BLUE, WHITE)))


@pytest.fixture(autouse=True)
def window() -> WindowBase:
    from kivy.base import EventLoop
    EventLoop.ensure_window()
    return EventLoop.window


def shown(distance: float = 3.) -> tuple[Fbo, Scene3D]:
    fbo = make_fbo(SIZE, SIZE)
    scene = Scene3D(rect=(0, 0, SIZE, SIZE))
    fbo.add(scene)
    scene.camera.position = (0., 0., distance)
    # Everything as bright as it is painted.
    scene.ambient = 1.
    return fbo, scene


def pixel_of(x: float, y: float, distance: float = 3.) -> tuple[int, int]:
    half = distance * tan(radians(50.) * .5)
    return (
        int(SIZE * .5 + x / half * SIZE * .5),
        int(SIZE * .5 + y / half * SIZE * .5))


def test_a_model_with_its_own_picture() -> None:
    model = load(square(uv=True, image=PICTURE, material={
        'name': 'skin'}).binary(), name='card')
    assert isinstance(model, Model) and model.name == 'card'
    assert isinstance(model.asset, gltf.Asset)
    assert len(model.geometries) == 1 and len(model.materials) == 1
    assert model.bounds == ((-1., -1., 0.), (1., 1., 0.))

    material = model.materials[0]
    assert material.name == 'skin' and material.blend is None
    texture = material.textures['albedo']
    assert isinstance(texture, Texture) and texture is model.textures[0]
    assert texture.size == (2, 2)
    # Sampled the way the file says.
    assert texture.mag_filter == 'nearest' and texture.wrap == 'clamp_to_edge'

    fbo, scene = shown()
    node = scene.place(model)
    assert node.name == 'card' and node.find('square') is not None
    # The picture as it is: its first row at the top, and no colour of
    # one corner in another, which is what `nearest` asks for.
    assert near(at(fbo, *pixel_of(-.6, .6)), RED)
    assert near(at(fbo, *pixel_of(.6, .6)), GREEN)
    assert near(at(fbo, *pixel_of(-.6, -.6)), BLUE)
    assert near(at(fbo, *pixel_of(.6, -.6)), WHITE)
    assert near(at(fbo, *pixel_of(-.1, .1)), RED)
    assert near(at(fbo, *pixel_of(.1, -.1)), WHITE)


def test_a_model_in_several_places() -> None:
    model = load(square(material={'pbrMetallicRoughness': {
        'baseColorFactor': [1., 0., 0., 1.]}}).text().encode())
    fbo, scene = shown(6.)
    left = scene.place(model, position=(-1.5, 0., 0.), scale=.5)
    right = scene.place(model, position=(1.5, 0., 0.), scale=.5)
    assert left is not right and left.geometry is right.geometry
    assert near(at(fbo, *pixel_of(-1.5, 0., 6.)), RED)
    assert near(at(fbo, *pixel_of(1.5, 0., 6.)), RED)
    assert near(at(fbo, *pixel_of(0., 0., 6.)), BLACK)
    assert scene.draw_count == 2

    # The material is the model's: changed for one, changed for all...
    left.material.color = (0., 1., 0., 1.)
    assert near(at(fbo, *pixel_of(1.5, 0., 6.)), GREEN)
    # ...until one has its own.
    right.material = right.material.copy(color=(0., 0., 1., 1.))
    assert near(at(fbo, *pixel_of(-1.5, 0., 6.)), GREEN)
    assert near(at(fbo, *pixel_of(1.5, 0., 6.)), BLUE)
    # A model that is placed afterwards is as the file has it, but for
    # the material that was changed.
    assert model.root.material is left.material


def test_the_nodes_of_a_file_are_where_it_says() -> None:
    file = GltfFile()
    red = file.add('materials', {'pbrMetallicRoughness': {
        'baseColorFactor': [1., 0., 0., 1.]}})
    blue = file.add('materials', {'pbrMetallicRoughness': {
        'baseColorFactor': [0., 0., 1., 1.]}})
    small = [part * .3 for part in SQUARE]
    one = file.mesh(file.primitive(
        small, indices=SQUARE_INDICES, material=red))
    two = file.mesh(file.primitive(
        small, indices=SQUARE_INDICES, material=blue))
    child = file.node(name='child', mesh=two, translation=[0., 1., 0.])
    file.scene(file.node(
        name='parent', mesh=one, translation=[1., 0., 0.], children=[child]))
    # A node that is in no scene is not placed.
    file.node(name='spare', mesh=one, translation=[-1., -1., 0.])

    model = load(file.text().encode())
    fbo, scene = shown()
    node = scene.place(model)
    assert [part.name for part in node.walk()] == ['', 'parent', 'child']
    assert near(at(fbo, *pixel_of(1., 0.)), RED)
    assert near(at(fbo, *pixel_of(1., 1.)), BLUE)
    assert near(at(fbo, *pixel_of(-1., -1.)), BLACK)
    assert node.find('child').world_position == pytest.approx((1., 1., 0.))
    low, high = node.bounds
    assert low == pytest.approx((.7, -.3, 0.))
    assert high == pytest.approx((1.3, 1.3, 0.))

    # Without a scene: every node that is under no other.
    del file.json['scenes'], file.json['scene']
    model = load(file.text().encode())
    assert [part.name for part in model.root.children] == ['parent', 'spare']


def test_what_a_file_says_of_a_surface() -> None:
    # The colours of the vertices times the material's: white at the
    # bottom and red at the top, seen through yellow. A little above the
    # bottom and a little under the top, a little of the other is in each.
    colors = (1., 1., 1., 1.) * 2 + (1., 0., 0., 1.) * 2
    model = load(square(colors=colors, material={'pbrMetallicRoughness': {
        'baseColorFactor': [1., 1., 0., 1.]}}).text().encode())
    fbo, scene = shown()
    scene.place(model)
    assert near(at(fbo, *pixel_of(0., -.9)), (255, 242, 0, 255), 6)
    assert near(at(fbo, *pixel_of(0., .9)), (255, 13, 0, 255), 6)

    # One side, unless the file says two.
    scene.camera.position = (0., 0., -3.)
    assert near(at(fbo, SIZE // 2, SIZE // 2), BLACK)
    fbo, scene = shown()
    scene.place(load(square(material={'doubleSided': True}).text().encode()))
    scene.camera.position = (0., 0., -3.)
    assert near(at(fbo, SIZE // 2, SIZE // 2), WHITE)

    # Lets what is behind it show.
    model = load(square(material={
        'alphaMode': 'BLEND', 'pbrMetallicRoughness': {
            'baseColorFactor': [1., 0., 0., .5]}}).text().encode())
    assert model.materials[0].blend == 'alpha'
    fbo, scene = shown()
    scene.place(model)
    assert near(at(fbo, SIZE // 2, SIZE // 2), (128, 0, 0, 255), 4)

    # Not lit, and what it gives off by itself.
    file = square(material={
        'extensions': {'KHR_materials_unlit': {}},
        'pbrMetallicRoughness': {'baseColorFactor': [0., 1., 0., 1.]}})
    file.json['extensionsUsed'] = ['KHR_materials_unlit']
    fbo, scene = shown()
    scene.ambient = 0.
    scene.light_direction = (0., 0., 1.)
    scene.place(load(file.text().encode()))
    assert near(at(fbo, SIZE // 2, SIZE // 2), GREEN)
    model = load(square(material={
        'emissiveFactor': [0., 0., 1.]}).text().encode())
    look = model.materials[0].input
    assert isinstance(look, Look) and tuple(look.emissive) == (0., 0., 1.)
    fbo, scene = shown()
    scene.ambient = 0.
    scene.light_direction = (0., 0., 1.)
    scene.place(model)
    assert near(at(fbo, SIZE // 2, SIZE // 2), BLUE)


def test_where_a_surface_gives_off_light() -> None:
    # Black with a picture of where it glows: red on the left, nothing on
    # the right. The maps of the file that nothing here reads are not
    # decoded.
    file = square(uv=True, material={
        'emissiveFactor': [1., 1., 1.],
        'pbrMetallicRoughness': {'baseColorFactor': [0., 0., 0., 1.]}})
    glow = file.add('textures', {'source': file.image(
        png(2, 1, ((RED, BLACK), ))), 'sampler': file.add('samplers', {
            'magFilter': 9728, 'minFilter': 9728})})
    shade = file.add('textures', {'source': file.image(
        png(1, 1, ((BLUE, ), )))})
    file.json['materials'][0]['emissiveTexture'] = {'index': glow}
    file.json['materials'][0]['occlusionTexture'] = {'index': shade}
    file.json['materials'][0]['pbrMetallicRoughness'][
        'metallicRoughnessTexture'] = {'index': shade}
    model = load(file.binary())
    assert model.textures[shade] is None
    assert model.materials[0].textures == {'emissive': model.textures[glow]}
    fbo, scene = shown()
    scene.place(model)
    assert near(at(fbo, *pixel_of(-.6, 0.)), RED)
    assert near(at(fbo, *pixel_of(.6, 0.)), BLACK)


def test_a_file_s_normal_map() -> None:
    # A square that faces the camera, with a map that says it leans to the
    # right at 45 degrees, and to take half of that.
    leans = (218, 128, 218, 255)
    file = square(uv=True, material={})
    bumps = file.add('textures', {'source': file.image(
        png(2, 2, ((leans, leans), (leans, leans))))})
    file.json['materials'][0]['normalTexture'] = {
        'index': bumps, 'scale': .5}
    assert gltf.load(file.binary()).materials[0].normal_scale == .5
    model = load(file.binary())
    material = model.materials[0]
    assert material.textures == {'normal': model.textures[bumps]}
    assert material.input.bump == .5
    fbo, scene = shown()
    scene.ambient = 0.
    scene.place(model)
    middle = (SIZE // 2, SIZE // 2)
    # Lit from the right it is brighter than from the left: 26.6 degrees.
    scene.light_direction = (-1., 0., -1.)
    assert near(at(fbo, *middle), (242, 242, 242, 255), 6)
    scene.light_direction = (1., 0., -1.)
    assert near(at(fbo, *middle), (81, 81, 81, 255), 6)

    # A file that says nothing takes all of it; one without a map, none.
    del file.json['materials'][0]['normalTexture']['scale']
    model = load(file.binary())
    assert model.materials[0].input.bump == 1.
    assert gltf.load(square(material={}).binary()).materials[
        0].normal_scale == 1.

    # What is not lit has no bumps: its map is not even decoded.
    file.json['materials'][0]['extensions'] = {'KHR_materials_unlit': {}}
    file.json['extensionsUsed'] = ['KHR_materials_unlit']
    model = load(file.binary())
    assert model.textures[bumps] is None
    assert model.materials[0].textures == {}


def test_a_picture_with_holes() -> None:
    # The left half of the picture is half there, the right half all
    # there. With a cutoff above the half, the left is not painted.
    half = (255, 0, 0, 128)
    picture = png(2, 1, ((half, RED), ))
    model = load(square(uv=True, image=picture, material={
        'alphaMode': 'MASK', 'alphaCutoff': .75}).binary())
    fbo, scene = shown()
    scene.place(model)
    assert near(at(fbo, *pixel_of(-.6, 0.)), BLACK)
    assert near(at(fbo, *pixel_of(.6, 0.)), RED)
    # Not blended: what is cut out is not there at all, so that what is
    # put behind it afterwards shows through the hole and nowhere else.
    material = model.materials[0]
    assert material.blend is None and material.depth_write
    assert material.input.cutoff == pytest.approx(.75)
    scene.place(
        Geometry.plane(4., 4.), position=(0., 0., -1.),
        material=Material('unlit', color=(0., 0., 1., 1.)))
    assert near(at(fbo, *pixel_of(-.6, 0.)), BLUE)
    assert near(at(fbo, *pixel_of(.6, 0.)), RED)
    # Under the half: all of it is painted, and none of it half.
    model = load(square(uv=True, image=picture, material={
        'alphaMode': 'MASK', 'alphaCutoff': .25}).binary())
    fbo, scene = shown()
    scene.place(model)
    assert near(at(fbo, *pixel_of(-.6, 0.)), RED)
    assert near(at(fbo, *pixel_of(.6, 0.)), RED)


def test_a_picture_far_away_is_smooth() -> None:
    # A checker of single pixels, seen from so far that a pixel of the
    # screen covers several of its squares. Read through its mipmaps it is
    # an even grey. Read at its full size it is black here and white there,
    # and flickers when anything moves.
    checker = png(64, 64, tuple(
        tuple(WHITE if (x + y) % 2 else BLACK for x in range(64))
        for y in range(64)))

    def middle(sampler: dict) -> tuple[int, int]:
        model = load(square(
            uv=True, image=checker, material={}, sampler=sampler).binary())
        fbo, scene = shown(30.)
        scene.place(model)
        reds = [at(fbo, x, y)[0] for x in range(97, 103)
                for y in range(97, 103)]
        return min(reds), max(reds)

    # A file that says nothing of it gets mipmaps, as one that asks.
    for sampler in ({}, {'minFilter': 9987}, {'minFilter': 9984}):
        low, high = middle(sampler)
        assert 112 <= low and high <= 144, (sampler, low, high)
    # One that asks for the full size gets that.
    low, high = middle({'minFilter': 9728})
    assert low < 64 and high > 192


def test_a_picture_of_any_size() -> None:
    # Not a power of two wide and high: it has no mipmaps, and is there.
    picture = png(6, 6, ((RED, ) * 6, ) * 6)
    model = load(square(
        uv=True, image=picture, material={}, sampler={}).binary())
    fbo, scene = shown()
    scene.place(model)
    assert near(at(fbo, *pixel_of(0., 0.)), RED)
    assert near(at(fbo, *pixel_of(.6, -.6)), RED)


def test_a_file_with_its_picture_beside_it(tmp_path: Path) -> None:
    file = square(uv=True, material={})
    file.json['materials'][0]['pbrMetallicRoughness'] = {
        'baseColorTexture': {'index': file.add('textures', {
            'source': file.add('images', {'uri': 'skin.png'})})}}
    (tmp_path / 'skin.png').write_bytes(
        png(2, 2, ((BLUE, BLUE), (BLUE, BLUE))))
    model = load(file.write(tmp_path, 'thing'))
    assert model.name == 'thing'
    assert model.textures[0] is not None
    # No sampler in the file: a texture repeats.
    assert model.textures[0].wrap == 'repeat'
    fbo, scene = shown()
    scene.place(model)
    assert near(at(fbo, SIZE // 2, SIZE // 2), BLUE)

    # A picture that is not there is left out, and the model is drawn.
    (tmp_path / 'skin.png').unlink()
    model = load(tmp_path / 'thing.gltf')
    assert model.textures == (None, )
    fbo, scene = shown()
    scene.place(model)
    assert near(at(fbo, SIZE // 2, SIZE // 2), WHITE)


def test_what_cannot_be_loaded(tmp_path: Path) -> None:
    with pytest.raises(gltf.GltfError):
        load(tmp_path / 'nothing.glb')
    with pytest.raises(gltf.GltfError):
        load(b'no model')
    scene = Scene3D(rect=(0, 0, 10, 10))
    with pytest.raises(TypeError):
        scene.place('model.glb')
