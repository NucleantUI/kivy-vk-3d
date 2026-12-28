"""A material's PySpirv source into the SPIR-V a `Material` takes, and a
picture's into what a canvas of kivy-vk's takes.

For trying things out, and for `tools/build_shaders.py`. It needs `pyspirv`
and `wasmtime` installed, which the library itself does not: an app that
ships compiles its shaders when it is built, with PySpirv's own build
backend, and loads the `.spv` files::

    [tool.pyspirv.globals]
    textures-top-down = true

    [tool.pyspirv.marble]
    source = "src/myapp/shaders/marble.py"
    output = "src/myapp/shaders/marble.spv"
    target = "graphics"

This file imports nothing of the library, so that the tool can load it
before the library is built.
"""

from __future__ import annotations

from os import PathLike, fspath
from pathlib import Path
from typing import Any

__all__ = (
    'ShaderCompileError', 'compile_material', 'compile_picture',
    'shader_modules')

#: What every material is compiled with. kivy-vk hands every texture over
#: with its top row first.
OPTIONS: str = 'target=graphics format=spirv textures-top-down=1'

#: What a picture is compiled with: a shader that paints a plane by
#: itself, which a material then takes as a texture.
PICTURE_OPTIONS: str = 'target=fragment format=spirv textures-top-down=1'

#: The package of PySpirv modules that comes with the library, beside it.
SHADER_PACKAGE: str = 'kivy_vk_3d_shaders'

_compiler: Any = None


class ShaderCompileError(ValueError):
    """A material's source that does not compile: the message says where."""


def shader_modules(beside: Path | None = None) -> dict[str, str]:
    """The PySpirv modules a material may import, by dotted name.

    The library's own (`kivy_vk_3d_shaders`), and with `beside`, the `.py`
    files of that folder and below it, as PySpirv itself finds them.
    """
    modules: dict[str, str] = {}
    if beside is not None:
        _add_tree(modules, beside, ())
    package = Path(__file__).resolve().parent.parent / SHADER_PACKAGE
    _add_tree(modules, package, (SHADER_PACKAGE,))
    return modules


def _add_tree(
        modules: dict[str, str], folder: Path, prefix: tuple[str, ...]
) -> None:
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return
    for entry in entries:
        if entry.name.startswith(('.', '__pycache__')):
            continue
        if entry.is_dir():
            if entry.name.isidentifier() and (entry / '__init__.py').is_file():
                _add_tree(modules, entry, (*prefix, entry.name))
        elif entry.suffix == '.py':
            parts = prefix if entry.stem == '__init__' else \
                (*prefix, entry.stem)
            if parts and all(part.isidentifier() for part in parts) and \
                    parts != ('pyspirv',):
                modules.setdefault(
                    '.'.join(parts), entry.read_text(encoding='utf-8'))


def compile_material(
        source: str | PathLike[str], *, text: str | None = None) -> bytes:
    """The SPIR-V of the material in the file `source`, for a `Material`.

    With `text`, that is compiled instead, and `source` only names it in
    messages and says where the modules it imports are looked for.
    """
    return _compile(source, text, OPTIONS)


def compile_picture(
        source: str | PathLike[str], *, text: str | None = None) -> bytes:
    """The SPIR-V of the picture in the file `source`: a PySpirv fragment
    shader (`def main(uv: float2) -> float4`), for kivy-vk's
    `VkCanvas.add_post_shader`. A material takes such a canvas as a
    texture.

    `text` is as for `compile_material`.
    """
    return _compile(source, text, PICTURE_OPTIONS)


def _compile(
        source: str | PathLike[str], text: str | None, options: str
) -> bytes:
    global _compiler
    try:
        from pyspirv_builder import _compiler as backend
    except ImportError as error:
        raise ShaderCompileError(
            'compiling a shader from its source needs pyspirv and '
            'wasmtime installed ({}). Compile it when the app is built '
            'instead, and load the .spv file.'.format(error)) from None
    path = Path(fspath(source))
    if text is None:
        text = path.read_text(encoding='utf-8')
    if _compiler is None:
        _compiler = backend.Compiler()
    if path.name and not any(letter.isspace() for letter in path.name):
        options += ' file=' + path.name
    modules = shader_modules(path.parent if path.parent.is_dir() else None)
    try:
        compiled, _ = _compiler.compile(text, options, modules)
    except backend.CompileError as error:
        where = error.file or path.name or 'the shader'
        if error.line is not None:
            where = '{}:{}'.format(where, error.line)
        raise ShaderCompileError(
            '{}: {}'.format(where, error.message)) from None
    return compiled
