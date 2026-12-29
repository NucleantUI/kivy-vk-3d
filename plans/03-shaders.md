# 03 — Shaders: materials in PySpirv

Done, and done over once: see "Status" at the end. Overview:
`00-overview.md`.

## Goal

A material is a PySpirv module with both stages of a shader. Its vertex
stage reads the mesh's vertices and where the scene puts them, and is the
library's unless the material writes its own; its fragment stage paints
the surface, with textures and a class of its own:

    from pyspirv import *
    from kivy_vk_3d.shaders import Surface, vertex, lit


    class Look:
        gain: float4


    def fragment(s: Surface, albedo: Texture, look: Look) -> float4:
        return float4(albedo(s.uv).rgb * s.color.rgb * look.gain.rgb * lit(s),
                      s.color.a)

    # In the app:
    material = Material('look.spv', input=Look(...), textures={'albedo': wood})
    # or, while trying things out, the source itself (needs pyspirv):
    material = Material('look.py', input=Look(...), textures={'albedo': wood})

`vertex` is the library's: what a vertex stage usually does. A material
that wants something else of its vertices writes its own, and calls the
library's `place()` where that helps.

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
library's that is paired with every material: it is compiled into each
material's module. Until 0.0.3 a material had to write a `vertex` that
called the library's `place()`; now it imports the library's `vertex`.

## What PySpirv gives, since 0.0.3

