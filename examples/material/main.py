"""A material of one's own, written in PySpirv: marble.py, beside this file.

    uv run python examples/material/main.py

The shader has a class of its own, `Marble`, which this file packs as
bytes and hands over as the material's `input`. The slider changes how
many veins there are, and they drift by themselves.

The source is compiled when the app starts, which needs pyspirv (the
`dev` group has it, and `uv sync` installs that). An app that ships
compiles its shaders when it is built and loads the `.spv` files: see
"A material of one's own" in the README.
"""

from __future__ import annotations

import struct
from pathlib import Path

import kivy_vk  # noqa: F401  before anything of Kivy that opens the window

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.uix.boxlayout import BoxLayout  # noqa: E402
from kivy.uix.floatlayout import FloatLayout  # noqa: E402
from kivy.uix.label import Label  # noqa: E402
from kivy.uix.slider import Slider  # noqa: E402

from kivy_vk_3d import Geometry, Material, View3D  # noqa: E402

HERE: Path = Path(__file__).resolve().parent

#: The colour of the veins, and how strong they are.
VEIN: tuple[float, float, float, float] = (.12, .14, .22, .85)


class Marbled(App):
    def build(self) -> FloatLayout:
        root = FloatLayout()
        view = View3D(background_color=(.09, .1, .13, 1.))
        scene = view.scene
        root.add_widget(view)

        # One material for everything of stone: its colour is the stone's,
        # its input the veins.
        self.marble = Material(
            HERE / 'marble.py', color=(.92, .9, .86, 1.), input=self.packed())
        scene.place(
            Geometry.sphere(.8), position=(-1.1, .8, 0.), material=self.marble)
        scene.place(
            Geometry.box(1.2), position=(1.1, .6, 0.), rotation=(0., 30., 0.),
            material=self.marble)
        scene.place(
            Geometry.plane(8., 8.), rotation=(-90., 0., 0.),
            material=Material('textured', color=(.25, .27, .3, 1.)))

        scene.light_direction = (-.5, -1., -.4)
        scene.camera.position = (2.6, 2.2, 4.6)
        scene.camera.look_at((0., .6, 0.))

        bar = BoxLayout(size_hint=(1., None), height=44, spacing=6, padding=6)
        bar.add_widget(Label(text='Veins', size_hint_x=.15))
        self.veins = Slider(min=1., max=14., value=5.)
        bar.add_widget(self.veins)
        root.add_widget(bar)

        self.drift = 0.
        Clock.schedule_interval(self.move, 0.)
        return root

    def packed(self, veins: float = 5., drift: float = 0.) -> bytes:
        # The class `Marble` of marble.py: two float4, one after the other.
        return struct.pack('<8f', *VEIN, veins, drift, 0., 0.)

    def move(self, dt: float) -> None:
        self.drift += dt * .6
        self.marble.input = self.packed(self.veins.value, self.drift)


if __name__ == '__main__':
    Marbled().run()
