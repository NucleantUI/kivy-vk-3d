# What a wheel of kivy-vk-3d is built of. What the project is, is in
# pyproject.toml.
#
# - ``kivy_vk_3d.gltf``: the loader. Cython over ``gltf_shim.cpp``, which is
#   C++20 over fastgltf. fastgltf and the two libraries it needs (simdjson,
#   simdutf) are compiled from ``deps``, where ``tools/fetch_dependencies.py``
#   puts them. Nothing of Kivy is in it.
# - ``kivy_vk_3d.scene``: the scene, in Cython, compiled against the
#   declarations of the Kivy and the kivy-vk that are installed where this
#   runs. It links nothing: kivy-vk is reached through its table of
#   functions.
#
# The three libraries take a minute to compile and never change between two
# builds, so their object files are kept in ``build/deps`` and compiled
# again only when what they are made of is newer. An editable install
# (``uv sync``) compiles into a folder it throws away, which is why they
# are kept here and not left to setuptools.
#
# What differs between platforms is in the ``PLATFORMS`` table and nowhere
# else. A platform without a row is not built yet.

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import sysconfig
from dataclasses import dataclass
from pathlib import Path

from Cython.Build import cythonize
from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext

ROOT: Path = Path(__file__).resolve().parent

#: The package, from this file's folder: setuptools takes no absolute path.
PACKAGE: str = 'src/kivy_vk_3d'

GLTF_MODULE: str = 'kivy_vk_3d.gltf'

#: Where tools/fetch_dependencies.py puts fastgltf, simdjson and simdutf,
#: from this file's folder, and what it writes last.
DEPS: str = 'deps'
DEPS_VERSIONS: Path = ROOT / DEPS / 'versions.json'

#: Where their object files are kept from one build to the next.
DEPS_BUILT: Path = ROOT / 'build' / 'deps'

#: What is compiled of them. Not fastgltf's exporter: nothing is written.
DEPS_SOURCES: tuple[str, ...] = (
    'fastgltf/src/base64.cpp',
    'fastgltf/src/crc32.cpp',
    'fastgltf/src/io.cpp',
    'fastgltf/src/parser.cpp',
    'fastgltf/src/uri.cpp',
    'fastgltf/src/validate.cpp',
    'simdjson/simdjson.cpp',
    'simdutf/simdutf.cpp',
)
DEPS_INCLUDES: tuple[str, ...] = (
    'fastgltf/include', 'simdjson', 'simdutf')

#: simdutf with its base64 only, as fastgltf's own build has it: that is
#: all fastgltf uses of it.
DEPS_MACROS: tuple[tuple[str, str], ...] = (
    ('SIMDUTF_FEATURE_DETECT_ENCODING', '0'),
    ('SIMDUTF_FEATURE_ASCII', '0'),
    ('SIMDUTF_FEATURE_LATIN1', '0'),
    ('SIMDUTF_FEATURE_UTF8', '0'),
    ('SIMDUTF_FEATURE_UTF16', '0'),
    ('SIMDUTF_FEATURE_UTF32', '0'),
    ('SIMDUTF_FEATURE_BASE64', '1'),
    ('NDEBUG', '1'),
)


@dataclass(frozen=True, kw_only=True)
class Platform:
    #: What the C++ of the loader is compiled with. No flag names a kind of
    #: processor: fastgltf and simdjson pick their code by the one they
    #: run on.
    cxx_args: tuple[str, ...]
    #: The oldest system a build is for, whatever starts the build: the
    #: version, the compiler and linker argument that names it (``{}`` is
    #: the version), and the variable of the environment a wheel's tag is
    #: made from. None where a platform has no such thing; no argument
    #: where the compiler takes the version from the variable.
    oldest_system: str | None
    oldest_system_arg: str | None
    oldest_system_variable: str | None


#: By ``sys.platform``.
PLATFORMS: dict[str, Platform] = {
    'darwin': Platform(
        cxx_args=('-std=c++20', '-O3', '-fvisibility=hidden'),
        # kivy-vk's own oldest macOS. The argument is needed beside the
        # variable: a Python can have an older one in its own compiler
        # flags, and fastgltf's std::filesystem needs 10.15.
        oldest_system='11.0',
        oldest_system_arg='-mmacosx-version-min={}',
        oldest_system_variable='MACOSX_DEPLOYMENT_TARGET',
    ),
    'ios': Platform(
        cxx_args=('-std=c++20', '-O3', '-fvisibility=hidden'),
        # kivy-vk's own oldest iOS, and the one of Python's wheels.
        oldest_system='13.0',
        oldest_system_arg=None,
        oldest_system_variable='IPHONEOS_DEPLOYMENT_TARGET',
    ),
    'linux': Platform(
        cxx_args=('-std=c++20', '-O3', '-fvisibility=hidden'),
        oldest_system=None,
        oldest_system_arg=None,
        oldest_system_variable=None,
    ),
    'android': Platform(
        cxx_args=('-std=c++20', '-O3', '-fvisibility=hidden'),
        oldest_system=None,
        oldest_system_arg=None,
        oldest_system_variable=None,
    ),
}


def platform_row() -> Platform:
    platform = PLATFORMS.get(sys.platform)
    if platform is None:
        raise SystemExit(
            'kivy-vk-3d: no row for {} in PLATFORMS of setup.py'.format(
                sys.platform))
    return platform


def package_folder(name: str, missing: str) -> Path:
    spec = importlib.util.find_spec(name)
    if spec is None or not spec.submodule_search_locations:
        raise SystemExit(
            'kivy-vk-3d is built against an installed {}, and none is '
            'installed here. {}'.format(name, missing))
    return Path(spec.submodule_search_locations[0])


