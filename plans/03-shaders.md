# 03 — Shaders: the library's vertex stage, PySpirv materials

Done: see "Status" at the end. Overview: `00-overview.md`.

## Goal

A material is a PySpirv fragment stage. It gets everything about the
surface it paints by name, takes textures and a class input of its own,
and never deals with vertices:

    from pyspirv import *
    from kivy_vk_3d_shaders import Surface, unplaced, lit


    class Look:
        gain: float4


    def vertex(vertex_index: int, instance_index: int) -> Surface:
        return unplaced()       # stands in: the library places the vertices


    def fragment(s: Surface, albedo: Texture, look: Look) -> float4:
        return float4(albedo(s.uv).rgb * s.color.rgb * look.gain.rgb * lit(s),
                      s.color.a)

    # In the app:
    material = Material('look.spv', input=Look(...), textures={'albedo': wood})
    # or, while trying things out, the source itself (needs pyspirv):
    material = Material('look.py', input=Look(...), textures={'albedo': wood})

## Why the vertex stage is not PySpirv

PySpirv's graphics target has no vertex buffers when it writes SPIR-V: the
vertex stage reads `vertex_index`, `instance_index` and one input. A mesh
from a file is a vertex buffer. Filed, with the two ways round it and why
neither is good:
[PySpirv #4](https://github.com/NucleantUI/PySpirv/issues/4). The request
is for the SPIR-V output and is stated in Vulkan's terms (an `Input` with
a `Location` and a name for each attribute); what PySpirv's other formats
can or cannot do with it does not shape it.

So for now:

- **One vertex stage for every mesh, the library's own**, in Vulkan GLSL:
  `shaders/mesh.vert`, compiled to `mesh.vert.spv` by `glslangValidator`
  and kept in the package. It reads the standard vertex of 01 and one
  uniform block, places the vertex, and hands the surface on.
- **A material's module is compiled by PySpirv with `target = "graphics"`**,
  and only its `fragment_main` is used:
  `VkShader(mesh_vert_spv, (material_spv, 'fragment_main'))`. kivy-vk takes
  the stages of a shader from several modules already.

When PySpirv has attributes, `mesh.vert` becomes a PySpirv `vertex` that
anyone can replace, and nothing else here changes: kivy-vk binds by name.

## The contract between the two stages

A varying's location is its place in the class the vertex stage returns,
whichever fields the fragment stage takes. So the class is the contract,
and it lives in one PySpirv module that every material imports:

    class Surface:
        position: float4
        uv: float2        # the model's texture coordinate, y up as PySpirv has it
        normal: float3    # in the world; normalize() it
        world: float3     # where the surface is, in the world
        color: float4     # the vertex's colour times the material's
        light: float4     # xyz: towards the light; w: the light there is without it
        eye: float3       # where the camera is

`mesh.vert` writes the same fields at the same locations (0 to 5). A test
compares the two, so that changing one without the other fails.

`light` and `eye` are the same for every vertex. They travel as varyings
because a PySpirv shader has one input block, and that one belongs to the
material's author.

## Bindings

All in set 0. PySpirv's numbers are fixed; the library takes the free one.

| Binding | What | Who writes it |
|---|---|---|
| 0 | `Placement`: view-projection, model, normal matrix, colour, light, eye | the scene, at every draw |
| 1 | `Uniforms`: `timeInfo`, `res`, `mouseInfo` | kivy-vk, as for any PySpirv shader |
| 3 | `uInput`: the material's class input | the material's `ShaderInput` |
| 4… | `uTex_<name>`: the `Texture` parameters | the material's textures |

## Textures and which way up

- Everything is compiled with `textures-top-down = true`, as zelda-vk is:
  kivy-vk hands every texture over top row first.
- PySpirv's `uv` then has (0, 0) at the bottom left of the picture. glTF
  has it at the top left. `mesh.vert` turns it over once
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
times the texture `emissive`), and both take an alpha cutoff. Their input
is packed by `kivy_vk_3d.Look`.

And in the package `kivy_vk_3d_shaders`, for materials to import:
`Surface`, `unplaced()`, `lit(s)` (how much light reaches the surface, 0
to 1) and `toward_eye(s)` (the normal, on the side that is seen).

It is a package of its own, beside `kivy_vk_3d` and not inside it:
PySpirv compiles the `__init__.py` of every package above a module it
imports, and `kivy_vk_3d/__init__.py` is ordinary Python.

A material with no texture given gets a white pixel for it, so `textured`
serves coloured models too.

## Checked already

All on 2026-12-28, with pyspirv 0.0.1 and the kivy-vk beside this folder:

- A vertex attribute as a `vertex` parameter is refused, and a list input
  beside a class input is refused. (The messages are in the issue.)
- Varyings keep the locations of their class's field order when
  `fragment` takes only some of them.
- A PySpirv module imports `Surface`, `unplaced` and `lit` from another
  module under a dotted name, and `fragment(s: Surface, …)` takes the
  class whole.
- A GLSL vertex stage with three attributes and a uniform block at binding
  0, with a PySpirv `fragment_main` that takes a texture and a class input,
  links into one `VkShader` and draws the right pixels. kivy-vk reflects
  all five resources and picks `uInput` as the input block.

## What to watch

