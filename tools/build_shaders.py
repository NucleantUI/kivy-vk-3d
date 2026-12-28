#!/usr/bin/env python3
"""Compiles the shaders that come with kivy-vk-3d.

    uv run tools/build_shaders.py            # writes the .spv files
    uv run tools/build_shaders.py --check    # says which ones are stale

- ``src/kivy_vk_3d/shaders/mesh.vert`` (GLSL, the vertex stage of every
  mesh) by ``glslangValidator``, which has to be on the PATH.
- ``src/kivy_vk_3d_shaders/textured.py`` and ``unlit.py`` (PySpirv) by
  PySpirv's compiler, which the ``dev`` group installs.

What they make is kept in the source tree, in ``src/kivy_vk_3d/shaders``,
and goes into the wheel from there: whoever installs the library needs
neither compiler.
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType

ROOT: Path = Path(__file__).resolve().parent.parent
SHADERS: Path = ROOT / 'src' / 'kivy_vk_3d' / 'shaders'
SOURCES: Path = ROOT / 'src' / 'kivy_vk_3d_shaders'

#: The vertex stage, and what it is compiled to.
VERTEX: Path = SHADERS / 'mesh.vert'
#: The materials: each ``<name>.py`` of SOURCES into ``<name>.spv``.
MATERIALS: tuple[str, ...] = ('textured', 'unlit')


def compile_module() -> ModuleType:
    # kivy_vk_3d/compile.py by its path: the package itself may not be
    # built yet, and that file needs nothing of it.
    path = ROOT / 'src' / 'kivy_vk_3d' / 'compile.py'
    spec = importlib.util.spec_from_file_location('_kv3d_compile', path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def vertex_stage() -> bytes:
    tool = shutil.which('glslangValidator')
    if tool is None:
        raise SystemExit(
            'build_shaders: glslangValidator is not on the PATH (it comes '
            'with the Vulkan SDK, and as "glslang" in Homebrew)')
    with tempfile.TemporaryDirectory() as folder:
        made = Path(folder) / 'mesh.vert.spv'
        done = subprocess.run(
            [tool, '-V', '--target-env', 'vulkan1.0', '--quiet', '-o',
             str(made), str(VERTEX)],
            capture_output=True, text=True)
        if done.returncode != 0:
            raise SystemExit('build_shaders: {}\n{}{}'.format(
                VERTEX.name, done.stdout, done.stderr))
        return made.read_bytes()


def built() -> dict[Path, bytes]:
    compiler = compile_module()
    made = {SHADERS / (VERTEX.name + '.spv'): vertex_stage()}
    for name in MATERIALS:
        try:
            made[SHADERS / (name + '.spv')] = compiler.compile_material(
                SOURCES / (name + '.py'))
        except compiler.ShaderCompileError as error:
            raise SystemExit('build_shaders: {}'.format(error)) from None
    return made


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument(
        '--check', action='store_true',
        help='write nothing; fail when a file in the tree is not what its '
             'source compiles to')
    arguments = parser.parse_args()
    stale = 0
    for path, data in built().items():
        same = path.is_file() and path.read_bytes() == data
        where = path.relative_to(ROOT)
        if arguments.check:
            print('{}: {}'.format(where, 'up to date' if same else 'STALE'))
            stale += not same
        elif same:
            print('{}: up to date'.format(where))
        else:
            path.write_bytes(data)
            print('{}: written, {} bytes'.format(where, len(data)))
    return 1 if stale else 0


if __name__ == '__main__':
    raise SystemExit(main())
