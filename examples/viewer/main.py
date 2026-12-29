"""A few things in a room, to look at from all sides.

    uv run python examples/viewer/main.py [model.glb] [--screenshot shot.png]

Drag to go round, scroll or pinch to go nearer, right-drag to move.

What is shown:

- shapes the library makes, and one made from numbers;
- a glTF model in the middle: the damaged helmet that comes with the
  examples, or the file given (examples/models has a duck and a fox too);
- a crate whose sides skia-python paints, again every second (with
  kivy-vk-skia installed: ``uv sync --group skia``; without it, Kivy's own
  instructions paint it once);
- a ball and a screen that show a picture a PySpirv shader makes, and a
  floor painted by a material written in PySpirv (with pyspirv installed,
  as the ``dev`` group does; without it they are plain);
- Kivy's widgets over all of it.
"""

from __future__ import annotations

import argparse
import os
import struct
from math import cos, radians, sin
from pathlib import Path

# The arguments are this file's, not Kivy's.
os.environ.setdefault('KIVY_NO_ARGS', '1')

import kivy_vk  # noqa: E402,F401  before anything of Kivy that opens the window

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.graphics import Color, Ellipse, Fbo, Rectangle  # noqa: E402
from kivy.logger import Logger  # noqa: E402
from kivy.uix.boxlayout import BoxLayout  # noqa: E402
from kivy.uix.button import Button  # noqa: E402
from kivy.uix.floatlayout import FloatLayout  # noqa: E402
from kivy.uix.label import Label  # noqa: E402
from kivy.uix.slider import Slider  # noqa: E402
from kivy.uix.togglebutton import ToggleButton  # noqa: E402
from kivy_vk.graphics.vk_instructions import VkCanvas  # noqa: E402

from kivy_vk_3d import Geometry, Material, Node, View3D, load  # noqa: E402
from kivy_vk_3d.compile import (  # noqa: E402
    ShaderCompileError, compile_picture)

HERE: Path = Path(__file__).resolve().parent

#: What stands in the middle when no file is given.
SAMPLE: Path = HERE.parent / 'models' / 'DamagedHelmet.glb'


def gem() -> Geometry:
    # Eight triangles round a middle, each with a colour of its own.
    # Counter-clockwise seen from outside; the normals are worked out.
    top, bottom = (0., .6, 0.), (0., -.6, 0.)
    ring = [(.45 * cos(radians(a)), 0., -.45 * sin(radians(a)))
            for a in (0, 90, 180, 270)]
    positions: list[float] = []
    colors: list[float] = []
    for side in range(4):
        here, there = ring[side], ring[(side + 1) % 4]
        for corners, shade in (((here, there, top), 1.),
                               ((there, here, bottom), .55)):
            for corner in corners:
                positions += corner
                colors += (
                    shade * (.3 + .7 * (side % 2)), shade * .8,
                    shade * (1. - .6 * (side % 2)), 1.)
    return Geometry.from_arrays(positions, colors=colors)


def skia_picture() -> VkCanvas | None:
    # The crate's side as skia-python draws it. None without it.
    try:
        import skia
        from kivy_vk_skia import SkiaPyCanvas
    except ImportError:
        return None

    class Side(SkiaPyCanvas):
        seconds: int = 0

        def on_first_draw(self) -> None:
            self.draw()

        def draw(self) -> None:
            width, height = self.surface_size
            canvas = self.canvas
            canvas.clear(skia.Color(150, 104, 58))
            plank = skia.Paint(Color=skia.Color(120, 80, 42), AntiAlias=True)
            for row in range(1, 4):
                canvas.drawRect(skia.Rect.MakeXYWH(
                    0, row * height / 4. - 3, width, 6), plank)
            frame = skia.Paint(
                Color=skia.Color(92, 58, 28), AntiAlias=True,
                Style=skia.Paint.kStroke_Style, StrokeWidth=width * .09)
            canvas.drawRect(skia.Rect.MakeWH(width, height), frame)
            canvas.drawLine(0, 0, width, height, frame)
            ink = skia.Paint(Color=skia.ColorWHITE, AntiAlias=True)
            canvas.drawCircle(width * .5, height * .5, width * .2, skia.Paint(
                Color=skia.Color(40, 90, 160), AntiAlias=True))
            text = '{:02d}'.format(self.seconds % 100)
            font = skia.Font(skia.Typeface(''), width * .2)
            canvas.drawString(
                text, width * .5 - font.measureText(text) * .5,
                height * .57, font, ink)

        def tick(self, dt: float) -> None:
            self.seconds += 1
            if self.canvas is not None:
                self.draw()
                self.ask_update()

    side = Side(rect=(0, 0, 256, 256))
    Clock.schedule_interval(side.tick, 1.)
    return side


def kivy_picture() -> Fbo:
    # The same side by Kivy's own instructions: an Fbo has its own size,
    # whatever the window's.
    fbo = Fbo(size=(256, 256))
    with fbo:
        Color(.59, .41, .23, 1.)
        Rectangle(pos=(0, 0), size=(256, 256))
        Color(.36, .23, .11, 1.)
        for edge in ((0, 0, 256, 22), (0, 234, 256, 22),
                     (0, 0, 22, 256), (234, 0, 22, 256)):
            Rectangle(pos=edge[:2], size=edge[2:])
        Color(.16, .35, .63, 1.)
        Ellipse(pos=(78, 78), size=(100, 100))
    fbo.draw()
    return fbo


