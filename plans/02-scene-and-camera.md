# 02 — Scene and camera

Done: see "Status" at the end. Overview: `00-overview.md`.

## Goal

Place models in a 3D world and look at them through a camera, in a canvas
of Kivy's.

    import kivy_vk
    from kivy_vk_3d import Scene3D, load

    scene = Scene3D(rect=(0, 0, 800, 600))
    widget.canvas.add(scene)

    duck = load('duck.glb')                    # once
    a = scene.place(duck, position=(0, 0, 0))  # any number of times
    b = scene.place(duck, position=(3, 0, 0), scale=2.)
    b.rotation = (0, 45, 0)                    # degrees round x, y, z

    scene.camera.position = (0, 2, 6)
    scene.camera.look_at((0, 0.5, 0))

And a widget that does the wiring, with the pointer moving the camera:

    from kivy_vk_3d import View3D

    view = View3D()          # a Widget: its scene follows its pos and size
    view.scene.place(duck)

## The pieces

| Class | What it is |
|---|---|
| `Scene3D(VkCanvas)` | The canvas. Has the root node, the camera and the light. Draws every visible part of every node into its image, with one depth buffer |
| `Node` | A place in the world: position, rotation, scale, children, and the parts drawn there. Setting any of them has the scene drawn again |
| `Geometry` | Vertex bytes in the standard vertex of 01, index bytes (16 or 32 bits), the topology, the bounds. Held, not copied, and not changed afterwards. Made by the loader, from buffers, from numbers (`Geometry.from_arrays()`), or by `Geometry.box()`, `.plane()`, `.sphere()` |
| `Material` | How a surface is painted: a shader, its input, its textures, a colour, blending, culling. See 03 |
| `Look` | The input of the shaders that come with the library: what a surface gives off by itself, and an alpha cutoff |
| `Model` | What `load()` returns: geometries, materials, textures and the tree of nodes of a file. `scene.place(model)` copies the tree; the geometries and materials are shared |
| `Camera` | Where the eye is, where it looks, the field of view, near and far. Perspective, or orthographic |
| `OrbitControl` | Turns pointer events into camera movement round a point |
| `View3D(Widget)` | A widget with a scene and an orbit control |

## Conventions

- The world is glTF's: right-handed, +Y up, a camera looks along its −Z.
  One unit is a metre if the model says so; nothing depends on it.
- Rotations are quaternions inside. `rotation` takes and gives degrees
  round x, y and z (applied in that order: x, then y, then z);
  `quaternion` is there for whoever has one.
- Front faces are counter-clockwise, as glTF has them. Back faces are
  culled unless the material is double sided.
- The camera makes clip space as Vulkan has it (y down, depth 0 to 1). No
  one outside the camera has to know.

## How a frame is drawn

`Scene3D` overrides `draw_content()` of `VkCanvas`. kivy-vk has already
cleared the image and its depth buffer and made it current.

1. World matrices of the nodes that moved, and of what is under them.
2. The camera's view and projection, for the image's width and height.
3. The visible parts, in two lists: opaque ones, then blended ones from the
   back to the front.
4. For each part: the placement (matrices, colour, light, eye) is written
   into the block the vertex stage reads, the material's shader fills in
   its own bindings (`VkShader.fill`: input, textures, time, resolution),
   and one `draw` goes to kivy-vk with the geometry's bytes.

The scene is drawn again only when it was told something changed. Nodes,
the camera and materials tell it themselves when one of their values is
set. A still scene costs one blit a frame.

## Checked already

- A draw with vertex attributes, indices, a uniform block, a storage block,
  a texture and the depth test, through kivy-vk as it is, into a
  `VkRenderContext`: a quad at depth 0.2 drawn first stays in front of one
  at depth 0.5 drawn after it. 2026-12-28.
- What the canvas needs is in kivy-vk's `.pxd` files: `VkCanvas._px`,
  `_content`, `draw_content()`, `_shader_changed()`; `VkShader._program`,
  `_bindings`, `fill()`; `ShaderBuffer._data`.

## What to watch

- **Winding after the flip.** The projection turns y over for Vulkan, which
  turns triangles over with it. Which front face of kivy-vk's draw call
  then means glTF's counter-clockwise was settled by a test with a
  triangle, not by reasoning: it is `front_face = 0`, and the first guess
  was the other one. A node that is mirrored (a negative scale) turns it
  over again.
- **A block is copied at the draw.** kivy-vk copies a block's bytes into
  the arena when the draw is recorded, so one placement buffer per material
  can be rewritten between draws. The test that two nodes with one
  material land in two places guards this.
- **`VkShader.set_texture()` and `.input` flag the canvas.** They must not
  be called while drawing, or every frame asks for the next. Per-draw
  values go into bytes that are already bound.
- **Depth precision.** `near` too small wastes it. Default 0.1 and 1000,
  and both can be set.
- **No anti-aliasing.** kivy-vk's images have one sample. Edges are
  jagged. A post shader (FXAA) or drawing at twice the size are the ways
  out, later.
- **Pointer events on phones.** Orbit with one finger, zoom with two. The
  scroll wheel and the right button are for the desktop.

## Steps

1. `Camera`: the matrices, tested as numbers against known values.
2. `Geometry` with `box()`, and `Material` with the unlit shader of 03.
3. `Scene3D` drawing one box; the winding test; the depth test with two
   boxes.
4. `Node`: the tree, transforms, parts; `scene.place()`.
5. Blended parts, sorted.
6. `OrbitControl` and `View3D`.
7. `load()`: a `Model` from `gltf.load()`, its images through Kivy's
   `CoreImage` into textures with the sampler's wrapping and filters.

## Status

Done, 2026-12-28. `src/kivy_vk_3d/scene.pyx`, `scene.pxd`, `scene.pyi`,
`model.py`, `controls.py`, `view.py` and their `.pyi`; `tests/test_scene.py`
(31 tests), `test_model.py` (10), `test_view.py` (2, one of them reads what
the window hands to the display).

Different from the plan, or added:

- `Geometry` has no layout of its own: every geometry is the standard
  vertex, so one vertex stage draws them all. It does not copy what it is
  given and cannot be changed.
- `Camera.frame(bounds)` and `Scene3D.frame()` move the camera so that
  something is all in the picture, also in one that is taller than wide.
- `OrbitControl` starts each touch from where the camera is, so a camera
  that was moved by other means in between is not put back.
- `load()` decodes only the images a material paints with (colour,
  emissive, and since 2026-12-29 the normal map). The other maps of a file
  stay bytes.
- A world matrix is worked out again only for nodes that moved, by a
  counter on each node and not by walking the tree at every frame.
