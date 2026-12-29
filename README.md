# kivy-vk-3d

3D in Kivy, on [kivy-vk](../kivy-vk)'s Vulkan window.

- Loads glTF models (`.glb`, `.gltf`) with [fastgltf](https://github.com/spnda/fastgltf).
- Places them in a scene, any number of times each, with their textures.
- Draws the scene through a camera that can be moved round by touch.
- Takes what Skia, a PySpirv shader or Kivy itself draws as the texture of an object.

The scene is one canvas of kivy-vk's, so the whole 3D picture is an image
like any other in Kivy: widgets go over and under it, a post shader can run
over it, and KivEnt can hold it in a system's canvas. Kivy keeps doing the
menus, the on-screen display and everything 2D.

Status: a first version. Static models, one light, macOS. See [Limits](#limits).

## A scene in an app

```python
import kivy_vk  # first: before anything of Kivy that opens the window

from kivy.app import App
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy_vk_3d import Geometry, Material, View3D, load


class Viewer(App):
    def build(self):
        root = FloatLayout()
        view = View3D(background_color=(.1, .1, .12, 1))
        scene = view.scene

        duck = load('duck.glb')                       # read once
        scene.place(duck, position=(0, 0, 0))         # placed any number of times
        scene.place(duck, position=(2, 0, 0), rotation=(0, 90, 0), scale=.5)

        crate = scene.place(
            Geometry.box(1.), position=(-2, .5, 0),
            material=Material('textured', color=(.8, .5, .2, 1)))
        crate.rotation = (0, 30, 0)                   # degrees round x, y, z

        scene.light_direction = (-.4, -1., -.6)
        scene.camera.position = (3, 2.5, 6)
        scene.camera.look_at((0, .7, 0))

        root.add_widget(view)
        root.add_widget(Label(text='A duck', size_hint=(1, .1)))
        return root


Viewer().run()
```

Drag turns the camera round what it looks at, the wheel or a pinch goes
nearer, the right button or two fingers move it.

That is `examples/duck/main.py`, with a duck that comes with the
repository, as a fox and the damaged helmet do:

```sh
uv run python examples/duck/main.py       # the code above
uv run python examples/gallery/main.py    # the models in examples/models, one at a time
uv run python examples/viewer/main.py     # a room with everything in it
uv run python examples/material/main.py   # a material of one's own, in PySpirv
uv run python examples/many/main.py       # one model placed many times
```

[examples/README.md](examples/README.md) says what each shows, and how to
fetch more models to look at.

Without a widget, `Scene3D(rect=(x, y, width, height))` goes into any canvas
of Kivy's: `widget.canvas.add(scene)`.

## What there is

| | |
|---|---|
| `View3D` | A widget with a scene in it and an orbit control |
| `Scene3D` | The canvas: a root node, a camera, a light. `place()`, `frame()` |
| `Node` | A place in the world: position, rotation, scale, children, what is drawn there |
| `Geometry` | Vertices and indices. `box()`, `plane()`, `sphere()`, `from_arrays()`, or any buffer of 36-byte vertices |
| `Material` | How a surface is painted: a shader, its input, its textures, a colour, blending, sides |
| `Camera` | Position, target, field of view; perspective or orthographic. `look_at()`, `frame()` |
| `OrbitControl` | Touches into camera movement |
| `load()` / `Model` | A glTF file as nodes, geometries, materials and textures |
| `kivy_vk_3d.gltf` | The file itself as buffers, without Kivy: `gltf.load()` |

The world is glTF's: right-handed, +y up, a camera looks along its -z.
Front faces are counter-clockwise. Angles are degrees.

The documentation is in the stubs beside the code (`src/kivy_vk_3d/*.pyi`),
which an editor shows.

## Textures from Skia, from a shader, from Kivy

A material's texture is a `Texture` of Kivy's, or a canvas of kivy-vk's.
Canvases are added to the scene as its pictures: they are drawn before it,
shown nowhere else, and the scene is drawn again when one of them changes.

```python
import skia
from kivy_vk_skia import SkiaPyCanvas


class Sign(SkiaPyCanvas):
    def on_first_draw(self):
        self.canvas.clear(skia.ColorWHITE)
        self.canvas.drawCircle(128, 128, 90, skia.Paint(Color=skia.ColorRED))


sign = Sign(rect=(0, 0, 256, 256))      # its size in pixels; where it is does not matter
scene.add(sign)
board = scene.place(Geometry.plane(2, 2), material=Material(
    'unlit', textures={'albedo': sign}))

# Later: draw on it again, and the object shows it.
sign.canvas.drawCircle(128, 128, 30, skia.Paint(Color=skia.ColorBLUE))
sign.ask_update()
```

A picture that a PySpirv fragment shader makes works the same way:

```python
from kivy_vk.graphics.vk_instructions import VkCanvas

waves = VkCanvas(rect=(0, 0, 256, 256))
waves.add_post_shader('waves.spv', animated=True)
scene.add(waves)
ball.material.set_texture('albedo', waves)
```

What Kivy's own instructions draw goes through an `Fbo`, whose `texture`
the material takes. (Not through a `VkCanvas`: Kivy's instructions are cut
to the window's size there.)

A model's own images are loaded with it.

## A material of one's own, in PySpirv

A material is a PySpirv module with both stages of a shader. Its `vertex`
takes what it needs of a vertex and the scene's `Placement`; `place()` does
what most materials want with them, and hands `fragment` the surface it
paints:

```python
# marble.py
from pyspirv import *
from kivy_vk_3d_shaders import Placement, Surface, place, lit


class Marble:
    vein: float4
    scale: float4


def vertex(position: float3, normal: float3, texcoord: float2, color: float4,
           placement: Placement) -> Surface:
    return place(position, normal, texcoord, color, placement)


def fragment(s: Surface, albedo: Texture, marble: Marble) -> float4:
    base = albedo(s.uv).rgb * s.color.rgb
    veins = 0.5 + 0.5 * sin(s.world.x * marble.scale.x + s.world.y * 3.0)
    return float4(mix(base, marble.vein.rgb, veins * 0.3) * lit(s), 1.0)
```

`Surface` has `uv`, `normal`, `world`, `color`, `light` and `eye`;
`lit(s)` is how much of the scene's light reaches the surface.

A `vertex` may also do something of its own: take only `position`, move
the vertices, return another class. What it is handed of a vertex is
`position`, `normal`, `texcoord` and `color`, by those names; the clip
space it returns has y up, as PySpirv has it.

```python
import struct

marble = Material(
    'marble.spv', textures={'albedo': stone},
    input=struct.pack('<8f', .2, .2, .25, 1., 4., 0., 0., 0.))
```

`input` is the bytes of the shader's own class, or an object that packs
them (kivy-vk's `ShaderInput`).

Compile it when the app is built, with PySpirv's build backend:

```toml
[tool.pyspirv.globals]
textures-top-down = true

[tool.pyspirv.marble]
source = "src/myapp/shaders/marble.py"
output = "src/myapp/shaders/marble.spv"
target = "graphics"
```

While trying things out, `Material('marble.py', ...)` compiles the source
on the spot where `pyspirv` is installed.

Two materials come with the library: `'textured'` (the texture `albedo`
times the colour, lit) and `'unlit'`. They read a texture through its
mipmaps where it has them (`albedo(s.uv, dfdx(s.uv), dfdy(s.uv))`; a plain
`albedo(s.uv)` reads its full size). Both also take a texture `emissive`
and a `Look` as input (what the surface gives off by itself, an alpha
cutoff).

Needs pyspirv 0.0.2 or newer to compile: vertex attributes, several class
inputs and `discard()` came with it.

## Building it

Beside this folder: `../kivy-vk`, and `../kivy-vk-skia` for the Skia example.
On the PATH: a C++20 compiler, and [uv](https://docs.astral.sh/uv/).

```sh
uv run --no-project tools/fetch_dependencies.py    # fastgltf, simdjson, simdutf into deps/
mkdir -p wheelhouse
cp ../kivy-vk/wheelhouse/Kivy-*.whl wheelhouse/    # the Kivy that kivy-vk built
uv sync                                            # builds kivy-vk and this library
uv run pytest
```

The first `uv sync` builds kivy-vk from its sources and takes a few
minutes.

```sh
uv run python examples/viewer/main.py                 # a room, with the helmet in it
uv run python examples/viewer/main.py some/model.glb  # with another model
uv sync --group skia                                  # kivy-vk-skia, for the crate Skia paints
```

The shaders that come with the library are in the source tree compiled
(`src/kivy_vk_3d/shaders/*.spv`). After changing their sources
(`src/kivy_vk_3d_shaders/`):

```sh
uv run tools/build_shaders.py
uv run tools/build_shaders.py --check   # says which are stale
```

## Limits

- Static meshes only: no skins, animations or morph targets.
- Of a model's textures, the colour and the emissive one are used. No
  normal maps, no roughness: the light is one direction and an ambient
  part, not PBR.
- Models compressed with Draco or meshopt, and images as KTX2, are not read.
- No anti-aliasing: edges are jagged.
- A model's texture has mipmaps, so it does not shimmer far away, when it
  is a power of two wide and high and the file does not ask for its full
  size. At other sizes it has none: kivy-vk hands such a texture to a
  shader as a copy with one level. The same goes for a texture made with
  `Texture.create()` and for an `Fbo`'s.
- Points are one pixel on macOS, where MoltenVK supplies the size. On other
  drivers the size of a point is not defined: a PySpirv vertex stage
  cannot write it yet.
- No shadows, no picking, no physics.
- Every mesh is sent to the GPU again each time the scene is drawn. A scene
  is drawn only when something in it changed, and a handful of models turn
  at 60 frames a second, but it is not made for thousands.
- Built and tested on macOS (x86_64, Python 3.13) only.

## How it is made

`plans/` has the plans this was built from, each ending with what was done
and what turned out differently. `plan.md` is where it started.

fastgltf, simdjson and simdutf are compiled into the loader; their licences
(MIT, Apache 2.0 / MIT) are in `deps/` once fetched.
