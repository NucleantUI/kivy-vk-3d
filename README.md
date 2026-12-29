# kivy-vk-3d

3D in Kivy, on [kivy-vk](../kivy-vk)'s Vulkan window.

- Loads glTF models (`.glb`, `.gltf`) with [fastgltf](https://github.com/spnda/fastgltf).
- Places them in a scene, any number of times each, with their textures.
- Draws the scene through a camera that can be moved round by touch.
- Takes what Skia, a PySpirv shader or Kivy itself draws as the texture of an object.
- Lights a flat surface as if it had bumps: by a model's normal map, or by heights drawn in greys.
- Gives those heights parallax (parallax mapping): what stands out hides what is behind it.
- Shows them at their real depth where that is asked for: water stands in the joints of a pavement that is two triangles.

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
uv run python examples/bumps/plate.py     # bumps on one flat rectangle, drawn by Skia
uv run python examples/bumps/parallax.py  # parallax mapping on one flat rectangle: flat, bumps, parallax and relief to compare
uv run python examples/bumps/main.py      # bumps and parallax drawn by Skia and by PySpirv, and the helmet's own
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
| `Material` | How a surface is painted: a shader, its input, its textures, a colour, blending, sides, how wide a point is |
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

A material is a PySpirv module with both stages of a shader. Its vertex
stage is nearly always the library's, which puts the mesh where the scene
has it and hands `fragment` the surface it paints. A material imports it,
and writes how the surface is painted:

```python
# marble.py
from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex, lit


class Marble:
    vein: float4
    scale: float4


def fragment(s: Surface, albedo: Texture, marble: Marble) -> float4:
    base = albedo(s.uv).rgb * s.color.rgb
    veins = 0.5 + 0.5 * sin(s.world.x * marble.scale.x + s.world.y * 3.0)
    return float4(mix(base, marble.vein.rgb, veins * 0.3) * lit(s), 1.0)
```

`Surface` has `uv`, `normal`, `world`, `color`, `light` and `eye`;
`lit(s)` is how much of the scene's light reaches the surface.

A material may write a `vertex` of its own instead: take only `position`,
move the vertices, return another class. What it is handed of a vertex is
`position`, `normal`, `texcoord` and `color`, by those names, and the
scene's `Placement`; `place()` makes the library's `Surface` of them. The
clip space it returns has y up, as PySpirv has it.

```python
import struct

marble = Material(
    'marble.spv', textures={'albedo': stone},
    input=struct.pack('<8f', .2, .2, .25, 1., 4., 0., 0., 0.))
```

`input` is the bytes of the shader's own class, or an object that packs
them (kivy-vk's `ShaderInput`).

Compile it when the app is built. PySpirv finds `kivy_vk_3d.shaders` where
the library is installed:

```sh
pip install "pyspirv[compiler]"
python -m pyspirv_builder marble.py -o marble.spv --target graphics --textures-top-down
```

Or, with PySpirv as the app's build backend, in its `pyproject.toml`:

```toml
[tool.pyspirv.globals]
textures-top-down = true

[tool.pyspirv.marble]
source = "src/myapp/shaders/marble.py"
output = "src/myapp/shaders/marble.spv"
target = "graphics"
```

While trying things out, `Material('marble.py', ...)` compiles the source
on the spot where PySpirv's compiler is installed.

Three materials come with the library: `'textured'` (the texture `albedo`
times the colour, lit), `'unlit'`, and `'relief'`. They read a texture
through its mipmaps where it has them (`albedo(s.uv, dfdx(s.uv),
dfdy(s.uv))`; a plain `albedo(s.uv)` reads its full size). All take a
texture `emissive` and a `Look` as input (what the surface gives off by
itself, an alpha cutoff), and `'textured'` and `'relief'` the two textures
of [bumps](#bumps) and [parallax mapping](#parallax-mapping) for them.
`'relief'` is `'textured'` at the [depth of what it shows](#relief).

A mesh of points (`Geometry.from_arrays(positions, mode='points')`) is
drawn as squares `Material(point_size=...)` pixels wide.

Needs pyspirv 0.0.3 or newer to compile: imported stages, shader modules
inside a Python package, the size of a point, a fragment's depth and
functions as arguments came with it.

## Bumps

A surface with bumps is as flat as its mesh and is lit as if it were not:
dents, seams, letters, ripples, without one more triangle. `'textured'`
takes two textures for it, either or both.

`height` is a picture of heights, white for high. Anything that draws in
greys makes one: an image, an `Fbo`, a Skia canvas, a shader's picture.
The `height` of the material's `Look` is how high white is over black, in
the units of the world.

```python
from kivy_vk_3d import Look


class Heights(SkiaPyCanvas):
    def on_first_draw(self):
        self.canvas.clear(skia.ColorBLACK)                # black is low
        self.canvas.drawCircle(128, 128, 90, skia.Paint(  # white is high: a disc that stands out
            Color=skia.ColorWHITE, AntiAlias=True,
            # A blurred edge is a slope, a sharp one a step.
            MaskFilter=skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 6)))


heights = Heights(rect=(0, 0, 256, 256))
scene.add(heights)
plate = scene.place(Geometry.plane(2, 2), material=Material(
    'textured', color=(.9, .7, .3, 1), input=Look(height=.03),
    textures={'height': heights}))

# Later: higher. 0 is flat.
plate.material.input.height = .06
plate.material.update()
```

The red of the picture is what is read, so the heights are drawn in greys.

That is `examples/bumps/plate.py`, more or less. Drawn again, the bumps
are other bumps: `examples/bumps/main.py` has a medal that Skia strikes
again every second, and a pond that a PySpirv picture ripples.

`normal` is a normal map as glTF has them. `load()` sets it from a file,
so a model that has one shows it, and `Look.bump` is how much of it is
taken. A mesh needs no tangents for either texture.

A material of one's own gets bumps from `kivy_vk_3d.shaders`, also for a
height it works out itself, with no picture at all:

```python
# studs.py
from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex, bumped, lit_along


# How high the surface is at `uv`, in the units of the world.
def height_at(uv: float2) -> float:
    return 0.02 * sin(uv.x * 40.0) * sin(uv.y * 40.0)


def fragment(s: Surface) -> float4:
    # The height here, one pixel to the right, and one pixel further down.
    here = height_at(s.uv)
    n = bumped(s, height_at(s.uv + dfdx(s.uv)) - here, height_at(s.uv + dfdy(s.uv)) - here)
    return float4(s.color.rgb * lit_along(s, n), 1.0)
```

`bumped(s, across, down)` is the surface's normal with those bumps, and
`lit_along(s, n)` the light on a surface with that normal. For a normal
map there is `mapped(s, normal(s.uv).rgb)`. Slopes add up (`map_slope()`,
`height_slope()`, `leaning()`), which is how `'textured'` puts a height on
top of a normal map.

## Parallax mapping

Bumps are in the light alone: seen at a slant, the surface is as flat as
its mesh. With `parallax`, the same picture of heights is seen as heights:
[parallax mapping](https://en.wikipedia.org/wiki/Parallax_mapping), the
kind that goes in steps (steep parallax, or parallax occlusion mapping).
For every pixel the eye's line is followed down into the heights, and the
pixel shows what the line meets. What stands out hides what is behind it,
and goes by faster than what lies low when the camera moves. Still without
one more triangle.

```python
plate.material.input.parallax = 32   # the steps the line is followed in, at most. 0: bumps alone
plate.material.update()
```

The top of the heights is where the mesh is, and everything else is under
it, as deep as `Look.height` says. All the textures of the material are
read where the line ends, so the colours go down with the heights.

Every step reads the picture once. 32 steps do for heights that are a few
hundredths of what the surface is wide; deeper ones want more, and cost
more. What is far away, or looked at straight on, takes fewer by itself.

`examples/bumps/parallax.py` is one rectangle with "Flat", "Bumps",
"Parallax" and "Relief" to compare.

### Relief

With `'textured'`, what the heights show is still as deep as the flat
mesh: a ball put on the surface is cut off where the mesh is, and stands
on the top of the heights whatever they show under it. `'relief'` is the
same material, and every pixel of it is also as deep as it is shown:

```python
pavement = Material(
    'relief', input=Look(height=.07, parallax=32),
    textures={'albedo': stones, 'height': stones_heights})
```

What lies in a hollow of the heights is hidden by what rises in front of
it, and a sheet of water laid flat under the top of the stones is seen in
the joints and nowhere else. It is a material of its own because a shader
that says how deep its pixels are is run for pixels that end up hidden as
well. Nothing else belongs in the space the heights go down into: the top
of a box right under such a surface shows in its joints.

### In a material of one's own

`sunk()` follows the line through a picture of heights:

```python
# sunken.py
from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex, sunk, lit


def fragment(s: Surface, albedo: Texture, height: Texture) -> float4:
    dx = dfdx(s.uv)
    dy = dfdy(s.uv)
    # Where the eye's line meets the heights: white is 0.05 over black, in 32 steps at most.
    uv = sunk(s, height, 0.05, steps=32.0).xy
    return float4(albedo(uv, dx, dy).rgb * s.color.rgb * lit(s), 1.0)
```

`sunk_in()` does the same for heights the material works out, given the
function that says how high the surface is. And a `fragment` that returns
a `Painted` says how deep what it found lies, with `depth_under()`:

```python
# dents.py
from pyspirv import *
from kivy_vk_3d.shaders import Painted, Placement, Surface, vertex, sunk_in, depth_under, lit


# How high the surface is at `uv`, from 0 to 1: round dents, 8 across.
def dents(uv: float2) -> float:
    return smoothstep(0.2, 0.4, length(fract(uv * 8.0) - 0.5))


def fragment(s: Surface, placement: Placement) -> Painted:
    # xy: where the eye's line meets the dents, which go 0.04 down. z: how far down that is, 0 to 1.
    found = sunk_in(s, dents, 0.04)
    shade = 0.5 + 0.5 * dents(found.xy)
    return Painted(float4(s.color.rgb * shade * lit(s), 1.0),
                   depth_greater=depth_under(s, placement, found.z * 0.04))
```

`examples/bumps/bricks.py` follows the line down to the mortar of a wall
that way.

## Building it

Beside this folder: `../kivy-vk`, and `../kivy-vk-skia` for what Skia draws in the examples.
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
uv sync --group skia                                  # kivy-vk-skia, for what Skia draws in the examples
```

The shaders that come with the library are in the source tree compiled
(`src/kivy_vk_3d/shaders/*.spv`). After changing their sources, the `.py`
files beside them:

```sh
uv run tools/build_shaders.py
uv run tools/build_shaders.py --check   # says which are stale
```

## Limits

- Static meshes only: no skins, animations or morph targets.
- Of a model's textures, the colour, the emissive one and the normal map
  are used. No roughness, no occlusion: the light is one direction and an
  ambient part, not PBR, and nothing shines.
- Bumps are in the light only, and parallax is in what one surface shows
  of itself. The outline of a surface stays the mesh's, and a bump casts
  no shadow. Its depth stays the mesh's too, except in `'relief'` and in a
  material that returns a `Painted`. Seen nearly from the side, heights
  that are followed in too few steps show as layers. A model's tangents
  are not read (which way a picture lies is worked out where it is drawn).
  A picture of heights has 256 of them: a slope so gentle that it has
  fewer steps than pixels shows them.
- A picture that is drawn (a Skia canvas, a shader's, an `Fbo`'s) is read
  smoothed and stops at its edges, and has no mipmaps: it cannot be laid
  over a surface more than once, and it shimmers far away. That is how
  kivy-vk hands them to a shader. An image file does both.
- Models compressed with Draco or meshopt, and images as KTX2, are not read.
- No anti-aliasing: edges are jagged.
- A model's texture has mipmaps, so it does not shimmer far away, when it
  is a power of two wide and high and the file does not ask for its full
  size. At other sizes it has none: kivy-vk hands such a texture to a
  shader as a copy with one level. The same goes for a texture made with
  `Texture.create()` and for an `Fbo`'s.
- A point wider than one pixel needs a Vulkan feature (`largePoints`) that
  kivy-vk does not turn on yet. macOS draws them at their size all the
  same; another driver may keep them at one pixel.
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