def kivy_includes(kivy: Path) -> list[str]:
    # The same folders as kivy.get_includes().
    return [
        str(kivy / 'graphics'), str(kivy / 'tools' / 'gles_compat'),
        str(kivy / 'include')]


def version(text: str) -> tuple[int, ...]:
    # '11.0' as (11, 0). () for what is no version.
    try:
        return tuple(int(part) for part in text.split('.'))
    except ValueError:
        return ()


def oldest_system_args(platform: Platform) -> list[str]:
    # The argument for the platform's oldest system, or for a newer one
    # when the environment asks for that. The variable is set as well: it
    # is what setuptools tags the wheel with.
    oldest = platform.oldest_system
    variable = platform.oldest_system_variable
    if oldest is None or variable is None:
        return []
    asked = os.environ.get(variable, '')
    if version(asked) > version(oldest):
        oldest = asked
    os.environ[variable] = oldest
    if platform.oldest_system_arg is None:
        return []
    return [platform.oldest_system_arg.format(oldest)]


def check_dependencies() -> None:
    missing = [
        source for source in DEPS_SOURCES
        if not (ROOT / DEPS / source).is_file()]
    if missing or not DEPS_VERSIONS.is_file():
        raise SystemExit(
            'kivy-vk-3d: fastgltf, simdjson and simdutf are not in {}. '
            'Run: python tools/fetch_dependencies.py\n(it downloads the '
            'three at the versions it pins and checks what it got)'.format(
                ROOT / DEPS))


def extensions() -> list[Extension]:
    platform = platform_row()
    check_dependencies()
    kivy = package_folder(
        'kivy', 'Its wheel is taken from the wheelhouse of kivy-vk.')
    kivy_vk = package_folder(
        'kivy_vk', 'It is a requirement of the build.')
    system = oldest_system_args(platform)
    built = cythonize(
        [
            # The objects of fastgltf, simdjson and simdutf are added to
            # it by BuildWithDependencies.
            Extension(
                GLTF_MODULE,
                [
                    '{}/gltf.pyx'.format(PACKAGE),
                    '{}/gltf_shim.cpp'.format(PACKAGE),
                ],
                language='c++',
                include_dirs=[PACKAGE] + [
                    '{}/{}'.format(DEPS, folder) for folder in DEPS_INCLUDES],
                define_macros=list(DEPS_MACROS),
                depends=['{}/gltf_shim.h'.format(PACKAGE)],
                extra_compile_args=list(platform.cxx_args) + system,
                extra_link_args=list(system),
            ),
            # It has the types of kivy-vk's canvas and links nothing.
            Extension(
                'kivy_vk_3d.scene',
                ['{}/scene.pyx'.format(PACKAGE)],
                include_dirs=kivy_includes(kivy) + [
                    str(kivy_vk / 'vkgl' / 'include')],
                extra_compile_args=list(system),
                extra_link_args=list(system),
            ),
        ],
        # Kivy's .pxi files, and where kivy-vk's declarations are.
        include_path=kivy_includes(kivy) + [str(kivy_vk.parent)],
        # As Kivy compiles its own files.
        compiler_directives={
            'c_string_encoding': 'utf-8',
            'language_level': 3,
        })
    return built


class BuildWithDependencies(build_ext):
    def build_extension(self, ext: Extension) -> None:
        if ext.name == GLTF_MODULE:
            ext.extra_objects = list(ext.extra_objects or []) + \
                self.dependency_objects(ext)
        super().build_extension(ext)

    def dependency_objects(self, ext: Extension) -> list[str]:
        # The object files of fastgltf, simdjson and simdutf, compiled
        # where they are kept, each only when it is older than what it is
        # made of or was made another way.
        arguments = list(ext.extra_compile_args or [])
        made_with = {
            'arguments': arguments,
            'macros': [list(macro) for macro in DEPS_MACROS],
            'versions': DEPS_VERSIONS.read_text(encoding='utf-8'),
            'compiler': ' '.join(
                getattr(self.compiler, 'compiler_cxx', None) or []),
            # What a build for another machine than this one differs in.
            'archflags': os.environ.get('ARCHFLAGS', ''),
        }
        key = hashlib.sha256(
            json.dumps(made_with, sort_keys=True).encode()).hexdigest()[:16]
        kept = DEPS_BUILT / '{}-{}-{}'.format(
            sysconfig.get_platform(), sys.implementation.cache_tag, key)
        kept.mkdir(parents=True, exist_ok=True)

        sources = ['{}/{}'.format(DEPS, source) for source in DEPS_SOURCES]
        objects = self.compiler.object_filenames(
            sources, output_dir=str(kept))
        headers = [
            path for folder in DEPS_INCLUDES
            for path in (ROOT / DEPS / folder).rglob('*.h*')]
        newest_header = max(
            (path.stat().st_mtime for path in headers), default=0.)
        stale = []
        for source, made in zip(sources, objects):
            made_at = os.path.getmtime(made) if os.path.isfile(made) else 0.
            if made_at < max(
                    os.path.getmtime(ROOT / source), newest_header):
                stale.append(source)
        if stale:
            self.announce(
                'kivy-vk-3d: compiling {} (kept in {})'.format(
                    ', '.join(Path(source).name for source in stale), kept),
                level=2)
            self.compiler.compile(
                stale, output_dir=str(kept),
                macros=[tuple(macro) for macro in DEPS_MACROS],
                include_dirs=[
                    '{}/{}'.format(DEPS, folder) for folder in DEPS_INCLUDES],
                extra_postargs=arguments)
        return objects


setup(
    ext_modules=extensions(),
    cmdclass={'build_ext': BuildWithDependencies})
