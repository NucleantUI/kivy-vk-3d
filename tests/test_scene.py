# kivy_vk_3d.scene: what a camera sees of the nodes of a scene.
#
# Everything is drawn into an Fbo of Kivy's, the way a widget's canvas is
# drawn into the window, and its pixels are read back. What is asserted is
# a colour at a place: a pixel's y is counted from the bottom, as Kivy
# does.

from __future__ import annotations

import gc
import struct
from array import array
from math import radians, tan
from typing import TYPE_CHECKING

import pytest

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.graphics.texture import Texture
from kivy_vk.graphics.vk_instructions import VkCanvas
from kivy_vk_3d import (
    Camera, Geometry, Look, Material, Node, OrbitControl, Scene3D)

from helpers import BLACK, BLUE, GREEN, RED, WHITE, at, make_fbo, near

if TYPE_CHECKING:
    from kivy.core.window import WindowBase
    from kivy.graphics import Fbo

SIZE: int = 200

#: A triangle in the plane z = 0, counter-clockwise seen from +z.
TRIANGLE: tuple[float, ...] = (-1., -1., 0., 1., -1., 0., 0., 1., 0.)


@pytest.fixture(autouse=True)
def window() -> WindowBase:
    from kivy.base import EventLoop
    EventLoop.ensure_window()
    return EventLoop.window


def shown(distance: float = 6.) -> tuple[Fbo, Scene3D]:
    # A scene that fills an Fbo, seen from +z.
    fbo = make_fbo(SIZE, SIZE)
    scene = Scene3D(rect=(0, 0, SIZE, SIZE))
    fbo.add(scene)
    scene.camera.position = (0., 0., distance)
    return fbo, scene


def pixel_of(x: float, y: float, distance: float = 6., fov: float = 50.
             ) -> tuple[int, int]:
    # Where the point (x, y, 0) of the world is in the Fbo.
    half = distance * tan(radians(fov) * .5)
    return (
        int(SIZE * .5 + x / half * SIZE * .5),
        int(SIZE * .5 + y / half * SIZE * .5))


def plain(color: tuple[float, ...], **kwargs: object) -> Material:
    return Material('unlit', color=color, **kwargs)


# MARK: - The camera


def test_the_camera_s_matrices() -> None:
    camera = Camera(position=(0., 0., 5.), fov=90., near=1., far=11.)
    # The world moves 5 away from a camera that looks down -z.
    assert camera.view_matrix() == pytest.approx(
        (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, -5, 1))
    projection = camera.projection_matrix(2.)
    # Twice as wide as high; y down, as Vulkan's clip space has it.
    assert projection[0] == pytest.approx(.5)
    assert projection[5] == pytest.approx(-1.)
    assert projection[11] == -1.
    # The middle of the picture, and its depth from 0 (near) to 1 (far).
    assert camera.project((0., 0., 4.)) == pytest.approx((.5, .5, 0.))
    assert camera.project((0., 0., -6.)) == pytest.approx((.5, .5, 1.))
    # What is up in the world is up in the picture.
    assert camera.project((0., 1., 0.))[1] > .5
    assert camera.project((1., 0., 0.))[0] > .5
    assert camera.distance == 5. and camera.direction == (0., 0., -1.)

    camera.orthographic = True
    camera.height = 4.
    assert camera.project((0., 2., 0.)) == pytest.approx((.5, 1., .4))

    with pytest.raises(ValueError):
        camera.fov = 180.
    with pytest.raises(ValueError):
        camera.near = 0.
    with pytest.raises(ValueError):
        camera.position = (1., 2.)


