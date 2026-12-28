# 03 — Shaders: materials in PySpirv

Done, and done over once: see "Status" at the end. Overview:
`00-overview.md`.

## Goal

A material is a PySpirv module with both stages of a shader. Its vertex
stage reads the mesh's vertices and where the scene puts them; its
fragment stage paints the surface, with textures and a class of its own:

    from pyspirv import *
    from kivy_vk_3d_shaders import Placement, Surface, place, lit


    class Look:
        gain: float4


    def vertex(position: float3, normal: float3, texcoord: float2,
               color: float4, placement: Placement) -> Surface:
        return place(position, normal, texcoord, color, placement)


    def fragment(s: Surface, albedo: Texture, look: Look) -> float4:
        return float4(albedo(s.uv).rgb * s.color.rgb * look.gain.rgb * lit(s),
                      s.color.a)

    # In the app:
    material = Material('look.spv', input=Look(...), textures={'albedo': wood})
    # or, while trying things out, the source itself (needs pyspirv):
    material = Material('look.py', input=Look(...), textures={'albedo': wood})

`place()` is the library's: what a vertex stage usually does. A material
that wants something else of its vertices writes its own.

## What PySpirv gives, since 0.0.2

Asked for in [PySpirv #4](https://github.com/NucleantUI/PySpirv/issues/4),
as a request for its SPIR-V output in Vulkan's terms:

- **Vertex attributes.** A parameter of `vertex` that is nothing else is
  read from the vertex buffer, at locations 0, 1, 2… in the order of the
  parameters, with its name kept in the module. Stride, offset and format
  are the host's.
- **Several class inputs**, each a buffer of its own. The first is at
  binding 3; each further one comes after everything else the shader
  binds, its textures included, the vertex stage's first. Which binding a
  further class has therefore moves when a texture is added.
- **`discard()`** and the derivatives in the fragment stage.
- **Mipmaps**: `a(p, dx, dy)` and `a(p, lod)`. `textured` and `unlit`
  read their textures by the derivatives of `uv`, and `load()` makes a
  model's textures with mipmaps where kivy-vk hands them to a shader as
  they are: at sizes that are powers of two.

Two modules of PySpirv still cannot share a pipeline, since both put their
first class at binding 3. So the vertex stage is not a module of the
library's that is paired with every material: it is a function of the
library's, `place()`, that each material's own `vertex` calls.

## What the scene tells a shader, and what a vertex is

The scene writes one class at every draw, `Placement` of
`kivy_vk_3d_shaders/surface.py`, 240 bytes in std430:

| Field | What |
|---|---|
| `view_projection` | The world into clip space, y up and depth 0 to 1. PySpirv's vertex stage turns y over for Vulkan itself, so the scene hands it the camera's matrix with y turned back |
| `model` | The mesh into the world |
| `normal` | The same for normals |
| `color` | The material's colour |
| `light` | xyz: towards the light. w: the light there is without it |
| `eye` | Where the camera is |

`scene.pxd` has the same structure. A material is refused when its
shader's `Placement` is not 240 bytes.

Of a vertex a shader may take `position`, `normal`, `texcoord` and
`color`, by those names: `Material` reads the names and locations out of
the module and tells kivy-vk where in the 36-byte vertex of 01 each is.
A shader that takes only `position` is fed only that.

## Telling the buffers apart

kivy-vk reflects a module's buffers by the names of their variables,
`uInput` and `uInput_<Class>`, and by their bindings. Neither says for
certain which is the scene's: the binding depends on what else the shader
takes. PySpirv says it in the module: the structure inside each buffer has
the class's name, with the module that defines it in front when it was
imported, however it was imported. `_spirv.class_inputs()` reads that, so
`Material` looks for `kivy_vk_3d_shaders.surface.Placement`:

- that buffer is bound to the bytes the scene writes at every draw;
- the first other class is the material's `input`;
- further ones are given with `material.shader.set_block()`.

A class of a material's own that happens to be called `Placement` has
another name in the module, and is not taken for the scene's.

## The contract between the two stages

There is none to keep any more: both stages are in one module, and PySpirv
puts what `vertex` returns where `fragment` reads it. `Surface` is the
class `place()` returns, and what `lit()` and `toward_eye()` take:

    class Surface:
        position: float4
        uv: float2        # the model's texture coordinate, y up as PySpirv has it
        normal: float3    # in the world; normalize() it
        world: float3     # where the surface is, in the world
        color: float4     # the vertex's colour times the material's
        light: float4     # xyz: towards the light; w: the light there is without it
        eye: float3       # where the camera is

`light` and `eye` are the same for every vertex. They still travel with
the surface, so that a fragment stage calls `lit(s)` and does not have to
take the placement as well.

## Bindings

All in set 0, and all PySpirv's.

| Binding | What | Who writes it |
|---|---|---|
| 1 | `Uniforms`: `timeInfo`, `res`, `mouseInfo` | kivy-vk, as for any PySpirv shader |
| 3 | The first class: `Placement`, when `vertex` takes it first | the scene, at every draw |
| 4… | `uTex_<name>`: the `Texture` parameters | the material's textures |
| after those | The other classes: the material's own | the material's `input` |

## Textures and which way up

- Everything is compiled with `textures-top-down = true`, as zelda-vk is:
  kivy-vk hands every texture over top row first.
- PySpirv's `uv` then has (0, 0) at the bottom left of the picture. glTF
  has it at the top left. `place()` turns it over once
  (`uv = (u, 1 − v)`), so that `albedo(s.uv)` is right for a model's own
  image and for a picture Skia drew.
- A model's sampler says how its image wraps (repeat, by default) and
  filters. That is set on the Kivy texture, which kivy-vk follows.

## What comes with the library

| Shader | What it paints |
|---|---|
| `textured` | The texture `albedo` times the colour, lit by the one light. What a loaded model gets |
| `unlit` | The colour times the texture, no light |

Both add what the surface gives off by itself (their input's `emissive`
times the texture `emissive`), and both throw away what is under an alpha
cutoff. Their input is packed by `kivy_vk_3d.Look`.

And in the package `kivy_vk_3d_shaders`, for materials to import:
`Placement`, `Surface`, `place()`, `lit(s)` (how much light reaches the
surface, 0 to 1) and `toward_eye(s)` (the normal, on the side that is
seen).

It is a package of its own, beside `kivy_vk_3d` and not inside it:
PySpirv compiles the `__init__.py` of every package above a module it
imports, and `kivy_vk_3d/__init__.py` is ordinary Python.

A material with no texture given gets a white pixel for it, so `textured`
serves coloured models too.

## What to watch

- **A misspelled input is an attribute.** PySpirv takes any parameter of
  `vertex` it does not know for one. `Material` refuses a name a vertex
  here does not have, and says so.
- **Points have no size.** A PySpirv vertex stage cannot write the size of
  a point. MoltenVK supplies 1; on other drivers it is not defined. To
  ask of PySpirv when points matter somewhere else than on a Mac.
- **A program for each material.** Two materials from one `.spv` are two
  `VkShader`s, each compiling its own pipelines. A model with many
  materials takes a moment the first time it is drawn. Sharing a program
  needs kivy-vk to take a shader's values per draw; later.
- **The `.spv` files are build products kept in the source tree.** A test
  compiles the sources again and compares, where PySpirv is installed, so
  that a stale one does not go unnoticed.
- **Mipmaps only for whole textures at power-of-two sizes.** kivy-vk
  hands a shader a texture as it is stored only when it is stored as the
  picture it is, all of it. Anything else (a size that is not a power of
  two with mipmaps, `Texture.create()` with `blit_buffer()`, an `Fbo`'s) is
  copied into an image with one level. Written down first as "kivy-vk's
  textures have one level", which was never tried and was wrong. In
  [kivy-vk #1](https://github.com/NucleantUI/kivy-vk/issues/1).

## Status

Done twice, both on 2026-12-28.

**First, with PySpirv 0.0.1**, which had no vertex attributes and one
class per shader: the vertex stage was the library's own in Vulkan GLSL
(`shaders/mesh.vert`, compiled by `glslangValidator`), paired with the
`fragment_main` of each material; a material's `vertex` only stood in, to
declare the varyings; `MASK` was blended with a hard edge, and what was
cut out still hid what was drawn behind it later. That is the first
commit.

**Then, with PySpirv 0.0.2**, as described above. `mesh.vert`,
`glslangValidator` and the check of one stage against the other are gone.
What changed in the library:

- `kivy_vk_3d_shaders`: `Placement` and `place()` are new, `unplaced()`
  is gone; `textured` and `unlit` have a real `vertex` and `discard()`.
- `Material` takes the module whole; reads its attributes and its classes;
  refuses a shader whose `vertex` takes no `position`, takes what a vertex
  does not have, or does not take the scene's `Placement`, each with what
  to do about it.
- `load()` no longer blends a `MASK` material.
- The scene hands the vertex stage y up.

Everything drawn before is drawn the same: the 56 tests that draw scenes,
models and pictures passed unchanged against the new vertex stage. With
the shader tests rewritten and tests added for a material that places its
vertices itself, for a cut-out that hides nothing, and for points and
lines, there were 66. Mipmaps came the same day, with two tests more: 68.

Where things are: `src/kivy_vk_3d_shaders/`; `src/kivy_vk_3d/compile.py`
and `_spirv.py`; the two `.spv` files in `src/kivy_vk_3d/shaders/`;
`tools/build_shaders.py`; `Material` in `scene.pyx`;
`tests/test_shaders.py`.
