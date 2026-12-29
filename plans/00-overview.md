# 00 — Overview: 3D on top of kivy-vk

Pre-plans for `../plan.md`: what each piece is, what was checked before
writing it, and the order to do it in.

**Status, 2026-12-28.** All five are built, with examples to run
(`examples/`, seven of them, and three models to look at) and 78 tests that draw and read pixels back
(`uv run pytest`). Each plan ends with a "Status" that says what was done
and what turned out differently from what it planned; the text above it
was brought up to date where it had become wrong. 03 was done over the
same day, when PySpirv 0.0.2 came out: both stages of every shader are
PySpirv now. Bumps came on 2026-12-29, and parallax mapping for them the
same day. PySpirv 0.0.3 came out that day too, and everything asked of it
is in use: 03 says how.

What these plans rest on was tried first, in throwaway scripts against the
kivy-vk in `../kivy-vk`; each plan says what under "Checked already".

| Plan | What | Size | Needs |
|---|---|---|---|
| `01-object-loader.md` | fastgltf behind a small C++ shim, wrapped in Cython: a glTF file as buffers | medium | — |
| `02-scene-and-camera.md` | `Scene3D`, a canvas that draws placed models through a camera | medium | 01 for models, 03 to draw |
| `03-shaders.md` | Materials: both stages of a shader in PySpirv | small | — |
| `04-object-textures.md` | Skia and PySpirv pictures as the textures of objects | small | 02, 03 |
| `05-build.md` | The package, its dependencies, tests | small | — |

Order of work: 05 (an empty package that builds), 03, 02 with a cube made by
hand, 01, 04, then the example.

## What this is

