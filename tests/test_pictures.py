# What already draws on a plane of Kivy's as the skin of an object: a
# picture skia-python drew, and one a PySpirv shader made.
#
# The canvases are the scene's pictures: added to it, drawn before it, and
# shown nowhere but on what a material puts them on. Each test is skipped
# where what draws its picture is not installed; the library needs neither.

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from kivy.clock import Clock
from kivy_vk.graphics.vk_instructions import VkCanvas
from kivy_vk_3d import Geometry, Material, Scene3D

from helpers import BLACK, BLUE, GREEN, RED, at, make_fbo, near

if TYPE_CHECKING:
    from kivy.core.window import WindowBase
    from kivy.graphics import Fbo

SIZE: int = 200

#: A picture that is no picture of anything: red on its left half and blue
#: on its right, by where the pixel is.
HALVES: str = '''
from pyspirv import *


def main(uv: float2) -> float4:
    if uv.x < 0.5:
        return float4(1.0, 0.0, 0.0, 1.0)
    return float4(0.0, 0.0, 1.0, 1.0)
'''

#: One that moves: the time is the host's.
PULSE: str = '''
from pyspirv import *


def main(uv: float2, time: float) -> float4:
    return float4(fract(time), 1.0, 0.0, 1.0)
'''


@pytest.fixture(autouse=True)
def window() -> WindowBase:
    from kivy.base import EventLoop
    EventLoop.ensure_window()
    return EventLoop.window


def shown() -> tuple[Fbo, Scene3D]:
    fbo = make_fbo(SIZE, SIZE)
    scene = Scene3D(rect=(0, 0, SIZE, SIZE))
    fbo.add(scene)
    scene.camera.position = (0., 0., 3.)
    return fbo, scene


def test_what_skia_draws_is_the_skin_of_a_plane() -> None:
    skia = pytest.importorskip('skia')
    from kivy_vk_skia import SkiaPyCanvas

    class Flag(SkiaPyCanvas):
        def on_first_draw(self) -> None:
            self.paint(skia.ColorRED)

        def paint(self, top: int) -> None:
            # Skia counts from the top: the upper half, then the lower.
            width, height = self.surface_size
            canvas = self.canvas
            canvas.clear(skia.ColorGREEN)
            canvas.drawRect(
                skia.Rect.MakeWH(width, height / 2), skia.Paint(Color=top))

    fbo, scene = shown()
    # Far from where anything is shown, and larger than all of it: where a
    # picture is does not matter, only how large it is.
    flag = Flag(rect=(5000, 5000, 512, 256))
    scene.add(flag)
    node = scene.place(Geometry.plane(2., 2.), material=Material(
        'unlit', textures={'albedo': flag}))
    high, low = SIZE * 65 // 100, SIZE * 35 // 100
    assert near(at(fbo, SIZE // 2, high), RED)
    assert near(at(fbo, SIZE // 2, low), GREEN)
    assert near(at(fbo, 5, 5), BLACK)
    assert flag.surface_size == (512, 256)
    assert node.material.textures == {'albedo': flag}

    # Drawn on again: the plane shows it, and nobody told the scene.
    frames = scene.frame_count
    flag.paint(skia.ColorBLUE)
    flag.ask_update()
    Clock.tick()
    assert near(at(fbo, SIZE // 2, high), BLUE)
    assert near(at(fbo, SIZE // 2, low), GREEN)
    assert scene.frame_count == frames + 1

    # The same picture on two objects, each with its own colour over it.
    other = scene.place(
        Geometry.plane(.5, .5), position=(-.7, -.7, .5),
        material=Material('unlit', textures={'albedo': flag},
                          color=(1., 0., 0., 1.)))
    spot = (SIZE * 26 // 100, SIZE * 30 // 100)
    # Blue seen through red is black.
    assert near(at(fbo, *spot), BLACK)
    other.material.color = (1., 1., 1., 1.)
    assert near(at(fbo, *spot), BLUE)


def test_what_a_shader_makes_is_the_skin_of_a_plane() -> None:
    pytest.importorskip('pyspirv_builder._compiler')
    pytest.importorskip('wasmtime')
    from kivy_vk_3d.compile import compile_picture
    compiled = compile_picture('halves.py', text=HALVES)

    fbo, scene = shown()
    picture = VkCanvas(rect=(0, 0, 64, 64))
    picture.add_post_shader(compiled)
    scene.add(picture)
    scene.place(Geometry.plane(2., 2.), material=Material(
        'unlit', textures={'albedo': picture}))
    assert near(at(fbo, SIZE * 35 // 100, SIZE // 2), RED)
    assert near(at(fbo, SIZE * 65 // 100, SIZE // 2), BLUE)
    assert near(at(fbo, 5, 5), BLACK)
    assert picture.image.size == (64, 64)


def test_a_picture_that_moves() -> None:
    pytest.importorskip('pyspirv_builder._compiler')
    pytest.importorskip('wasmtime')
    from kivy_vk_3d.compile import compile_picture
    compiled = compile_picture('pulse.py', text=PULSE)

    fbo, scene = shown()
    picture = VkCanvas(rect=(0, 0, 32, 32))
    shader = picture.add_post_shader(compiled, animated=True)
    scene.add(picture)
    scene.place(Geometry.plane(2., 2.), material=Material(
        'unlit', textures={'albedo': picture}))
    pixel = at(fbo, SIZE // 2, SIZE // 2)
    assert pixel[1] == 255 and pixel[2] == 0
    # The picture is made again in every frame of the Clock, and the scene
    # that shows it is drawn again with it.
    frames = scene.frame_count
    for _ in range(3):
        Clock.tick()
        fbo.draw()
    assert scene.frame_count == frames + 3
    # When it stands still, so does the scene.
    shader.animated = False
    fbo.draw()
    frames = scene.frame_count
    for _ in range(2):
        Clock.tick()
        fbo.draw()
    assert scene.frame_count == frames
