# The shaders: the library's vertex stage, the materials that come with it,
# and a material of one's own, written in PySpirv.
#
# What needs PySpirv's compiler or glslangValidator is skipped where they
# are not installed: the library itself needs neither.

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from kivy.clock import Clock
from kivy.graphics.texture import Texture
from kivy_vk_3d import SHIPPED_SHADERS, Geometry, Material, Scene3D
from kivy_vk_3d._spirv import interface, mismatch
from kivy_vk_3d.compile import (
    ShaderCompileError, compile_material, shader_modules)

from helpers import BLACK, BLUE, GREEN, RED, at, make_fbo, near

if TYPE_CHECKING:
    from kivy.core.window import WindowBase
    from kivy.graphics import Fbo

ROOT: Path = Path(__file__).resolve().parent.parent
SHADERS: Path = ROOT / 'src' / 'kivy_vk_3d' / 'shaders'
SIZE: int = 200

try:
    import pyspirv_builder  # noqa: F401
    import wasmtime  # noqa: F401
    HAS_PYSPIRV = True
except ImportError:
    HAS_PYSPIRV = False

needs_pyspirv = pytest.mark.skipif(
    not HAS_PYSPIRV, reason='PySpirv\'s compiler is not installed')

#: A material of one's own: stripes of two colours along the surface,
#: lit, with a picture laid over them.
STRIPES: str = '''
from pyspirv import *
from kivy_vk_3d_shaders import Surface, unplaced, lit


class Stripes:
    first: float4
    second: float4
    count: float


def vertex(vertex_index: int, instance_index: int) -> Surface:
    return unplaced()


def fragment(s: Surface, over: Texture, stripes: Stripes) -> float4:
    color = stripes.first
    if fract(s.uv.x * stripes.count) > 0.5:
        color = stripes.second
    return float4(color.rgb * over(s.uv).rgb * s.color.rgb * lit(s), 1.0)
'''

#: The same thing with a `vertex` that returns a class of its own: its
#: fields are at other places than the library writes.
ASKEW: str = '''
from pyspirv import *


class Mine:
    position: float4
    color: float4
    uv: float2


def vertex(vertex_index: int, instance_index: int) -> Mine:
    return Mine(float4(0.0, 0.0, 0.0, 1.0), color=float4(1.0), uv=float2(0.0))


def fragment(m: Mine) -> float4:
    return float4(m.color.rgb * m.uv.x, 1.0)
'''

