# The shaders: the materials that come with the library, and a material of
# one's own, written in PySpirv, both of its stages.
#
# What needs PySpirv's compiler is skipped where it is not installed: the
# library itself does not need it.

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from kivy.clock import Clock
from kivy.graphics.texture import Texture
from kivy_vk_3d import SHIPPED_SHADERS, Geometry, Material, Scene3D
from kivy_vk_3d._spirv import class_inputs, interface
from kivy_vk_3d.compile import (
    ShaderCompileError, compile_material, compile_picture, shader_modules)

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
#: lit, with a picture laid over them. Its vertex stage is the library's.
STRIPES: str = '''
from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex, lit


class Stripes:
    first: float4
    second: float4
    count: float


def fragment(s: Surface, over: Texture, stripes: Stripes) -> float4:
    color = stripes.first
    if fract(s.uv.x * stripes.count) > 0.5:
        color = stripes.second
    return float4(color.rgb * over(s.uv).rgb * s.color.rgb * lit(s), 1.0)
'''

#: A material that places its vertices itself: it takes of a vertex only
#: what it needs, hands its fragment stage a class of its own, and puts
#: everything `shift` further along x. No class of its own for an input.
SHIFTED: str = '''
from pyspirv import *
from kivy_vk_3d.shaders import Placement


class Mine:
    position: float4
    tint: float4


def vertex(position: float3, placement: Placement) -> Mine:
    world = placement.model * float4(position, 1.0)
    world.x += 1.0
    return Mine(placement.view_projection * world, tint=placement.color)


def fragment(m: Mine) -> float4:
    return float4(m.tint.rgb, 1.0)
'''

#: What does not fit, each with what is wrong with it: a `vertex` that
#: reads nothing of a vertex, one that asks for what a vertex here does not
#: have, and one that does not take the scene's placement.
NOWHERE: str = '''
from pyspirv import *


class Mine:
    position: float4
    uv: float2


def vertex(vertex_index: int, instance_index: int) -> Mine:
    return Mine(float4(0.0, 0.0, 0.0, 1.0), uv=float2(0.0))


def fragment(m: Mine) -> float4:
    return float4(m.uv.x, 0.0, 0.0, 1.0)
'''
TANGENT: str = SHIFTED.replace(
    'def vertex(position: float3, placement',
    'def vertex(position: float3, tangent: float4, placement').replace(
    'world.x += 1.0', 'world.x += tangent.x')
UNPLACED: str = '''
from pyspirv import *


class Mine:
    position: float4
    uv: float2


def vertex(position: float3, texcoord: float2) -> Mine:
    return Mine(float4(position, 1.0), uv=texcoord)


def fragment(m: Mine) -> float4:
    return float4(m.uv.x, 0.0, 0.0, 1.0)
'''

