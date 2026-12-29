"""A material's PySpirv source into the SPIR-V a `Material` takes, and a
picture's into what a canvas of kivy-vk's takes.

For trying things out, and for `tools/build_shaders.py`. It needs PySpirv's
compiler installed (`pip install "pyspirv[compiler]"`), which the library
itself does not: an app that ships compiles its shaders when it is built
and loads the `.spv` files. That is one line for each::

    python -m pyspirv_builder marble.py -o marble.spv --target graphics --textures-top-down

or, with PySpirv as the app's build backend, a table in its pyproject.toml::

    [tool.pyspirv.globals]
    textures-top-down = true

    [tool.pyspirv.marble]
    source = "src/myapp/shaders/marble.py"
    output = "src/myapp/shaders/marble.spv"
    target = "graphics"

Either finds `kivy_vk_3d.shaders` where the library is installed.

This file imports nothing of the library, so that the tool can load it
before the library is built.
"""

from __future__ import annotations

from os import PathLike, fspath
from pathlib import Path

__all__ = (
    'ShaderCompileError', 'compile_material', 'compile_picture',
    'shader_modules')

#: The package of PySpirv modules that comes with the library: the folder
#: `shaders` beside this file.
SHADER_PACKAGE: str = 'kivy_vk_3d.shaders'


class ShaderCompileError(ValueError):
    """A material's source that does not compile: the message says where."""


def shader_modules() -> dict[str, str]:
    """The library's own PySpirv modules, by dotted name:
    `kivy_vk_3d.shaders` and what is in it.

    A shader is compiled with these, whatever else is installed: they are
    the ones of the library that draws with what is compiled.
    """
    modules: dict[str, str] = {}
    folder = Path(__file__).resolve().parent / 'shaders'
    for entry in sorted(folder.glob('*.py')):
        name = SHADER_PACKAGE if entry.stem == '__init__' else \
            '{}.{}'.format(SHADER_PACKAGE, entry.stem)
        modules[name] = entry.read_text(encoding='utf-8')
    return modules


def compile_material(
        source: str | PathLike[str], *, text: str | None = None) -> bytes:
    """The SPIR-V of the material in the file `source`, for a `Material`.

    It imports the library's modules, and the PySpirv modules beside it
    and those installed, as PySpirv finds them.

    With `text`, that is compiled instead, and `source` only names it in
    messages and says where the modules it imports are looked for.
    """
    return _compile(source, text, 'graphics')


def compile_picture(
        source: str | PathLike[str], *, text: str | None = None) -> bytes:
    """The SPIR-V of the picture in the file `source`: a PySpirv fragment
    shader (`def main(uv: float2) -> float4`), for kivy-vk's
    `VkCanvas.add_post_shader`. A material takes such a canvas as a
    texture.

    `text` is as for `compile_material`.
    """
    return _compile(source, text, 'fragment')


def _compile(
        source: str | PathLike[str], text: str | None, target: str) -> bytes:
    try:
        import pyspirv_builder
        import wasmtime  # noqa: F401  (what the compiler runs on)
    except ImportError as error:
        raise ShaderCompileError(
            'compiling a shader from its source needs PySpirv\'s compiler '
            '({}): pip install "pyspirv[compiler]". Or compile it when '
            'the app is built, and load the .spv file.'.format(
                error)) from None
    path = Path(fspath(source))
    if text is None:
        text = path.read_text(encoding='utf-8')
    try:
        # kivy-vk hands every texture over with its top row first.
        shader = pyspirv_builder.compile_source(
            text, file=path, target=target, textures_top_down=True,
            modules=shader_modules())
    except pyspirv_builder.CompileError as error:
        where = Path(error.file).name if error.file else \
            path.name or 'the shader'
        if error.line is not None:
            where = '{}:{}'.format(where, error.line)
        raise ShaderCompileError(
            '{}: {}'.format(where, error.message)) from None
    return shader.spirv