Asked for in [PySpirv #8](https://github.com/NucleantUI/PySpirv/issues/8)
and [#9](https://github.com/NucleantUI/PySpirv/issues/9), and all of it
in use:

- **A stage imported from a module**: `from kivy_vk_3d.shaders import
  vertex`.
- **Shader modules inside a Python package.** The modules are
  `kivy_vk_3d/shaders/`, beside the compiled files, and no longer a second
  top-level package.
- **Compiling from Python**: `pyspirv_builder.compile()` and
  `compile_source()`, `CompileError`, `python -m pyspirv_builder`, and the
  extra `pyspirv[compiler]`. `compile.py` uses nothing private any more.
- **The size of a point**: `point_size` in what `vertex` returns.
- **The depth of a fragment**: a `fragment` that returns a class with the
  colour and `depth_greater`.
- **Functions as arguments**: the walk into heights that a material works
  out is the library's, `sunk_in()`.
- **Default values and keyword arguments**, and **a texture with the name
  of a vertex attribute**: the normal map is `normal`.
- **Cube maps**, for PBR, which is not started.

## What the scene tells a shader, and what a vertex is

The scene writes one class at every draw, `Placement` of
`kivy_vk_3d/shaders/surface.py`, 240 bytes in std430:

| Field | What |
|---|---|
| `view_projection` | The world into clip space, y up and depth 0 to 1. PySpirv's vertex stage turns y over for Vulkan itself, so the scene hands it the camera's matrix with y turned back |
| `model` | The mesh into the world |
| `normal` | The same for normals |
| `color` | The material's colour |
| `light` | xyz: towards the light. w: the light there is without it |
| `eye` | xyz: where the camera is. w: how many pixels wide the material draws a point |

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
`Material` looks for `kivy_vk_3d.shaders.surface.Placement`:

- that buffer is bound to the bytes the scene writes at every draw;
- the first other class is the material's `input`;
- further ones are given with `material.shader.set_block()`.

A class of a material's own that happens to be called `Placement` has
another name in the module, and is not taken for the scene's.

## The contract between the two stages

There is none to keep any more: both stages are in one module, and PySpirv
puts what `vertex` returns where `fragment` reads it. `Surface` is the
class the library's `vertex` and `place()` return, and what `lit()` and
`toward_eye()` take:

    class Surface:
        position: float4
        point_size: float # how many pixels wide a point is drawn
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
| 3 | The first class: `Placement`, when `vertex` takes it first. A `fragment` that takes it too reads the same buffer | the scene, at every draw |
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
| `textured` | The texture `albedo` times the colour, lit by the one light, with the bumps of the textures `normal` and `height`, and the parallax of `height` where its input asks for it. What a loaded model gets |
| `relief` | The same, and every pixel as deep as it is shown: its fragment stage writes the depth of what the eye's line met in the heights |
| `unlit` | The colour times the texture, no light |

All add what the surface gives off by itself (their input's `emissive`
times the texture `emissive`), and all throw away what is under an alpha
cutoff. Their input is packed by `kivy_vk_3d.Look`. `textured` and
`relief` are one function, `shaded()` of `shaders/look.py`, which returns
the colour and how far under the mesh it was found; `relief` makes a depth
of the second.

`relief` is a material of its own, and `textured` does not write its
depth: a module either writes the depth of every pixel or of none, and
one that does is run for pixels that end up hidden as well (with
`depth_greater` the GPU can still drop what is behind something already
drawn, and no more). A loaded model should not pay that.

And in the package `kivy_vk_3d.shaders`, for materials to import:
`Placement`, `Surface`, `vertex`, `place()`, `lit(s)` (how much light
reaches the surface, 0 to 1) and `toward_eye(s)` (the normal, on the side
that is seen). For bumps: `bumped()`, `mapped()` and `lit_along(s, n)`,
and what they are made of, `height_slope()`, `map_slope()` and
`leaning()`. For parallax: `sunk()` for a picture of heights and
`sunk_in()` for a function of the material's, and what they are made of,
`line_of_sight()`, `line_from()`, `steps_along()` and `met()`. For the
depth of what they find: `Painted` and `depth_under()`.

It is inside `kivy_vk_3d`, and declared under the `pyspirv.modules` entry
point as `kivy_vk_3d = "kivy_vk_3d.shaders"`: PySpirv begins there, and
does not read `kivy_vk_3d/__init__.py` above it, which is ordinary Python.

A material with no texture given gets a white pixel for it, so `textured`
serves coloured models too.

## What to watch

- **A misspelled input is an attribute.** PySpirv takes any parameter of
  `vertex` it does not know for one. `Material` refuses a name a vertex
  here does not have, and says so.
- **A point wider than one pixel needs `largePoints`.** The vertex stage
  writes the size (`Material.point_size`), and MoltenVK draws it. Vulkan
  supports only 1 unless the device's `largePoints` feature is on, and
  kivy-vk creates its device with no features:
  [kivy-vk #1](https://github.com/NucleantUI/kivy-vk/issues/1), item 13.
- **Nothing else belongs right under a relief.** A surface of `relief` is
  as deep as its heights, so the top of a box that lies just under its
  mesh shows in its hollows. `examples/bumps/parallax.py` builds its slab
  without a top for that.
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

**Bumps, 2026-12-29.** A surface is lit as if it leaned; nothing is moved.

- Which way a surface leans is a slope: an arrow in the world, in the
  surface, towards where it rises, as long as it rises steeply. A height
  gives one (`height_slope()`, from how much higher the surface is one
  pixel on), a normal map gives one (`map_slope()`), they add up, and
  `leaning()` makes the normal of their sum.
- No tangents. Both are worked out in the fragment stage from how the
  surface's place and its uv change from one pixel to the next (`dfdx`,
  `dfdy`), with the sign of the area the two changes span, so that it
  holds for a mirrored node, for the back of a sheet, and whichever way
  the screen counts its rows. The vertex stays 36 bytes; a file's tangents
  are still not read.
- A height is in the units of the world, not of the mesh or of the
  picture: a node made twice as large has bumps half as steep. That is
  what makes one function serve a picture and a height worked out in a
  shader, which has no uv to be measured in.
- `textured` got the textures `normals` and `height`, and `Look` their
  strengths (`bump`, `height`). The material tells the `Look` which of
  the two it has, as it does for `blended`, so a material without them
  takes the path it took before and paints what it painted before.
- `load()` sets a file's normal map and its scale. `gltf.Material` got
  `normal_scale`.
- The texture is called `normals`, not `normal`: PySpirv refuses a
  texture with the name of a vertex attribute in the same module. Added to
  [PySpirv #8](https://github.com/NucleantUI/PySpirv/issues/8).
- A picture of heights has 8 bits. A slope of 16 steps over 256 pixels,
  made high, is lit in stripes: flat where the picture has one value, dark
  where it goes to the next. A canvas of kivy-vk's is RGBA8, which
  [kivy-vk #1](https://github.com/NucleantUI/kivy-vk/issues/1) has as its
  item 9.
- Three tests more, 71: a normal map on a plane (right, top, half of it,
  turned, mirrored, from behind, taken away), a height map (rising, half
  as high, a wider plane, further away, turned, under a normal map that
  undoes it), and a file with a normal map and its scale.
- `examples/bumps`: `plate.py`, one rectangle whose heights Skia draws,
  lit from where the pointer is; `main.py`, a medal Skia strikes again
  every second, a pond a PySpirv picture ripples, a wall of bricks a
  PySpirv material works out without a picture, and the damaged helmet
  with its file's normal map.

**Parallax mapping, 2026-12-29.** The same picture of heights,
with what stands out hiding what is behind it. Still nothing is moved.

- For every pixel the eye's line is followed from where it meets the mesh
  down into the heights (`sunk()`), in steps of equal depth, until it is
  under the surface. What is shown is between the last two steps, where a
  straight line between the two heights is met (parallax occlusion
  mapping). Every texture of the material is read there.
- The top of the heights is the mesh, and how deep the rest goes is
  `Look.height`, in the units of the world: one number for the light and
  for the depth, so the two agree.
- No tangents here either. How far the uv goes for a unit of depth along
  a line (`line_from()`) comes from the same changes from pixel to pixel
  as the slopes, with the same signed area: it holds for a mirrored node
  and for the back of a sheet.
- A line that skims the surface would go on for ever. None is taken to be
  flatter than 1 down for 5 along, which flattens the depth of what is
  seen nearly from the side instead of tearing it.
- `Look.parallax` is the most steps. The walk takes two for every pixel
  the line crosses on the screen (`steps_along()`), so what is far away
  or looked at straight on takes few. 0 is the path the material took
  before.
- A surface with depth keeps the mesh's own depth and outline. PySpirv
  cannot write the depth of a fragment:
  [PySpirv #9](https://github.com/NucleantUI/PySpirv/issues/9). kivy-vk
  draws a module that does write it, and the depth written is the one
  that counts: tried with the lines added by hand to a module's assembly.
- `sunk()` takes a picture. A material with heights of its own writes
  the walk again, as `examples/bumps/bricks.py` does: PySpirv hands no
  function to a function
  ([PySpirv #8](https://github.com/NucleantUI/PySpirv/issues/8), item 8).
- kivy-vk reads a texture that it copies, and a canvas, smoothed and
  clamped to its edges, with one level
  ([kivy-vk #1](https://github.com/NucleantUI/kivy-vk/issues/1), items 11
  and 12). The tests' pictures with sharp edges are stored top row first
  (`flip_vertical()`), which kivy-vk hands over as they are.
- Two tests more, 73: a plane that is all low, seen at a slant (the shift,
  to both sides, half as deep, a wider plane, mirrored, from behind, up
  and down, white as the low side, no steps, no heights), and a step that
  the eye's line meets before it is all the way down.
- `examples/bumps/parallax.py`: one rectangle, a pavement whose colours and
  heights Skia draws, shown flat, with bumps and with depth. `main.py`
  got a "Parallax" button for its medal, its pond and its wall.

**With PySpirv 0.0.3, 2026-12-29.** Everything asked of PySpirv in #8 and
#9 came with it, and every way round is gone.

- The modules moved from `src/kivy_vk_3d_shaders/` into
  `src/kivy_vk_3d/shaders/`, beside the compiled files. A material imports
  `kivy_vk_3d.shaders`.
- A material imports the library's `vertex`. The shipped ones, the
  examples and the README's no longer write one.
- `compile.py` calls `pyspirv_builder.compile_source()`. It hands over
  the library's own modules, so that a shader is compiled against the
  library that draws it; PySpirv finds the rest. A test compiles a
  material with PySpirv alone, by its function and by its command line,
  and gets the same bytes: the entry point is right.
- `Surface.point_size`, from `Placement.eye.w`, from
  `Material.point_size`. Measured: 9, 5, 3 and 1 pixels.
- `relief`, `Painted` and `depth_under()`. A pixel with nothing under the
  mesh gets the mesh's own depth (`s.position.z` in the fragment stage,
  which is the fragment's), so `relief` without parallax hides exactly
  what `textured` hides. The depth of what was found is that of the place
  on the eye's line that lies as far under the mesh as the walk says,
  through the scene's `view_projection`, which the fragment stage takes
  as the same `Placement`. Never nearer than the mesh: `depth_greater`.
- `sunk_in()` for heights a material works out. `examples/bumps/bricks.py`
  no longer has a walk of its own. Its heights depend on its input, which
  a function handed over cannot read: `fragment` puts it in a module
  variable first. In
  [PySpirv #15](https://github.com/NucleantUI/PySpirv/issues/15), with a
  wrong file name in an error message that turned up beside it.
- The normal map is the texture `normal`. `sunk()`, `sunk_in()`,
  `steps_along()`, `map_slope()` and `mapped()` have default values.
- Five tests more, 78: a point as wide as its material says; a relief
  that is as deep as it shows, drawn before and after what lies in it;
  heights from a function, with their depth; PySpirv finding the library
  by itself.
- `examples/bumps/parallax.py` got "Relief": a ball that lies on the
  drain's cover, and water that stands in the joints.

Where things are: the modules and the three `.spv` files in
`src/kivy_vk_3d/shaders/`; `src/kivy_vk_3d/compile.py` and `_spirv.py`;
`tools/build_shaders.py`; `Material` in `scene.pyx`;
`tests/test_shaders.py`.