#: One that moves: the time is the host's.
PULSE: str = '''
from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex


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
    assert SHIPPED_SHADERS == ('textured', 'relief', 'unlit')
    for name in SHIPPED_SHADERS:
        assert (SHADERS / (name + '.spv')).is_file()


def test_what_a_shader_says_of_itself() -> None:
    # What kivy-vk's reflection does not say, read out of the module: what
    # the vertex stage reads of a vertex, by the names of the parameters of
    # `vertex` and in their order, and which class each buffer holds.
    for name in SHIPPED_SHADERS:
        data = (SHADERS / (name + '.spv')).read_bytes()
        attributes, written = interface(data, 'vertex_main')
        assert attributes == {
            'position': 0, 'normal': 1, 'texcoord': 2, 'color': 3}
        assert written == {
            'v_point_size': 0, 'v_uv': 1, 'v_normal': 2, 'v_world': 3,
            'v_color': 4, 'v_light': 5, 'v_eye': 6}
        read = interface(data, 'fragment_main')[0]
        assert set(read.values()) <= set(written.values())
        # The scene's class first, the materials' own after the textures,
        # each with its module in front as PySpirv names what is imported.
        classes = class_inputs(data)
        assert classes[3] == 'kivy_vk_3d.shaders.surface.Placement'
        assert sorted(classes.values()) == [
            'kivy_vk_3d.shaders.look.Look',
            'kivy_vk_3d.shaders.surface.Placement']
        assert max(classes) > 4

    with pytest.raises(ValueError):
        interface(b'\0' * 24)
    with pytest.raises(ValueError):
        class_inputs(b'\0' * 24)
    with pytest.raises(ValueError):
        interface(struct.pack('<5I', 0x07230203, 0x10000, 0, 1, 0), 'main')
    assert class_inputs(struct.pack('<5I', 0x07230203, 0x10000, 0, 1, 0)) == {}


def test_what_a_material_s_shader_takes() -> None:
    material = Material('textured')
    resources = {
        resource['name']: resource
        for resource in material.shader.resources}
    # The scene's buffer: what the library writes at every draw.
    placement = resources['uInput']
    assert placement['kind'] == 'storage_block'
    assert (placement['set'], placement['binding']) == (0, 3)
    assert [(member['name'], member['offset'])
            for member in placement['members']] == [
        ('value.view_projection', 0), ('value.model', 64),
        ('value.normal', 128), ('value.color', 192), ('value.light', 208),
        ('value.eye', 224)]
    assert placement['size'] == 240
    assert resources['uTex_albedo']['kind'] == 'sampler'
    assert resources['uTex_emissive']['kind'] == 'sampler'
    # The maps of bumps: a normal map, and a height. The normal map has
    # the name of the vertex's normal, and is not taken for it.
    assert resources['uTex_normal']['kind'] == 'sampler'
    assert resources['uTex_height']['kind'] == 'sampler'
    # What the vertex stage reads of a vertex.
    assert [resources[name]['location'] for name in (
        'position', 'normal', 'texcoord', 'color')] == [0, 1, 2, 3]
    # The material's own input is the other buffer, wherever it is.
    assert material.shader.input_block['name'] == \
        'uInput_kivy_vk_3d.shaders.look.Look'
    assert material.shader.input_block['size'] == 48
    assert material.input.packed_size() == 48
    # What is not lit has no bumps, and takes the same input.
    unlit = Material('unlit')
    assert unlit.shader.input_block['size'] == 48
    assert 'uTex_normal' not in {
        resource['name'] for resource in unlit.shader.resources}


@needs_pyspirv
def test_the_compiled_shaders_are_those_of_their_sources() -> None:
    done = subprocess.run(
        [sys.executable, str(ROOT / 'tools' / 'build_shaders.py'),
         '--check'], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


@needs_pyspirv
def test_the_library_s_modules_are_found() -> None:
    modules = shader_modules()
    assert sorted(modules) == [
        'kivy_vk_3d.shaders', 'kivy_vk_3d.shaders.look',
        'kivy_vk_3d.shaders.relief', 'kivy_vk_3d.shaders.surface',
        'kivy_vk_3d.shaders.textured', 'kivy_vk_3d.shaders.unlit']
    # Nothing of the library that is Python and not PySpirv: PySpirv
    # begins at kivy_vk_3d.shaders, and kivy_vk_3d above it is not read.
    assert 'kivy_vk_3d' not in modules


@needs_pyspirv
def test_pyspirv_finds_the_library_by_itself(tmp_path: Path) -> None:
    # What an app does when it is built: PySpirv's own compiler, which is
    # told nothing of this library. It finds `kivy_vk_3d.shaders` where the
    # library is installed, by the entry point the library declares, and
    # does not read kivy_vk_3d itself, which is Python.
    import pyspirv_builder
    source = tmp_path / 'stripes.py'
    source.write_text(STRIPES, encoding='utf-8')
    ours = compile_material(source)
    theirs = pyspirv_builder.compile(
        source, target='graphics', textures_top_down=True)
    assert theirs.spirv == ours
    # The vertex stage is the library's, imported as it is.
    assert [(attribute.name, attribute.location)
            for attribute in theirs.vertex_attributes] == [
        ('position', 0), ('normal', 1), ('texcoord', 2), ('color', 3)]
    assert [texture.name for texture in theirs.textures] == ['over']
    assert [read.class_name for read in theirs.class_inputs] == [
        'kivy_vk_3d.shaders.surface.Placement', 'Stripes']

    # And from the command line.
    done = subprocess.run(
        [sys.executable, '-m', 'pyspirv_builder', str(source),
         '-o', str(tmp_path / 'stripes.spv'), '--target', 'graphics',
         '--textures-top-down'], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert (tmp_path / 'stripes.spv').read_bytes() == ours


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
def test_a_material_that_places_its_vertices_itself(tmp_path: Path) -> None:
    source = tmp_path / 'shifted.py'
    source.write_text(SHIFTED, encoding='utf-8')
    material = Material(source, color=(0., 1., 0., 1.))
    fbo, scene = shown()
    scene.camera.position = (0., 0., 6.)
    scene.place(Geometry.box(1.), material=material)
    # One further along x than where the scene put it, and the right way
    # up and round: the vertex stage is handed y up, as PySpirv has it.
    middle = SIZE // 2
    one = int(SIZE * .5 / (6. * 0.46630765815))
    assert near(at(fbo, middle, middle), BLACK)
    assert near(at(fbo, middle + one, middle), GREEN)
    scene.root.children[0].position = (0., 1., 0.)
    assert near(at(fbo, middle + one, middle), BLACK)
    assert near(at(fbo, middle + one, middle + one), GREEN)

    # It has no class of its own: nothing to give it.
    assert material.input is None
    assert material.shader.input_block is None
    with pytest.raises(ValueError, match='takes no input'):
        material.input = struct.pack('<4f', 1., 1., 1., 1.)
    material.input = None


@needs_pyspirv
def test_a_material_that_does_not_fit_says_why(tmp_path: Path) -> None:
    source = tmp_path / 'askew.py'
    # A vertex stage that reads nothing of a vertex places nothing.
    source.write_text(NOWHERE, encoding='utf-8')
    with pytest.raises(ValueError, match='takes no `position`'):
        Material(source)
    # What a vertex here does not have.
    source.write_text(TANGENT, encoding='utf-8')
    with pytest.raises(ValueError, match='`tangent`'):
        Material(source)
    # Where the scene puts it is in the scene's Placement.
    source.write_text(UNPLACED, encoding='utf-8')
    with pytest.raises(ValueError, match='Placement'):
        Material(source)
    # A fragment stage alone is no material.
    with pytest.raises(ValueError, match='vertex_main'):
        Material(compile_picture('flat.py', text='''
from pyspirv import *


def main(uv: float2) -> float4:
    return float4(1.0)
'''))
    # A source that does not compile says where.
    source.write_text(STRIPES.replace('fract(', 'frac('), encoding='utf-8')
    with pytest.raises(ShaderCompileError, match='askew.py:14'):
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