#: One that moves: the time is the host's.
PULSE: str = '''
from pyspirv import *
from kivy_vk_3d_shaders import Surface, unplaced


def vertex(vertex_index: int, instance_index: int) -> Surface:
    return unplaced()


def fragment(s: Surface, time: float) -> float4:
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
    scene.ambient = 1.
    return fbo, scene


def test_what_comes_with_the_library_is_there() -> None:
    assert SHIPPED_SHADERS == ('textured', 'unlit')
    for name in ('mesh.vert', *SHIPPED_SHADERS):
        assert (SHADERS / (name + '.spv')).is_file()


def test_the_two_stages_agree() -> None:
    # The library's vertex stage writes what PySpirv's own vertex stage
    # would write for the class Surface: the same names at the same
    # places. Changing one without the other fails here.
    _, written = interface((SHADERS / 'mesh.vert.spv').read_bytes())
    assert written == {
        'v_uv': 0, 'v_normal': 1, 'v_world': 2, 'v_color': 3, 'v_light': 4,
        'v_eye': 5}
    for name in SHIPPED_SHADERS:
        data = (SHADERS / (name + '.spv')).read_bytes()
        assert interface(data, 'vertex_main')[1] == written
        read = interface(data, 'fragment_main')[0]
        assert mismatch(written, read) is None
        assert set(read.values()) <= set(written.values())

    # The vertex stage reads the standard vertex.
    vertex_inputs, _ = interface((SHADERS / 'mesh.vert.spv').read_bytes())
    assert vertex_inputs == {
        'position': 0, 'normal': 1, 'texcoord': 2, 'color': 3}


def test_what_a_material_s_shader_takes() -> None:
    material = Material('textured')
    resources = {
        resource['name'] or resource['type_name']: resource
        for resource in material.shader.resources}
    placement = resources['placement']
    assert placement['kind'] == 'uniform_block'
    assert (placement['set'], placement['binding']) == (0, 0)
    assert [(member['name'], member['offset'])
            for member in placement['members']] == [
        ('view_projection', 0), ('model', 64), ('normal_matrix', 128),
        ('color', 192), ('light', 208), ('eye', 224)]
    assert placement['size'] == 240
    assert resources['uTex_albedo']['kind'] == 'sampler'
    # The material's own input is the one block left for it.
    assert material.shader.input_block['name'] == 'uInput'
    assert material.input.packed_size() == 32


def test_mismatches_are_named() -> None:
    written = {'v_uv': 0, 'v_normal': 1}
    assert mismatch(written, {'f_uv': 0}) is None
    assert mismatch(written, {'f_normal': 1, 'f_uv': 0}) is None
    assert 'f_color at 1' in mismatch(written, {'f_color': 1})
    assert 'nothing is written' in mismatch(written, {'f_uv': 4})
    with pytest.raises(ValueError):
        interface(b'\0' * 24)
    with pytest.raises(ValueError):
        interface(struct.pack('<5I', 0x07230203, 0x10000, 0, 1, 0), 'main')


@pytest.mark.skipif(
    not HAS_PYSPIRV or shutil.which('glslangValidator') is None,
    reason='PySpirv\'s compiler and glslangValidator are needed')
def test_the_compiled_shaders_are_those_of_their_sources() -> None:
    done = subprocess.run(
        [sys.executable, str(ROOT / 'tools' / 'build_shaders.py'),
         '--check'], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


@needs_pyspirv
def test_the_library_s_modules_are_found() -> None:
    modules = shader_modules()
    assert 'kivy_vk_3d_shaders' in modules
    assert 'kivy_vk_3d_shaders.surface' in modules
    # Nothing of the library that is Python and not PySpirv.
    assert not any(name.startswith('kivy_vk_3d.') for name in modules)
    assert 'kivy_vk_3d' not in modules


@needs_pyspirv
def test_a_material_of_one_s_own(tmp_path: Path) -> None:
    source = tmp_path / 'stripes.py'
    source.write_text(STRIPES, encoding='utf-8')
    # Two stripes: red on the left half, blue on the right.
    material = Material(
        source, input=struct.pack(
            '<9f', 1., 0., 0., 1., 0., 0., 1., 1., 1.))
    fbo, scene = shown()
    scene.place(Geometry.plane(2., 2.), material=material)
    left, right = SIZE * 35 // 100, SIZE * 65 // 100
    assert near(at(fbo, left, SIZE // 2), RED)
    assert near(at(fbo, right, SIZE // 2), BLUE)

    # Its input is its own: four stripes.
    material.input = struct.pack('<9f', 1., 0., 0., 1., 0., 0., 1., 1., 2.)
    assert near(at(fbo, SIZE * 30 // 100, SIZE // 2), RED)
    assert near(at(fbo, SIZE * 42 // 100, SIZE // 2), BLUE)
    assert near(at(fbo, SIZE * 58 // 100, SIZE // 2), RED)
    assert near(at(fbo, SIZE * 70 // 100, SIZE // 2), BLUE)

    # Its texture, by the name of the parameter; and the colour of the
    # material, which the vertex stage hands it.
    texture = Texture.create(size=(1, 1), colorfmt='rgba')
    texture.blit_buffer(bytes(GREEN), colorfmt='rgba', bufferfmt='ubyte')
    material.input = struct.pack('<9f', 1., 1., 1., 1., 1., 1., 1., 1., 1.)
    material.set_texture('over', texture)
    assert near(at(fbo, left, SIZE // 2), GREEN)
    material.color = (0., 0., 0., 1.)
    assert near(at(fbo, left, SIZE // 2), BLACK)

    # The compiled shader is what an app ships: the same from its bytes
    # and from a file of them.
    compiled = compile_material(source)
    (tmp_path / 'stripes.spv').write_bytes(compiled)
    for given in (compiled, tmp_path / 'stripes.spv',
                  str(tmp_path / 'stripes.spv')):
        fbo, scene = shown()
        scene.place(Geometry.plane(2., 2.), material=Material(
            given, input=struct.pack(
                '<9f', 1., 0., 0., 1., 0., 0., 1., 1., 1.)))
        assert near(at(fbo, right, SIZE // 2), BLUE)


@needs_pyspirv
def test_a_material_that_does_not_fit_says_why(tmp_path: Path) -> None:
    source = tmp_path / 'askew.py'
    source.write_text(ASKEW, encoding='utf-8')
    with pytest.raises(ValueError, match='Surface'):
        Material(source)
    # A source that does not compile says where.
    source.write_text(STRIPES.replace('fract(', 'frac('), encoding='utf-8')
    with pytest.raises(ShaderCompileError, match='askew.py:18'):
        Material(source)
    with pytest.raises(ShaderCompileError):
        compile_material('nowhere.py', text='def main() -> float4:\n    x')


@needs_pyspirv
def test_a_material_that_moves(tmp_path: Path) -> None:
    source = tmp_path / 'pulse.py'
    source.write_text(PULSE, encoding='utf-8')
    fbo, scene = shown()
    node = scene.place(Geometry.plane(2., 2.), material=Material(
        source, animated=True))
    assert node.material.animated
    pixel = at(fbo, SIZE // 2, SIZE // 2)
    assert pixel[1] == 255 and pixel[2] == 0
    # Drawn again in every frame of the Clock, without being asked.
    frames = scene.frame_count
    for _ in range(3):
        Clock.tick()
        fbo.draw()
    assert scene.frame_count == frames + 3
    # And no longer when it is told to stand still.
    node.material.animated = False
    fbo.draw()
    frames = scene.frame_count
    Clock.tick()
    fbo.draw()
    Clock.tick()
    fbo.draw()
    assert scene.frame_count == frames
