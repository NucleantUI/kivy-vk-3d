# Examples

Each is one file to run from the repository, after `uv sync`:

    uv run python examples/duck/main.py

In all of them, drag turns the camera round what it looks at, the wheel or
a pinch goes nearer, and the right button or two fingers move it.

| Example | What it shows |
|---|---|
| [`duck/`](duck/main.py) | The first example of the README as it stands: a model read once and placed twice, a box, a light, a camera, a Kivy label over it |
| [`gallery/`](gallery/main.py) | The models in `models/`, one at a time, turning. Next and Previous or the arrow keys. A `.glb` or `.gltf` given on the command line or dropped on the window is added |
| [`viewer/`](viewer/main.py) | A room with everything in it: a model in the middle (the damaged helmet, or the file given), shapes, a shape made from numbers, a crate that Skia paints again every second, a ball and a screen showing a PySpirv shader's picture, a floor painted by a PySpirv material, and Kivy's widgets over it |
| [`material/`](material/main.py) | A material of one's own, written in PySpirv (`marble.py`), with a class of its own that the app packs and changes while it runs |
| [`bumps/plate.py`](bumps/plate.py) | The least there is to bumps: one flat rectangle, a picture of heights that Skia draws, and a light that comes from where the pointer is |
| [`bumps/parallax.py`](bumps/parallax.py) | The least there is to parallax mapping: one flat rectangle seen at a slant, a pavement whose colours and heights Skia draws. "Flat", "Bumps", "Parallax" and "Relief" show the same rectangle four ways: the last is as deep as it shows, so a ball lies on the drain's cover and water stands in the joints. The camera goes round by itself until it is dragged |
| [`bumps/`](bumps/main.py) | Flat surfaces lit as if they had bumps, under a light that swings: a medal whose heights Skia draws again every second, a pond that a PySpirv picture ripples (`ripples.py`), a brick wall that a PySpirv material works out with no picture (`bricks.py`), and the damaged helmet with its file's normal map. The first three have parallax mapping as well. Buttons turn the bumps and the parallax off and on, a slider makes them lower and higher |
| [`many/`](many/main.py) | One model read once and placed many times: 25 foxes, or `main.py 10` for 100, with the draws and the frames a second |

## The models

`models/` has the damaged helmet, a duck and a fox, three of Khronos's glTF
sample models. They have licences of their own, and the helmet is not for
commercial use: see [`models/README.md`](models/README.md).

More of them, for the gallery and the viewer:

    uv run --no-project examples/fetch_models.py
    uv run python examples/gallery/main.py
    uv run python examples/viewer/main.py examples/models/more/BoxTextured.glb

That fetches AlphaBlendModeTest, BoxTextured and BoxVertexColors into
`models/more/`, which is not kept in git, and prints the licence of each. Any other `.glb` or `.gltf` goes the same two ways:
its path to the viewer or the gallery, or dropped on the gallery's window.

## What needs what

- `viewer/` paints its crate and `bumps/` draws its plate, its pavement
  and its medal with skia-python when kivy-vk-skia is installed (`uv sync
  --group skia`), and with Kivy's own instructions when it is not.
- `viewer/`, `material/` and `bumps/` compile PySpirv sources when they
  start, which needs PySpirv's compiler (`pyspirv[compiler]`, 0.0.3 or
  newer). The `dev` group has it, and `uv sync` installs that group.
