"""Two ducks and a crate: the first example of the README.

    uv run python examples/duck/main.py

Drag turns the camera round what it looks at, the wheel or a pinch goes
nearer, the right button or two fingers move it.
"""

from pathlib import Path

import kivy_vk  # noqa: F401  first: before anything of Kivy that opens the window

from kivy.app import App
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy_vk_3d import Geometry, Material, View3D, load

MODELS = Path(__file__).resolve().parent.parent / 'models'


class Viewer(App):
    def build(self):
        root = FloatLayout()
        view = View3D(background_color=(.1, .1, .12, 1))
        scene = view.scene

        duck = load(MODELS / 'Duck.glb')              # read once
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


if __name__ == '__main__':
    Viewer().run()
