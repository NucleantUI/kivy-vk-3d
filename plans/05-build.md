# 05 — The package, its dependencies, tests

Done: see "Status" at the end. Overview: `00-overview.md`.

## Goal

`uv sync` in this folder builds the library against the kivy-vk beside it,
and `uv run pytest` draws real pictures and reads them back.

## Layout

    kivy-vk-3d/
        plan.md  plans/
        pyproject.toml  setup.py  MANIFEST.in  README.md  LICENSE
        tools/
            fetch_dependencies.py     fastgltf, simdjson, simdutf -> deps/
            build_shaders.py          kivy_vk_3d/shaders/*.py -> *.spv
        deps/                         fetched, not kept in git
        wheelhouse/                   the Kivy wheel kivy-vk built, a copy
        src/kivy_vk_3d/
            __init__.py  __init__.pyi
            gltf.pyx  gltf.pyi  gltf_shim.h  gltf_shim.cpp       plan 01
            scene.pyx  scene.pxd  scene.pyi                       plan 02
            model.py  controls.py  view.py  and their .pyi        plan 02
            compile.py  _spirv.py                                 plan 03
            shaders/                                              plan 03
                __init__.py  surface.py  look.py                  PySpirv, not Python
                textured.py  relief.py  unlit.py  and their .spv
        examples/                     duck, gallery, viewer, material, bumps, many
            models/                   a helmet, a duck and a fox, with their licences
            fetch_models.py           more sample models -> models/more/
        tests/

Two extensions:

- `kivy_vk_3d.gltf`: C++20, fastgltf and the shim. No Kivy in it.
- `kivy_vk_3d.scene`: Cython against Kivy's and kivy-vk's declarations, as
  kivy-vk-skia's `canvas` is. Links nothing: kivy-vk is reached through its
  table of functions.

The stubs (`.pyi`) hold the documentation and the `.pxd` goes into the
wheel, so that another extension can inherit `Scene3D` in Cython.

## Dependencies

- **Kivy** from `./wheelhouse`: a copy of the wheel that kivy-vk's
  `tools/build_kivy.py` built into `../kivy-vk/wheelhouse`. PyPI's Kivy of
  the same version lacks what kivy-vk registers itself with. A copy,
  because kivy-vk's own `pyproject.toml` names its index `./wheelhouse`
  and uv reads that against the project being synced: pointing this
  project at `../kivy-vk/wheelhouse` gives two indexes for one package,
  which uv refuses. kivy-vk-skia keeps a copy for the same reason.
- **kivy-vk** as a path source, `../kivy-vk`: at build time for its `.pxd`
  files and headers, and at run time.
- **kivy-vk-skia** as a path source in a group of its own, `skia`
  (`uv sync --group skia`): for the test and the example of plan 04. The
  library does not import it, and the test is skipped without it.
- **pyspirv[compiler]** (0.0.3 or newer; the extra brings wasmtime) in the
  dev group, for `build_shaders.py` and for materials given as source. Nothing else
  compiles a shader: the first version also needed `glslangValidator`,
  for a vertex stage in GLSL that is gone (03).
- zelda-vk's index is not used. It stays the fallback if a path source
  cannot be built on some machine, for that machine and not in
  `pyproject.toml`.

## Tests

As kivy-vk's: `conftest.py` imports `kivy_vk` first and keeps the window
hidden; a scene is drawn into an `Fbo` and its image's pixels are read.
What is asserted is a colour at a place, with a little slack.

## What to watch

- **The first `uv sync` builds kivy-vk from source**, which takes minutes.
  After that uv's cache has it until kivy-vk changes.
- **setuptools builds an editable install in a temporary folder**, so
  fastgltf, simdjson and simdutf would be compiled again at every sync.
  `setup.py` compiles them itself into `build/deps/`, once for each
  platform, Python and set of flags, and hands the objects to the
  extension. A sync after a change to the library's own code takes about
  20 seconds.
- **Both extensions for macOS 11 and newer**, as kivy-vk's `setup.py`
  does it, or the linker warns and delocate refuses the wheel.
- **cibuildwheel for iOS and Android** is configuration copied from
  kivy-vk-skia once macOS works. The code has no platform in it. fastgltf
  on Android links `android` for assets; the library reads files through
  Python instead, so that is not needed.
- **Not in git:** `deps/`, `build/`, `wheelhouse/`, the built extensions
  and `uv.lock`. The lock names paths and a wheel of this machine.

## Steps

1. `pyproject.toml`, `setup.py` with one row per platform as
   kivy-vk-skia's, an empty `scene` extension that cimports from kivy-vk.
   `uv sync` works.
2. `tools/fetch_dependencies.py`.
3. `tools/build_shaders.py`.
4. `tests/conftest.py`.

## Status

Done, 2026-12-28, on macOS x86_64 with Python 3.13. `uv sync` builds both
extensions against `../kivy-vk`; `uv run pytest` runs 78 tests in about 5
seconds; `uv run tools/build_shaders.py --check` says whether the `.spv`
files in the tree are what their sources compile to.

Different from the plan: the Kivy wheel is a copy in `./wheelhouse`;
kivy-vk-skia is in a group of its own; the dependencies' objects are kept
in `build/deps/`.

Not done: wheels for iOS and Android (the `cibuildwheel` section has macOS
only), and nothing was built on Linux. zelda-vk's index was not needed.