`kivy-vk-3d`, package `kivy_vk_3d`: a library beside kivy-vk-skia, built on
kivy-vk the same way (Cython, against kivy-vk's `.pxd` files). It

- loads glTF models (`.glb`, `.gltf`),
- places them in a scene, any number of times each,
- draws the scene through a camera into a canvas of Kivy's.

The canvas is a `VkCanvas`. So the whole 3D picture is one image, as
`plan.md` guessed: Kivy draws its menus and 2D over and under it, a post
shader can run over it, and another shader can take it as a texture. In
KivEnt it goes into a `GameSystem`'s canvas the way zelda-vk's `Stage` puts
its `VkRenderContext` there.

## What was found

1. **kivy-vk already draws 3D.** `kivy_vkgl_direct.h` draws vertex buffers
   with attributes and indices, tests and writes depth, culls faces, and
   binds uniform blocks, storage blocks and samplers by reflection. A
   `VkCanvas` draws into an image that has a depth buffer. **Nothing in
   kivy-vk has to change for the first version.**
2. **kivy-vk's own instructions are not enough.** A `VkRenderContext` has
   one shader with one set of values, and every context is a canvas with an
   image of its own. Two models in two contexts share no depth buffer. So
   the library has its own canvas, in Cython, which makes the draw calls
   itself through the table `vulkan_direct_table()` returns. That is the
   extension point kivy-vk documents, and how kivy-vk-skia is built.
3. **PySpirv was enough for the fragment stage, not for the vertex
   stage; since 0.0.2 it is enough for both.** A fragment stage took
   textures and a class input, which is all that painting an object needs.
   The vertex stage had no vertex buffers: only `vertex_index` and one
   input. Filed as
   [PySpirv #4](https://github.com/NucleantUI/PySpirv/issues/4), as a
   request for its SPIR-V output on Vulkan's terms, and answered in 0.0.2
   with vertex attributes, several class inputs and `discard()`. The first
   version had a vertex stage of the library's own in Vulkan GLSL; now a
   material is one PySpirv module with both stages, and the library gives
   it `place()` to call. See 03.
4. **fastgltf is at 1.0.3 and needs C++20**, plus simdjson 5.3.0 and
   simdutf 9.3.3 as single files. It decodes no images: Kivy's image
   provider (Skia, in kivy-vk) does that.
5. **Every draw uploads its vertices again.** kivy-vk copies the vertices
   and indices of a draw into the frame's arena. A scene is only drawn
   again when something in it changed, so a still scene costs nothing, but
   a moving camera copies every mesh each frame. Fine for a handful of
   models. Buffers that stay on the GPU are a later change in kivy-vk.
   (Measured since: the example holds 60 frames a second on this Intel
   Mac with a 46 000-index model turning.)
6. **Found while building: Kivy's own instructions inside a `VkCanvas` are
   cut to the GL viewport**, which is the window's or the `Fbo`'s size. A
   picture that Kivy's instructions draw is therefore made in an `Fbo`,
   which has a size of its own, and its texture given to the material.
   Skia canvases and shader pictures are not cut. See 04.
7. **Found while building: PySpirv compiled the `__init__.py` of every
   package above a module it imports**, so a PySpirv module could not
   live inside `kivy_vk_3d`, whose `__init__.py` is ordinary Python, and
   the modules a material imports were a package of their own. PySpirv
   0.0.3 reads a package only when something is taken from it, and the
   modules are `kivy_vk_3d.shaders` now. See 03.

## What plan.md asked

- **Cython or pybind for fastgltf?** Cython, over a C++ shim with a plain C
  interface. fastgltf's own interface is variants, optionals and templates,
  which Cython cannot declare well. The shim uses fastgltf as it is meant
  to be used and hands back flat arrays. pybind11 would add a second
  toolchain for one module; the canvas has to be Cython anyway.
- **Is a `VertexInput` needed, like `ShaderInput`?** Not as a protocol. A
  `ShaderInput` packs a handful of named values into a block. Vertices are
  bytes already, in the glTF buffer. What takes them is `Geometry`, which
  holds vertex and index bytes and accepts anything with the buffer
  protocol. The loader fills one in C++, without a Python object per
  vertex.
- **Can PySpirv put textures on an object?** Yes. See 03 and 04.
- **Project the whole 3D engine to a texture?** Yes: that is what
  `Scene3D` being a `VkCanvas` gives.

## Scope

Now: static meshes; a colour texture, an emissive texture, a normal map
and a picture of heights per material in the shader that comes with the
library (any number in one's own); one directional light and ambient; an
orbit camera; macOS.

Later, each its own plan when it is wanted:

- Skins, animations, morph targets, the cameras and lights a glTF holds.
- Compressed assets (Draco, meshopt, KTX2).
- Shadows, PBR, anti-aliasing.
- Picking (which object is under the pointer).
- Buffers kept on the GPU, and one program shared by materials (kivy-vk).
- 3D physics. KivEnt has none; this is a renderer.
- iOS and Android wheels: the code has nothing of a platform in it, so this
  is build configuration only (05).

## What is asked of the libraries under this one

Each list was made from going through everything this library does and
plans. Nothing in them blocks what is here.

- PySpirv [#8](https://github.com/NucleantUI/PySpirv/issues/8) and
  [#9](https://github.com/NucleantUI/PySpirv/issues/9) are done: 0.0.3
  has all of it, and all of it is in use (03).
- [PySpirv #15](https://github.com/NucleantUI/PySpirv/issues/15), from
  putting 0.0.3 to use: an error message that names the wrong file, and a
  function handed to a function that cannot read a material's input.
- [kivy-vk #1](https://github.com/NucleantUI/kivy-vk/issues/1): a
  mipmapped texture of an odd size is black in a shader (a bug), copied
  textures lose their mipmaps, vertices uploaded at every draw, a program
  for each shader, the name of the structure inside a block, Kivy's
  instructions cut inside a nested canvas, the Kivy wheel, how a copy and
  a canvas are sampled, `largePoints` for points wider than a pixel, and
  for later more samples, a depth to sample and cube images.

## Dependencies

- kivy-vk and kivy-vk-skia come from the folders beside this one, as path
  sources. The index of zelda-vk is not used. The Kivy wheel that kivy-vk
  needs is a copy in `./wheelhouse` (05 says why a copy).
- fastgltf, simdjson and simdutf are fetched by a script at pinned versions
  with their hashes checked, and compiled into the extension. No system
  library is needed.
- PySpirv is needed to build shaders, not to run: the compiled `.spv` files
  are in the package.