- **`discard()` is refused in the graphics target.** glTF's `MASK` alpha
  mode cannot be done properly. Such a material is blended, and the
  shader makes its alpha 0 under the cutoff and 1 over it. What is cut
  out still writes its depth, so something drawn behind it later does not
  show through the holes. In the issue.
- **Textures are sampled at LOD 0.** No mipmaps reach the picture, so a
  detailed texture far away shimmers. In the issue as well.
- **A program for each material.** Two materials from one `.spv` are two
  `VkShader`s, each compiling its own pipelines. A model with many
  materials takes a moment the first time it is drawn. Sharing a program
  needs kivy-vk to take a shader's values per draw; later.
- **The `.spv` files are build products kept in the source tree.** A test
  compiles the sources again and compares, where PySpirv is installed, so
  that a stale one does not go unnoticed.
- **A material's `vertex` must return `Surface`.** One that returns
  another class has other locations. The material checks the fragment
  stage's inputs against `mesh.vert`'s outputs when it is made and says
  what does not match.

## Steps

1. `shaders/mesh.vert`; `kivy_vk_3d_shaders/surface.py`, `textured.py`,
   `unlit.py`.
2. `tools/build_shaders.py`: glslangValidator for the vertex stage,
   PySpirv's compiler for the rest, into `src/kivy_vk_3d/shaders/*.spv`.
3. The `pyspirv.modules` entry point, so that an app's shaders can import
   `kivy_vk_3d_shaders` when the library is installed.
4. `Material`: the shader pair, the check of the varyings, the placement
   block, colour, blending, culling.

## Status

Done, 2026-12-28. `src/kivy_vk_3d/shaders/mesh.vert` and the three `.spv`
files; `src/kivy_vk_3d_shaders/`; `src/kivy_vk_3d/compile.py` and
`_spirv.py`; `tools/build_shaders.py`; `Material` in `scene.pyx`;
`tests/test_shaders.py`, 9 tests. All three modules pass `spirv-val`.

Different from the plan, or added:

- The PySpirv modules moved out of `kivy_vk_3d` into `kivy_vk_3d_shaders`
  (see above).
- `Material` also takes a `.py` source and compiles it on the spot, where
  pyspirv is installed. `kivy_vk_3d.compile` has `compile_material()` for
  that and `compile_picture()` for the pictures of 04.
- The shaders that come with the library have an emissive texture and an
  alpha cutoff, which the sample models needed (a helmet whose emissive
  factor is 1 with a texture that says where; a model that tests `MASK`).
- `mesh.vert` reads four attributes (position, normal, texture coordinate,
  colour), and `Surface` has `toward_eye`, so that the back of a
  double-sided surface is lit as a front.

Next, when PySpirv has it released. The state on 2026-12-28, as the
PySpirv side reported it and as its repository shows (pull request 5
merged, 6 open, the latest release still 0.0.1), so nothing here uses it
yet:

- **Vertex attributes** (merged): any `vertex` parameter that is not
  something else is an attribute, at locations 0, 1, 2... in parameter
  order, with its name kept. Rate, stride, offset and format are the
  host's. `discard()` and derivatives work in the fragment stage.
- **Several class inputs per shader** (open): the first class stays at
  binding 3; each further one goes above everything else the shader binds,
  textures included, the vertex stage's classes first (for instance
  `Placement` 3, `albedo` 4, `Look` 5). The binding of a further class
  moves when a texture is added, so it is found by reflection: the struct
  in each buffer has the class's name. They are std430 read-only storage
  buffers, not uniform blocks.
- **Two PySpirv modules still cannot share a pipeline**: both start at
  binding 3. Both stages have to be in one module.
- Mipmapped sampling is not done yet.

What follows for this library:

- `MASK` can discard, and stop writing depth for what is cut out.
- `mesh.vert` can become PySpirv, with both stages in the material's
  module: its `vertex` takes the four attributes and the scene's
  `Placement`, and returns what a function of `kivy_vk_3d_shaders` makes
  of them. That shape was tried with PySpirv 0.0.1 (a function of another
  module that takes the class input and builds the varyings compiles).
  A material then also may place its vertices itself.

      from kivy_vk_3d_shaders import Placement, Surface, place, lit

      def vertex(position: float3, normal: float3, texcoord: float2,
                 color: float4, placement: Placement) -> Surface:
          return place(position, normal, texcoord, color, placement)

- `Material` has to tell the scene's block from the material's own by
  name, and give kivy-vk the other one as the input block, since which
  binding it has is not fixed. The name to look for has the module in
  front: a class that a shader imports is named
  `<module that defines it>.<Class>` in the SPIR-V, however it was
  imported, so the library's is `kivy_vk_3d_shaders.surface.Placement`
  if that is where it is defined (as `Surface` is
  `kivy_vk_3d_shaders.surface.Surface` in today's `.spv` files). Only a
  class defined in the shader itself has its bare name. That also keeps
  a material's own class called `Placement` from being taken for it.
- The PySpirv side compiled this shape on its branch for several classes
  (both classes and the vertex helper imported, four attributes, a
  material class, one texture): valid, with `Placement` at binding 3, the
  texture at 4 and the material's class at 5.
- `Placement` becomes a storage buffer in std430. Its fields are matrices
  and `float4`s, which are laid out the same as in the uniform block it is
  today.
- A material compiled the old way (a `vertex` that only stands in) has no
  attributes in its vertex stage: that tells the two kinds apart, and it
  can keep being paired with `mesh.vert`.
