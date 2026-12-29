"""The models in examples/models, one at a time.

    uv run python examples/gallery/main.py [model.glb ...]

The duck and the fox come with the repository.
`uv run --no-project examples/fetch_models.py` brings more, and any `.glb`
or `.gltf` given on the command line or dropped on the window is added.

Next and Previous, or the arrow keys, go through them. Drag turns the
camera, the wheel or a pinch goes nearer, the right button moves it.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# The arguments are this file's, not Kivy's.
os.environ.setdefault('KIVY_NO_ARGS', '1')

import kivy_vk  # noqa: E402,F401  before anything of Kivy that opens the window

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.uix.boxlayout import BoxLayout  # noqa: E402
from kivy.uix.button import Button  # noqa: E402
from kivy.uix.floatlayout import FloatLayout  # noqa: E402
from kivy.uix.label import Label  # noqa: E402
from kivy.uix.togglebutton import ToggleButton  # noqa: E402

from kivy_vk_3d import Node, View3D, load  # noqa: E402

MODELS: Path = Path(__file__).resolve().parent.parent / 'models'
KINDS: tuple[str, ...] = ('.glb', '.gltf')


def models_here() -> list[Path]:
    # What comes with the repository, then what was fetched.
    found: list[Path] = []
    for folder in (MODELS, MODELS / 'more'):
        if folder.is_dir():
            found += sorted(
                path for path in folder.iterdir()
                if path.suffix.lower() in KINDS)
    return found


class Gallery(App):
    def __init__(self, paths: list[Path]) -> None:
        super().__init__()
        self.paths = paths
        self.index = 0
        self.pivot: Node | None = None
        self.angle = 0.

    def build(self) -> FloatLayout:
        root = FloatLayout()
        self.view = View3D(background_color=(.09, .1, .13, 1.))
        self.view.scene.light_direction = (-.4, -1., -.6)
        root.add_widget(self.view)

        self.status = Label(
            size_hint=(1., None), height=32, pos_hint={'top': 1.},
            halign='left', valign='middle', padding=(12, 0))
        self.status.bind(size=self.status.setter('text_size'))
        root.add_widget(self.status)

        bar = BoxLayout(size_hint=(1., None), height=44, spacing=6, padding=6)
        previous = Button(text='Previous')
        previous.bind(on_release=lambda *largs: self.show(self.index - 1))
        following = Button(text='Next')
        following.bind(on_release=lambda *largs: self.show(self.index + 1))
        self.spin = ToggleButton(text='Turn', state='down')
        for widget in (previous, following, self.spin):
            bar.add_widget(widget)
        root.add_widget(bar)

        Window.bind(on_key_down=self.key, on_drop_file=self.dropped)
        Clock.schedule_interval(self.turn, 0.)
        self.show(0)
        return root

    def show(self, index: int) -> None:
        scene = self.view.scene
        if self.pivot is not None:
            scene.root.remove(self.pivot)
            self.pivot = None
        if not self.paths:
            self.status.text = 'No models in {}'.format(MODELS)
            return
        self.index = index % len(self.paths)
        path = self.paths[self.index]
        where = '{} of {}'.format(self.index + 1, len(self.paths))
        try:
            model = load(path)
        except Exception as error:
            self.status.text = '{}   {}: {}'.format(where, path.name, error)
            return
        # Models come in any size, standing anywhere. This one is put with
        # its middle on a node of its own, 2 high or wide at most, so that
        # the node turns it round itself.
        self.pivot = scene.place(Node(name='pivot'))
        bounds = model.bounds
        if bounds is None:
            scene.place(model, parent=self.pivot)
        else:
            low, high = bounds
            scale = 2. / max(
                max(high[axis] - low[axis] for axis in range(3)), 1e-9)
            scene.place(model, parent=self.pivot, scale=scale, position=tuple(
                -(low[axis] + high[axis]) * .5 * scale for axis in range(3)))
        self.pivot.rotation = (0., self.angle, 0.)
        scene.camera.position = (2.2, 1.4, 4.)
        scene.camera.look_at((0., 0., 0.))
        self.status.text = \
            '{}   {}   {} geometries, {} materials'.format(
                where, path.name, len(model.geometries), len(model.materials))

    def turn(self, dt: float) -> None:
        if self.pivot is None or self.spin.state != 'down':
            return
        self.angle = (self.angle + dt * 30.) % 360.
        self.pivot.rotation = (0., self.angle, 0.)

    def key(self, window: object, key: int, *largs: object) -> bool:
        # Kivy's codes of the arrow keys.
        if key == 275:
            self.show(self.index + 1)
        elif key == 276:
            self.show(self.index - 1)
        else:
            return False
        return True

    def dropped(self, window: object, name: bytes | str, *largs: object
                ) -> None:
        path = Path(os.fsdecode(name))
        if path.suffix.lower() not in KINDS:
            self.status.text = '{} is not a .glb or .gltf'.format(path.name)
            return
        if path not in self.paths:
            self.paths.append(path)
        self.show(self.paths.index(path))


def main() -> None:
    given = [Path(argument) for argument in sys.argv[1:]]
    Gallery(given + [
        path for path in models_here() if path not in given]).run()


if __name__ == '__main__':
    main()