def shader_picture() -> VkCanvas | None:
    # A plane that a PySpirv shader paints, again at every frame. None
    # where its compiler is not installed.
    try:
        compiled = compile_picture(HERE / 'plasma.py')
    except ShaderCompileError as error:
        Logger.warning('viewer: no shader picture: {}'.format(error))
        return None
    picture = VkCanvas(rect=(0, 0, 256, 256))
    picture.add_post_shader(compiled, animated=True)
    return picture


def floor_material() -> Material:
    try:
        return Material(HERE / 'checker.py', input=struct.pack(
            '<12f', .78, .78, .8, 1., .3, .32, .36, 1., 8., 0., 0., 0.))
    except ShaderCompileError as error:
        Logger.warning('viewer: a plain floor: {}'.format(error))
        return Material('textured', color=(.5, .52, .56, 1.))


class Viewer(App):
    def __init__(self, model: str | None = None,
                 screenshot: str | None = None) -> None:
        super().__init__()
        self.model = model
        self.screenshot = screenshot
        self.angle = 0.

    def build(self) -> FloatLayout:
        root = FloatLayout()
        self.view = view = View3D(background_color=(.09, .1, .13, 1.))
        scene = view.scene
        root.add_widget(view)

        scene.place(
            Geometry.plane(8., 8.), rotation=(-90., 0., 0.),
            material=floor_material(), name='floor')

        # The pictures are the scene's: drawn before it, shown nowhere but
        # on what a material puts them on.
        side = skia_picture()
        if side is not None:
            scene.add(side)
            painted = Material('textured', textures={'albedo': side})
        else:
            painted = Material(
                'textured', textures={'albedo': kivy_picture().texture})
        self.crate = scene.place(
            Geometry.box(1.), position=(-1.7, .5, .3), rotation=(0., 25., 0.),
            material=painted, name='crate')

        waves = shader_picture()
        if waves is not None:
            scene.add(waves)
            ball = Material('textured', textures={'albedo': waves})
            screen = Material(
                'unlit', textures={'albedo': waves}, double_sided=True)
        else:
            ball = Material('textured', color=(1., .55, .1, 1.))
            screen = Material('unlit', color=(.05, .1, .35, 1.))
        scene.place(
            Geometry.sphere(.6), position=(1.7, .6, .3), material=ball,
            name='ball')
        scene.place(
            Geometry.plane(2.4, 1.35), position=(0., 1.3, -2.2),
            material=screen, name='screen')

        self.gem = scene.place(
            gem(), position=(-.2, .42, 1.9), scale=.55,
            material=Material('textured'), name='gem')
        self.place_model()

        scene.camera.position = (3.4, 2.6, 5.2)
        scene.camera.look_at((0., .7, 0.))

        # Kivy over it: what is said, and what is pressed.
        self.status = Label(
            size_hint=(1., None), height=32, pos_hint={'top': 1.},
            halign='left', valign='middle', padding=(12, 0))
        self.status.bind(size=self.status.setter('text_size'))
        root.add_widget(self.status)
        bar = BoxLayout(
            size_hint=(1., None), height=44, spacing=6, padding=6)
        self.spin = ToggleButton(text='Spin', state='down', size_hint_x=.2)
        look = Button(text='Look at all', size_hint_x=.25)
        look.bind(on_release=lambda *largs: scene.frame(scene.root))
        light = Slider(min=0., max=360., value=215.)
        light.bind(value=self.light_from)
        self.light_from(light, light.value)
        bar.add_widget(self.spin)
        bar.add_widget(look)
        bar.add_widget(Label(text='Light', size_hint_x=.12))
        bar.add_widget(light)
        root.add_widget(bar)

        Clock.schedule_interval(self.turn, 0.)
        Clock.schedule_interval(self.say, .5)
        self.say(0.)
        if self.screenshot:
            Clock.schedule_interval(self.shoot, .25)
        return root

    def place_model(self) -> Node | None:
        scene = self.view.scene
        if self.model is None:
            return None
        # On the floor, in the middle, 1.6 high or wide at most.
        model = load(self.model)
        bounds = model.bounds
        if bounds is None:
            return scene.place(model)
        low, high = bounds
        scale = 1.6 / max(max(high[axis] - low[axis] for axis in range(3)),
                          1e-9)
        return scene.place(model, scale=scale, position=(
            -(low[0] + high[0]) * .5 * scale, -low[1] * scale,
            -(low[2] + high[2]) * .5 * scale))

    def light_from(self, slider: Slider, value: float) -> None:
        # Where the light comes from, round the room: it shines the other
        # way, and down.
        self.view.scene.light_direction = (
            -sin(radians(value)), -1., -cos(radians(value)))

    def turn(self, dt: float) -> None:
        if self.spin.state != 'down':
            return
        self.angle = (self.angle + dt * 40.) % 360.
        self.gem.rotation = (0., self.angle, 0.)
        self.crate.rotation = (0., 25. + self.angle * .5, 0.)

    def say(self, dt: float) -> None:
        scene = self.view.scene
        self.status.text = '{}   {} draws, {:.0f} frames a second'.format(
            Path(self.model).name if self.model else 'kivy-vk-3d',
            scene.draw_count, Clock.get_fps())

    def shoot(self, dt: float) -> None:
        # Once there is something to see: the window has drawn for a while.
        if self.view.scene.frame_count < 150:
            return
        print('viewer: saved', Window.screenshot(name=self.screenshot))
        self.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('model', nargs='?', help='a .glb or .gltf to show')
    parser.add_argument(
        '--screenshot', metavar='PNG',
        help='save a picture of the window after a moment, and quit')
    arguments = parser.parse_args()
    model = arguments.model
    if model is None and SAMPLE.is_file():
        model = str(SAMPLE)
    Viewer(model, arguments.screenshot).run()


if __name__ == '__main__':
    main()