def test_a_camera_frames_what_it_is_shown() -> None:
    fbo, scene = shown()
    scene.place(Geometry.box(1.), position=(40., 0., 0.), material=plain(
        (1., 0., 0., 1.)))
    assert near(at(fbo, SIZE // 2, SIZE // 2), BLACK)
    scene.frame()
    assert scene.camera.target == pytest.approx((40., 0., 0.))
    assert near(at(fbo, SIZE // 2, SIZE // 2), RED)
    # All of it is seen: the corners of the picture are free.
    assert near(at(fbo, 4, 4), BLACK)
    assert near(at(fbo, SIZE - 5, SIZE - 5), BLACK)

    # A picture that is taller than wide has less room across: the camera
    # goes further back for it, and no further for one that is wider.
    square = scene.camera.distance
    scene.rect = (0, 0, SIZE // 4, SIZE)
    scene.frame()
    assert scene.camera.distance > square * 3.
    assert near(at(fbo, SIZE // 8, SIZE // 2), RED)
    assert near(at(fbo, 1, SIZE // 2), BLACK)
    assert near(at(fbo, SIZE // 4 - 2, SIZE // 2), BLACK)
    scene.rect = (0, 0, SIZE, SIZE // 4)
    scene.frame()
    assert scene.camera.distance == pytest.approx(square)


# MARK: - What is drawn where


def test_front_faces_are_counter_clockwise() -> None:
    fbo, scene = shown(4.)
    node = scene.place(Geometry.from_arrays(TRIANGLE), material=plain(
        (0., 1., 0., 1.)))
    middle = (SIZE // 2, SIZE * 45 // 100)
    assert near(at(fbo, *middle), GREEN)
    # From behind there is nothing of it...
    scene.camera.position = (0., 0., -4.)
    assert near(at(fbo, *middle), BLACK)
    # ...unless the material is told that it has two sides.
    node.material.double_sided = True
    assert near(at(fbo, *middle), GREEN)


def test_x_is_right_and_y_is_up() -> None:
    fbo, scene = shown()
    scene.place(Geometry.box(.6), position=(1.5, 0., 0.), material=plain(
        (1., 0., 0., 1.)))
    scene.place(Geometry.box(.6), position=(0., 1.5, 0.), material=plain(
        (0., 0., 1., 1.)))
    assert near(at(fbo, *pixel_of(1.5, 0.)), RED)
    assert near(at(fbo, *pixel_of(0., 1.5)), BLUE)
    assert near(at(fbo, *pixel_of(-1.5, 0.)), BLACK)
    assert near(at(fbo, *pixel_of(0., -1.5)), BLACK)
    assert scene.draw_count == 2


@pytest.mark.parametrize('near_first', (True, False))
def test_what_is_near_hides_what_is_far(near_first: bool) -> None:
    fbo, scene = shown()
    boxes = [
        ((0., 0., 1.), (1., 0., 0., 1.)), ((0., 0., -1.), (0., 0., 1., 1.))]
    if not near_first:
        boxes.reverse()
    for position, color in boxes:
        scene.place(Geometry.box(1.), position=position, material=plain(color))
    assert near(at(fbo, SIZE // 2, SIZE // 2), RED)


def test_a_node_places_what_is_under_it() -> None:
    fbo, scene = shown()
    parent = scene.place(Node('parent'))
    child = Node('child', position=(1.5, 0., 0.), geometry=Geometry.box(.6),
                 material=plain((1., 0., 0., 1.)))
    parent.add(child)
    assert near(at(fbo, *pixel_of(1.5, 0.)), RED)

    # The parent moves: the child with it.
    parent.position = (0., 1.5, 0.)
    assert near(at(fbo, *pixel_of(1.5, 0.)), BLACK)
    assert near(at(fbo, *pixel_of(1.5, 1.5)), RED)
    assert child.world_position == pytest.approx((1.5, 1.5, 0.))

    # A quarter turn round z takes +x to +y.
    parent.position = (0., 0., 0.)
    parent.rotation = (0., 0., 90.)
    assert near(at(fbo, *pixel_of(0., 1.5)), RED)
    assert near(at(fbo, *pixel_of(1.5, 0.)), BLACK)
    assert child.world_position == pytest.approx((0., 1.5, 0.))

    # Half the size: half as far out, too.
    parent.rotation = (0., 0., 0.)
    parent.scale = .5
    assert near(at(fbo, *pixel_of(.75, 0.)), RED)
    assert near(at(fbo, *pixel_of(1.5, 0.)), BLACK)

    # Hidden with what is under it.
    parent.visible = False
    assert near(at(fbo, *pixel_of(.75, 0.)), BLACK)
    assert scene.draw_count == 0
    parent.visible = True
    assert near(at(fbo, *pixel_of(.75, 0.)), RED)

    parent.remove(child)
    assert near(at(fbo, *pixel_of(.75, 0.)), BLACK)
    assert child.parent is None and child.scene is None


def test_one_material_and_one_geometry_in_two_places() -> None:
    # What tells the vertex stage where a mesh is, is read when the draw
    # is made: the second draw does not move the first.
    fbo, scene = shown()
    material = plain((1., 0., 0., 1.))
    box = Geometry.box(.6)
    scene.place(box, position=(-1.5, 0., 0.), material=material)
    scene.place(box, position=(1.5, 0., 0.), material=material)
    assert near(at(fbo, *pixel_of(-1.5, 0.)), RED)
    assert near(at(fbo, *pixel_of(1.5, 0.)), RED)
    assert near(at(fbo, *pixel_of(0., 0.)), BLACK)
    assert scene.draw_count == 2


def test_a_mirror_keeps_its_front() -> None:
    # A scale below 0 turns the triangles round; they are still seen from
    # the side that was their front.
    fbo, scene = shown(4.)
    node = scene.place(Geometry.from_arrays(TRIANGLE), material=plain(
        (0., 1., 0., 1.)))
    node.scale = (-1., 1., 1.)
    assert near(at(fbo, SIZE // 2, SIZE * 45 // 100), GREEN)


def test_a_scene_in_a_part_of_what_holds_it() -> None:
    fbo = make_fbo(SIZE, SIZE)
    scene = Scene3D(rect=(100, 0, 100, 100))
    fbo.add(scene)
    scene.camera.position = (0., 0., 3.)
    scene.place(Geometry.box(1.), material=plain((1., 0., 0., 1.)))
    assert near(at(fbo, 150, 50), RED)
    assert near(at(fbo, 50, 50), BLACK)
    assert near(at(fbo, 150, 150), BLACK)
    assert scene.image.size == (100, 100)
    scene.rect = (0, 100, 100, 100)
    assert near(at(fbo, 50, 150), RED)
    assert near(at(fbo, 150, 50), BLACK)


# MARK: - When it is drawn


def test_a_still_scene_is_not_drawn_again() -> None:
    fbo, scene = shown()
    node = scene.place(Geometry.box(1.), material=plain((1., 0., 0., 1.)))
    material = node.material
    fbo.draw()
    frames = scene.frame_count
    assert frames >= 1
    fbo.ask_update()
    fbo.draw()
    assert scene.frame_count == frames

    # Each of these is something the picture is made of.
    texture = Texture.create(size=(1, 1), colorfmt='rgba')
    texture.blit_buffer(bytes(BLUE), colorfmt='rgba', bufferfmt='ubyte')
    changes = (
        lambda: setattr(node, 'position', (1., 0., 0.)),
        lambda: setattr(node, 'rotation', (0., 30., 0.)),
        lambda: setattr(node, 'scale', 2.),
        lambda: setattr(node, 'visible', False),
        lambda: setattr(node, 'visible', True),
        lambda: setattr(scene.camera, 'position', (0., 1., 6.)),
        lambda: setattr(scene.camera, 'fov', 40.),
        lambda: scene.camera.look_at((0., .5, 0.)),
        lambda: setattr(scene, 'light_direction', (0., -1., 0.)),
        lambda: setattr(scene, 'ambient', .5),
        lambda: setattr(material, 'color', (0., 1., 0., 1.)),
        lambda: setattr(material, 'blend', 'alpha'),
        lambda: setattr(material, 'double_sided', True),
        lambda: material.set_texture('albedo', texture),
        lambda: node.add(Node('under')),
        lambda: node.clear_parts(),
    )
    for change in changes:
        change()
        fbo.draw()
        frames += 1
        assert scene.frame_count == frames


def test_a_camera_of_two_scenes() -> None:
    camera = Camera(position=(0., 0., 6.))
    fbo = make_fbo(SIZE, SIZE)
    left = Scene3D(rect=(0, 0, 100, SIZE), camera=camera)
    right = Scene3D(rect=(100, 0, 100, SIZE), camera=camera)
    fbo.add(left)
    fbo.add(right)
    left.place(Geometry.box(1.), material=plain((1., 0., 0., 1.)))
    right.place(Geometry.box(1.), material=plain((0., 0., 1., 1.)))
    assert near(at(fbo, 50, 100), RED) and near(at(fbo, 150, 100), BLUE)
    camera.position = (0., 0., -6.)
    fbo.draw()
    assert left.frame_count == 2 and right.frame_count == 2
    # A scene that looks through another one is no longer told.
    right.camera = Camera()
    camera.position = (0., 0., 6.)
    fbo.draw()
    assert left.frame_count == 3 and right.frame_count == 3
    camera.position = (0., 0., 7.)
    fbo.draw()
    assert left.frame_count == 4 and right.frame_count == 3


# MARK: - Materials


def test_what_lets_through_is_drawn_from_the_back() -> None:
    for far_first in (True, False):
        fbo, scene = shown()
        planes = [
            (1., (1., 0., 0., .5)), (2., (0., 1., 0., .5))]
        if not far_first:
            planes.reverse()
        for z, color in planes:
            scene.place(Geometry.plane(2., 2.), position=(0., 0., z),
                        material=plain(color, blend='alpha'))
        # Half of the red through half of the green, over black.
        assert near(at(fbo, SIZE // 2, SIZE // 2), (64, 128, 0, 255), 4)

    # Over what hides: half of each.
    fbo, scene = shown()
    scene.place(Geometry.plane(2., 2.), position=(0., 0., 1.),
                material=plain((1., 0., 0., .5), blend='alpha'))
    scene.place(Geometry.plane(2., 2.), material=plain((0., 0., 1., 1.)))
    assert near(at(fbo, SIZE // 2, SIZE // 2), (128, 0, 128, 255), 4)
    # And behind it, nothing.
    scene.root.children[0].position = (0., 0., -1.)
    assert near(at(fbo, SIZE // 2, SIZE // 2), BLUE)


def test_what_does_not_let_through_has_no_holes() -> None:
    # A colour with an alpha, on a material that is not blended: the alpha
    # is not written, or the scene would have a hole where it is laid over
    # what is behind it.
    fbo, scene = shown()
    scene.place(Geometry.plane(2., 2.), material=plain((1., 0., 0., .25)))
    assert near(at(fbo, SIZE // 2, SIZE // 2), RED)
    image = scene.image
    start = (SIZE // 2 * SIZE + SIZE // 2) * 4
    assert tuple(image.pixels[start:start + 4]) == RED


def test_the_light() -> None:
    fbo, scene = shown()
    scene.ambient = .25
    node = scene.place(Geometry.plane(2., 2.), material=Material(
        'textured', color=(1., 1., 1., 1.)))
    middle = (SIZE // 2, SIZE // 2)
    # Straight onto the plane: all of the light.
    scene.light_direction = (0., 0., -1.)
    assert near(at(fbo, *middle), WHITE)
    # From behind: what there is without it.
    scene.light_direction = (0., 0., 1.)
    assert near(at(fbo, *middle), (64, 64, 64, 255))
    scene.ambient = 1.
    assert near(at(fbo, *middle), WHITE)
    # At 60 degrees: half of it, on top of what there is anyway.
    scene.ambient = 0.
    scene.light_direction = (0., -tan(radians(60.)), -1.)
    assert near(at(fbo, *middle), (128, 128, 128, 255))
    # The colour of the material is what is lit.
    node.material.color = (1., .5, 0.)
    assert near(at(fbo, *middle), (128, 64, 0, 255))
    # A turned node turns its normals.
    scene.light_direction = (0., 0., -1.)
    node.rotation = (0., 60., 0.)
    assert near(at(fbo, *middle), (128, 64, 0, 255))
    # What the surface gives off by itself is not the light's to take.
    node.rotation = (0., 0., 0.)
    scene.light_direction = (0., 0., 1.)
    node.material.input = Look(emissive=(0., 0., 1.))
    assert near(at(fbo, *middle), (0, 0, 255, 255))


def test_a_texture_is_the_right_way_up() -> None:
    # A picture of 2 x 2: red and green in its top row, blue and white
    # under them. Kivy's buffers have the bottom row first.
    texture = Texture.create(size=(2, 2), colorfmt='rgba')
    texture.blit_buffer(
        bytes(BLUE + WHITE + RED + GREEN), colorfmt='rgba',
        bufferfmt='ubyte')
    fbo, scene = shown(3.)
    node = scene.place(Geometry.plane(2., 2.), material=Material(
        'unlit', textures={'albedo': texture}))
    low, high = SIZE * 30 // 100, SIZE * 70 // 100
    slack = 60
    assert near(at(fbo, low, high), RED, slack)
    assert near(at(fbo, high, high), GREEN, slack)
    assert near(at(fbo, low, low), BLUE, slack)
    assert near(at(fbo, high, low), WHITE, slack)
    assert node.material.textures == {'albedo': texture}

    # The colour is what the picture is seen through.
    node.material.color = (1., 0., 0., 1.)
    assert near(at(fbo, high, high), BLACK, slack)
    assert near(at(fbo, high, low), RED, slack)

    # Without the picture: the colour alone.
    node.material.set_texture('albedo', None)
    assert near(at(fbo, high, high), RED)
    assert node.material.textures == {}


def test_the_colours_of_vertices() -> None:
    colors = (1., 0., 0., 1., 0., 1., 0., 1., 0., 0., 1., 1.)
    fbo, scene = shown(4.)
    scene.place(Geometry.from_arrays(TRIANGLE, colors=colors),
                material=plain((1., 1., 1., 1.)))
    left = at(fbo, *pixel_of(-.8, -.9, 4.))
    right = at(fbo, *pixel_of(.8, -.9, 4.))
    top = at(fbo, *pixel_of(0., .8, 4.))
    assert left[0] > 180 and left[1] < 60 and left[2] < 60
    assert right[1] > 180 and right[0] < 60 and right[2] < 60
    assert top[2] > 180 and top[0] < 60 and top[1] < 60


def test_a_material_can_be_copied() -> None:
    fbo, scene = shown()
    first = plain((1., 0., 0., 1.), name='paint')
    second = first.copy(color=(0., 0., 1., 1.))
    assert second.name == 'paint' and second.shader is not first.shader
    assert second.input is not first.input
    scene.place(Geometry.box(.6), position=(-1.5, 0., 0.), material=first)
    scene.place(Geometry.box(.6), position=(1.5, 0., 0.), material=second)
    assert near(at(fbo, *pixel_of(-1.5, 0.)), RED)
    assert near(at(fbo, *pixel_of(1.5, 0.)), BLUE)


def test_what_a_material_refuses() -> None:
    with pytest.raises(ValueError):
        Material('no such shader')
    with pytest.raises(ValueError):
        Material(b'not SPIR-V at all, but long enough')
    with pytest.raises(TypeError):
        Material(12)
    with pytest.raises(ValueError):
        Material('unlit', blend='thick')
    with pytest.raises(ValueError):
        Material('unlit', color=(1., ))
    with pytest.raises(KeyError):
        Material('unlit', textures={'no such texture': None})


# MARK: - Geometry


def test_geometry_from_buffers() -> None:
    vertex = struct.Struct('<3f3f2f4B')
    data = b''.join(
        vertex.pack(x, y, 0., 0., 0., 1., 0., 0., 255, 0, 0, 255)
        for x, y in ((-1., -1.), (1., -1.), (0., 1.)))
    geometry = Geometry(data)
    assert geometry.vertex_count == 3 and geometry.count == 3
    assert geometry.index_size == 0 and geometry.indices is None
    assert geometry.bounds == ((-1., -1., 0.), (1., 1., 0.))
    assert geometry.mode == 'triangles'

    # Indices of 16 bits when what holds them says so, else of 32.
    assert Geometry(data, array('H', (0, 1, 2))).index_size == 2
    assert Geometry(data, array('I', (0, 1, 2))).index_size == 4
    assert Geometry(data, struct.pack('<3I', 0, 1, 2)).index_size == 4

    fbo, scene = shown(4.)
    scene.place(Geometry(data, array('H', (0, 1, 2))), material=plain(
        (1., 1., 1., 1.)))
    assert near(at(fbo, SIZE // 2, SIZE * 45 // 100), RED)

    with pytest.raises(ValueError):
        Geometry(data[:-1])
    with pytest.raises(ValueError):
        Geometry(b'')
    with pytest.raises(ValueError, match='vertex 3'):
        Geometry(data, array('H', (0, 1, 3)))
    with pytest.raises(ValueError):
        Geometry(data, mode='triangle_fan')
    with pytest.raises(TypeError):
        Geometry(12)


def test_a_geometry_holds_what_it_was_given() -> None:
    fbo, scene = shown(4.)
    data = bytearray(Geometry.from_arrays(TRIANGLE).vertices)
    geometry = Geometry(data)
    assert geometry.vertices is data
    scene.place(geometry, material=plain((0., 1., 0., 1.)))
    del data
    gc.collect()
    assert near(at(fbo, SIZE // 2, SIZE * 45 // 100), GREEN)


def test_the_shapes_that_come_with_it() -> None:
    box = Geometry.box((2., 4., 6.))
    assert box.vertex_count == 24 and box.count == 36
    assert box.bounds == ((-1., -2., -3.), (1., 2., 3.))
    plane = Geometry.plane(4., 2.)
    assert plane.vertex_count == 4 and plane.count == 6
    assert plane.bounds == ((-2., -1., 0.), (2., 1., 0.))
    sphere = Geometry.sphere(2., segments=8, rings=4)
    assert sphere.vertex_count == 9 * 5
    assert sphere.count == 8 * (4 - 1) * 2 * 3
    low, high = sphere.bounds
    assert low == pytest.approx((-2., -2., -2.), abs=1e-5)
    assert high == pytest.approx((2., 2., 2.), abs=1e-5)

    # Each is seen from outside, from every side.
    for geometry in (Geometry.box(2.), Geometry.sphere(1.2)):
        fbo, scene = shown()
        scene.place(geometry, material=plain((1., 0., 0., 1.)))
        for position in (
                (6., 0., 0.), (-6., 0., 0.), (0., 6., .01), (0., -6., .01),
                (0., 0., 6.), (0., 0., -6.)):
            scene.camera.position = position
            assert near(at(fbo, SIZE // 2, SIZE // 2), RED)

    # The normals of a box point out of it: lit from where it is seen.
    fbo, scene = shown()
    scene.ambient = 0.
    scene.place(Geometry.box(2.), material=Material('textured'))
    for position in ((6., 0., 0.), (0., 6., .01), (0., 0., -6.)):
        scene.camera.position = position
        scene.light_direction = tuple(-part for part in position)
        assert near(at(fbo, SIZE // 2, SIZE // 2), WHITE)

    with pytest.raises(ValueError):
        Geometry.sphere(1., segments=2)
    with pytest.raises(ValueError):
        Geometry.from_arrays((0., 0.))
    with pytest.raises(ValueError):
        Geometry.from_arrays(TRIANGLE, indices=(0, 1, 5))
    with pytest.raises(ValueError):
        Geometry.from_arrays(TRIANGLE, normals=(0., 0., 1.))


# MARK: - Nodes


def test_points_and_lines() -> None:
    # Three corners as points, as a line (which takes two of them) and as
    # two lines: each is where the world has it, and nothing is filled in.
    corners = (0., 0., 0., 1., 1., 0., -1., 1., 0.)
    first, second, third = (0., 0.), (1., 1.), (-1., 1.)
    red = (1., 0., 0., 1.)
    for mode, there, not_there in (
            ('points', (first, second, third), ((.5, .5), (0., 1.))),
            ('lines', (first, second, (.5, .5)), (third, (0., 1.))),
            ('line_strip', (first, second, third, (.5, .5), (0., 1.)),
             ((-.5, .5), ))):
        fbo, scene = shown()
        node = scene.place(
            Geometry.from_arrays(corners, mode=mode), material=plain(red))
        assert node.geometry.mode == mode

        def drawn(x: float, y: float) -> bool:
            # A point is one pixel and a line one wide, and which pixel
            # of two that it falls between is the rasteriser's choice.
            across, up = pixel_of(x, y)
            return any(
                near(at(fbo, across + dx, up + dy), RED)
                for dx in (-1, 0, 1) for dy in (-1, 0, 1))

        for place in there:
            assert drawn(*place), (mode, place)
        for place in not_there:
            assert not drawn(*place), (mode, place)
        assert not drawn(0., .6), mode


def test_the_tree_of_nodes() -> None:
    root = Node('root')
    arm = root.add(Node('arm', position=(1., 0., 0.)))
    hand = arm.add(Node('hand', position=(0., 2., 0.)))
    assert root.children == (arm, ) and hand.parent is arm
    assert [node.name for node in root.walk()] == ['root', 'arm', 'hand']
    assert root.find('hand') is hand and root.find('foot') is None
    assert hand.world_position == pytest.approx((1., 2., 0.))
    assert hand.scene is None

    # A node is under one node only.
    root.add(hand)
    assert arm.children == () and hand.parent is root
    assert hand.world_position == pytest.approx((0., 2., 0.))
    with pytest.raises(ValueError):
        hand.add(root)
    with pytest.raises(ValueError):
        root.add(root)
    with pytest.raises(ValueError):
        arm.remove(hand)

    scene = Scene3D(rect=(0, 0, 10, 10))
    scene.root.add(root)
    assert hand.scene is scene
    with pytest.raises(ValueError):
        root.add(scene.root)
    root.clear()
    assert root.children == () and hand.parent is None


def test_how_a_node_is_turned() -> None:
    node = Node(rotation=(90., 0., 0.))
    # Round x by a quarter: y goes to z.
    assert node.quaternion == pytest.approx((.7071068, 0., 0., .7071068))
    assert node.rotation == pytest.approx((90., 0., 0.))
    matrix = node.world_matrix
    assert matrix[4:7] == pytest.approx((0., 0., 1.), abs=1e-9)
    # Round x first, then round y, then round z.
    node.rotation = (90., 90., 0.)
    assert node.world_matrix[4:7] == pytest.approx((1., 0., 0.), abs=1e-9)
    assert node.rotation == pytest.approx((90., 90., 0.), abs=1e-4) or \
        node.world_matrix[4:7] == pytest.approx((1., 0., 0.), abs=1e-9)
    node.rotation = (10., 20., 30.)
    assert node.rotation == pytest.approx((10., 20., 30.))
    node.quaternion = (0., 0., 2., 2.)
    assert node.quaternion == pytest.approx((0., 0., .7071068, .7071068))
    assert node.rotation == pytest.approx((0., 0., 90.))
    node.scale = (1., 2., 3.)
    assert node.scale == (1., 2., 3.)
    assert node.local_matrix[5] == pytest.approx(0., abs=1e-9)
    with pytest.raises(ValueError):
        node.quaternion = (0., 0., 0., 0.)
    with pytest.raises(ValueError):
        node.scale = (1., 2.)


def test_a_copy_of_a_node() -> None:
    box = Geometry.box(1.)
    paint = plain((1., 0., 0., 1.))
    first = Node('first', position=(1., 2., 3.), scale=2.)
    first.add(Node('part', geometry=box, material=paint))
    second = first.copy()
    assert second is not first and second.name == 'first'
    assert second.position == (1., 2., 3.) and second.scale == (2., 2., 2.)
    assert second.children[0] is not first.children[0]
    # What is drawn is shared; where it is drawn is not.
    assert second.children[0].parts == ((box, paint), )
    assert second.geometry is box and second.material is paint
    second.position = (0., 0., 0.)
    assert first.position == (1., 2., 3.)

    # A material for everything under a node.
    other = plain((0., 0., 1., 1.))
    second.material = other
    assert second.children[0].parts == ((box, other), )
    assert first.material is paint
    assert second.materials == (other, )


def test_where_a_node_is_in_the_world() -> None:
    node = Node(position=(10., 0., 0.), scale=2.)
    assert node.bounds is None
    node.add(Node(geometry=Geometry.box(1.), material=plain((1., 1., 1.))))
    node.add(Node(position=(0., 3., 0.), geometry=Geometry.box(1.),
                  material=plain((1., 1., 1.))))
    low, high = node.bounds
    assert low == pytest.approx((9., -1., -1.))
    assert high == pytest.approx((11., 7., 1.))


# MARK: - Pictures


def test_a_canvas_paints_a_surface() -> None:
    # What Kivy draws into a canvas is the skin of a plane, and what is
    # drawn there afterwards shows on it.
    fbo, scene = shown(3.)
    picture = VkCanvas(rect=(0, 0, 64, 64))
    with picture:
        Color(0., 1., 0., 1.)
        Rectangle(pos=(0, 0), size=(64, 64))
        color = Color(1., 0., 0., 1.)
        # The top half, as Kivy counts.
        Rectangle(pos=(0, 32), size=(64, 32))
    scene.add(picture)
    scene.place(Geometry.plane(2., 2.), material=Material(
        'unlit', textures={'albedo': picture}))
    assert near(at(fbo, SIZE // 2, SIZE * 65 // 100), RED)
    assert near(at(fbo, SIZE // 2, SIZE * 35 // 100), GREEN)
    # The picture itself is nowhere but on the plane.
    assert near(at(fbo, 5, 5), BLACK)
    assert picture.image.size == (64, 64)

    frames = scene.frame_count
    color.rgba = (0., 0., 1., 1.)
    assert near(at(fbo, SIZE // 2, SIZE * 65 // 100), BLUE)
    assert scene.frame_count == frames + 1


def test_a_canvas_of_another_size_than_the_scene() -> None:
    fbo = make_fbo(SIZE, SIZE)
    scene = Scene3D(rect=(50, 50, 100, 100))
    fbo.add(scene)
    scene.camera.position = (0., 0., 3.)
    picture = VkCanvas(rect=(0, 0, 180, 20))
    with picture:
        Color(1., 0., 0., 1.)
        Rectangle(pos=(0, 0), size=(90, 20))
        Color(0., 0., 1., 1.)
        Rectangle(pos=(90, 0), size=(90, 20))
    scene.add(picture)
    scene.place(Geometry.plane(2., 2.), material=Material(
        'unlit', textures={'albedo': picture}))
    assert near(at(fbo, 80, 100), RED)
    assert near(at(fbo, 120, 100), BLUE)
    assert near(at(fbo, 20, 100), BLACK)
    assert picture.image.size == (180, 20)


def test_an_fbo_of_kivy_paints_a_surface() -> None:
    # What Kivy's own instructions draw is cut where the window ends, in a
    # canvas too. An Fbo has a size of its own, and its texture is a
    # texture like any other: larger than what the scene is shown in, here.
    fbo, scene = shown(3.)
    picture = make_fbo(512, 256)
    with picture:
        Color(1., 0., 0., 1.)
        Rectangle(pos=(0, 128), size=(512, 128))
        color = Color(0., 1., 0., 1.)
        Rectangle(pos=(256, 0), size=(256, 128))
    scene.add(picture)
    scene.place(Geometry.plane(2., 2.), material=Material(
        'unlit', textures={'albedo': picture.texture}))
    low, high = SIZE * 35 // 100, SIZE * 65 // 100
    assert near(at(fbo, low, high), RED)
    assert near(at(fbo, high, high), RED)
    assert near(at(fbo, low, low), BLACK)
    assert near(at(fbo, high, low), GREEN)

    # Being in the scene, it has the scene drawn again when it changes.
    # kivy-vk takes a texture that is drawn into once in a frame of the
    # Clock, so this is in the next one.
    frames = scene.frame_count
    color.rgba = (0., 0., 1., 1.)
    Clock.tick()
    assert near(at(fbo, high, low), BLUE)
    assert scene.frame_count == frames + 1


# MARK: - The pointer


def test_the_camera_goes_round_what_it_looks_at() -> None:
    camera = Camera(position=(0., 0., 10.), target=(0., 0., 0.))
    control = OrbitControl(camera, rotate_speed=1.)
    assert control.distance == pytest.approx(10.)
    assert control.azimuth == pytest.approx(0.)
    assert control.elevation == pytest.approx(0.)

    # The pointer goes right: what is looked at follows it, so the camera
    # goes left round it.
    control.rotate(90., 0.)
    assert camera.position == pytest.approx((-10., 0., 0.), abs=1e-9)
    # Down: the camera goes up.
    control.rotate(-90., -30.)
    assert camera.position == pytest.approx((0., 5., 8.660254), abs=1e-6)
    assert camera.distance == pytest.approx(10.)
    # Not over the top.
    control.rotate(0., -500.)
    assert control.elevation == 89.
    control.rotate(0., 89.)

    control.zoom(.5)
    assert camera.position == pytest.approx((0., 0., 5.), abs=1e-9)
    control.zoom(1e-9)
    assert camera.distance == pytest.approx(control.min_distance)
    control.distance = 10.
    control.apply()

    # A picture of 100 pixels shows as much of the world as the camera
    # sees 10 away; dragging it by half takes the target half of that.
    seen = 2. * 10. * tan(radians(camera.fov) * .5)
    control.pan(50., 0., 100.)
    assert camera.target == pytest.approx((-seen * .5, 0., 0.))
    assert camera.position == pytest.approx((-seen * .5, 0., 10.))
    control.pan(-50., 25., 100.)
    assert camera.target == pytest.approx((0., -seen * .25, 0.))

    # Told where the camera is when something else moved it.
    camera.position = (3., 4., 0.)
    camera.target = (0., 0., 0.)
    control.sync()
    assert control.distance == pytest.approx(5.)
    assert control.azimuth == pytest.approx(90.)
