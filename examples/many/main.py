"""One model, read once and placed many times.

    uv run python examples/many/main.py [how many a side]

A square of foxes, each turned its own way and each turning. The file is
read once: every fox shares its vertices, its texture and its material,
and has a node of its own.

The line at the top says how many draws a picture takes and how many
pictures a second there are. Every draw sends its vertices again for now,
so this is where a larger number starts to cost.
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
from kivy.uix.floatlayout import FloatLayout  # noqa: E402
from kivy.uix.label import Label  # noqa: E402

from kivy_vk_3d import Geometry, Material, Node, View3D, load  # noqa: E402

MODELS: Path = Path(__file__).resolve().parent.parent / 'models'


class Many(App):
    def __init__(self, side: int = 5) -> None:
        super().__init__()
        self.side = max(side, 1)
        self.turning: list[tuple[Node, float]] = []
        self.angle = 0.

    def build(self) -> FloatLayout:
        root = FloatLayout()
        self.view = view = View3D(background_color=(.09, .1, .13, 1.))
        scene = view.scene
        root.add_widget(view)

        fox = load(MODELS / 'Fox.glb')                # read once
        low, high = fox.bounds
        # A fox is some 150 long in its file: one unit long here, standing
        # on the ground.
        scale = 1. / max(high[axis] - low[axis] for axis in range(3))
        step = 1.5
        middle = (self.side - 1) * step * .5
        for row in range(self.side):
            for column in range(self.side):
                start = (row * 53 + column * 97) % 360
                node = scene.place(
                    fox, scale=scale, rotation=(0., start, 0.),
                    position=(column * step - middle, -low[1] * scale,
                              row * step - middle))
                self.turning.append((node, float(start)))

        ground = self.side * step + 2.
        scene.place(
            Geometry.plane(ground, ground), rotation=(-90., 0., 0.),
            material=Material('textured', color=(.3, .34, .3, 1.)))

        scene.light_direction = (-.4, -1., -.6)
        scene.camera.position = (middle + 3., middle * .9 + 3., middle + 5.)
        scene.camera.look_at((0., .3, 0.))

        self.status = Label(
            size_hint=(1., None), height=32, pos_hint={'top': 1.},
            halign='left', valign='middle', padding=(12, 0))
        self.status.bind(size=self.status.setter('text_size'))
        root.add_widget(self.status)

        Clock.schedule_interval(self.turn, 0.)
        Clock.schedule_interval(self.say, .5)
        return root

    def turn(self, dt: float) -> None:
        self.angle = (self.angle + dt * 40.) % 360.
        for node, start in self.turning:
            node.rotation = (0., start + self.angle, 0.)

    def say(self, dt: float) -> None:
        self.status.text = \
            '{} foxes   {} draws, {:.0f} frames a second'.format(
                len(self.turning), self.view.scene.draw_count,
                Clock.get_fps())


if __name__ == '__main__':
    Many(int(sys.argv[1]) if len(sys.argv) > 1 else 5).run()
