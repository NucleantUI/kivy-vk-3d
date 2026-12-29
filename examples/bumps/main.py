"""Bumps: surfaces that are flat, and lit as if they were not.

    uv run python examples/bumps/main.py

Nothing here has more triangles than a box, a plane or the model's own:
the bumps are in how the light falls, and the light goes round so that
they show. Four ways to say where they are:

- a medal that skia-python draws as a picture of heights, white for high,
  again every second (with kivy-vk-skia installed: ``uv sync --group
  skia``; without it, Kivy's own instructions draw a plainer one once);
- a pond whose heights a PySpirv shader paints, ``ripples.py``, again at
  every frame;
- a wall whose bricks a material written in PySpirv works out by itself,
  ``bricks.py``, with no picture at all;
- the damaged helmet, with the normal map its file has.

The first two are the material ``'textured'`` with a texture ``height``,
the last is the same with a texture ``normal``, which ``load()`` sets.
``plate.py``, beside this file, is the first of them alone: one rectangle.

The first three have parallax mapping as well: every pixel shows what the
eye's line meets when it is followed down into the heights, so the bricks
hide the mortar behind them when the wall is seen from the side.
``parallax.py``, beside this file, is that alone on one rectangle.

"Bumps" turns all of them off and on, "Parallax" off leaves the bumps as
light alone, the slider makes them lower and higher, and "Light" stops the
light where it is. Drag to look from the side.

The PySpirv sources are compiled when the app starts, which needs pyspirv
(the ``dev`` group has it, and ``uv sync`` installs that).
"""

from __future__ import annotations

import struct
from math import cos, pi, radians, sin
from pathlib import Path

import kivy_vk  # noqa: F401  before anything of Kivy that opens the window

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.graphics import Color, Ellipse, Fbo, Rectangle  # noqa: E402
from kivy.logger import Logger  # noqa: E402
from kivy.uix.boxlayout import BoxLayout  # noqa: E402
from kivy.uix.floatlayout import FloatLayout  # noqa: E402
from kivy.uix.label import Label  # noqa: E402
from kivy.uix.slider import Slider  # noqa: E402
from kivy.uix.togglebutton import ToggleButton  # noqa: E402
from kivy_vk.graphics.vk_instructions import VkCanvas  # noqa: E402

from kivy_vk_3d import Geometry, Look, Material, View3D, load  # noqa: E402
from kivy_vk_3d.compile import (  # noqa: E402
    ShaderCompileError, compile_picture)

HERE: Path = Path(__file__).resolve().parent
HELMET: Path = HERE.parent / 'models' / 'DamagedHelmet.glb'

#: How high white is over black, in the units of the world: the medal is
#: 1.3 across, the pond 2.
MEDAL_HEIGHT: float = .035
POND_HEIGHT: float = .06
#: How far a brick stands out of the wall.
BRICK_HEIGHT: float = .03
#: In how many steps at most the eye's line is followed into the heights.
STEPS: int = 32

#: The class `Wall` of bricks.py, but for how high: brick, mortar, count.
WALL: tuple[float, ...] = (
    .62, .27, .2, 1., .58, .56, .52, 1., 9., 9., 0., 0.)


def star(skia: object, x: float, y: float, outer: float, inner: float
         ) -> object:
    path = skia.Path()
    for corner in range(10):
        reach = inner if corner % 2 else outer
        angle = pi * corner / 5. - pi / 2.
        point = (x + reach * cos(angle), y + reach * sin(angle))
        if corner:
            path.lineTo(*point)
        else:
            path.moveTo(*point)
    path.close()
    return path


def skia_heights() -> VkCanvas | None:
    # The medal as skia-python draws it: a picture of heights. None
    # without kivy-vk-skia.
    try:
        import skia
        from kivy_vk_skia import SkiaPyCanvas
    except ImportError:
        return None

    class Medal(SkiaPyCanvas):
        seconds: int = 0

        def on_first_draw(self) -> None:
            self.draw()

        def draw(self) -> None:
            width, height = self.surface_size
            canvas = self.canvas
            middle = (width * .5, height * .5)

            def grey(level: int, soft: float, **more: object) -> object:
                # A height, and how gently the surface comes up to it: a
                # blurred edge is a slope, a sharp one a step.
                return skia.Paint(
                    Color=skia.Color(level, level, level), AntiAlias=True,
                    MaskFilter=skia.MaskFilter.MakeBlur(
                        skia.kNormal_BlurStyle, width * soft), **more)

            canvas.clear(skia.ColorBLACK)
            # The disc, a rim round it, and a ring pressed into it.
            canvas.drawCircle(*middle, width * .44, grey(110, .012))
            canvas.drawCircle(*middle, width * .41, grey(
                255, .008, Style=skia.Paint.kStroke_Style,
                StrokeWidth=width * .035))
            canvas.drawCircle(*middle, width * .33, grey(
                40, .006, Style=skia.Paint.kStroke_Style,
                StrokeWidth=width * .012))
            # A star that stands out, and the seconds on it, pressed in.
            canvas.drawPath(star(
                skia, middle[0], middle[1] * .98, width * .3, width * .13),
                grey(235, .01))
            text = '{:02d}'.format(self.seconds % 100)
            font = skia.Font(skia.Typeface(''), width * .15)
            font.setEmbolden(True)
            canvas.drawString(
                text, middle[0] - font.measureText(text) * .5,
                middle[1] + width * .055, font, grey(60, .003))

        def tick(self, dt: float) -> None:
            self.seconds += 1
            if self.canvas is not None:
                self.draw()
                self.ask_update()

    medal = Medal(rect=(0, 0, 512, 512))
    Clock.schedule_interval(medal.tick, 1.)
    return medal


def kivy_heights() -> Fbo:
    # A plainer medal by Kivy's own instructions: steps, no slopes.
    fbo = Fbo(size=(512, 512))
    with fbo:
        Color(0., 0., 0., 1.)
        Rectangle(pos=(0, 0), size=(512, 512))
        for level, across in ((1., 450), (.43, 400), (.92, 220), (.43, 120)):
            Color(level, level, level, 1.)
            Ellipse(
                pos=(256 - across / 2, 256 - across / 2),
                size=(across, across))
    fbo.draw()
    return fbo


def shader_heights() -> VkCanvas | None:
    # The pond: a plane that ripples.py paints, again at every frame. None
    # where PySpirv's compiler is not installed.
    try:
        compiled = compile_picture(HERE / 'ripples.py')
    except ShaderCompileError as error:
        Logger.warning('bumps: a still pond: {}'.format(error))
        return None
    picture = VkCanvas(rect=(0, 0, 512, 512))
    picture.add_post_shader(compiled, animated=True)
    return picture


class Bumps(App):
    def build(self) -> FloatLayout:
        root = FloatLayout()
        self.view = view = View3D(background_color=(.07, .08, .1, 1.))
        scene = view.scene
        root.add_widget(view)
        scene.ambient = .12

        #: Each material of the library's with bumps, and how high they
        #: are when the slider is at 1.
        self.raised: list[tuple[Material, float]] = []
        #: The same for the normal maps of the helmet.
        self.mapped: list[tuple[Material, float]] = []

        scene.place(
            Geometry.plane(9., 9.), rotation=(-90., 0., 0.),
            material=Material('textured', color=(.2, .21, .24, 1.)))

        # The wall: a material of this example's own.
        try:
            self.wall: Material | None = Material(
                HERE / 'bricks.py', input=self.wall_input(1., True))
        except ShaderCompileError as error:
            Logger.warning('bumps: a plain wall: {}'.format(error))
            self.wall = None
        scene.place(
            Geometry.plane(6., 3.), position=(0., 1.5, -2.2),
            material=self.wall or Material(
                'textured', color=(.62, .27, .2, 1.)), name='wall')

        # The medal: a slab of gold, and on its two faces a plane with
        # the picture of heights.
        heights = skia_heights()
        if heights is not None:
            scene.add(heights)
        gold = (.95, .72, .25, 1.)
        struck = Material(
            'textured', color=gold, input=Look(height=MEDAL_HEIGHT),
            textures={'height': heights if heights is not None
                      else kivy_heights().texture})
        self.raised.append((struck, MEDAL_HEIGHT))
        self.medal = scene.place(
            Geometry.box((1.3, 1.3, .16)), position=(-2., .95, .2),
            material=Material('textured', color=gold), name='medal')
        face = Geometry.plane(1.3, 1.3)
        scene.place(
            face, parent=self.medal, position=(0., 0., .081), material=struck)
        scene.place(
            face, parent=self.medal, position=(0., 0., -.081),
            rotation=(0., 180., 0.), material=struck)

        # The pond: a basin of stone, and a plane of water in it.
        ripples = shader_heights()
        water = Material(
            'textured', color=(.2, .5, .72, 1.),
            input=Look(height=POND_HEIGHT))
        if ripples is not None:
            scene.add(ripples)
            water.set_texture('height', ripples)
            self.raised.append((water, POND_HEIGHT))
        scene.place(
            Geometry.box((2.2, .14, 2.2)), position=(2., .07, .5),
            material=Material('textured', color=(.45, .44, .42, 1.)),
            name='basin')
        scene.place(
            Geometry.plane(2., 2.), position=(2., .142, .5),
            rotation=(-90., 0., 0.), material=water, name='pond')

        # The helmet, with the normal map of its file.
        self.helmet = None
        if HELMET.is_file():
            model = load(HELMET)
            self.helmet = scene.place(model, position=(0., 1., .2), scale=.85)
            self.mapped = [
                (material, material.input.bump)
                for material in model.materials
                if 'normal' in material.textures]

        scene.camera.position = (.6, 2.5, 5.6)
        scene.camera.look_at((0., .8, 0.))

        self.status = Label(
            size_hint=(1., None), height=32, pos_hint={'top': 1.},
            halign='left', valign='middle', padding=(12, 0))
        self.status.bind(size=self.status.setter('text_size'))
        root.add_widget(self.status)
        bar = BoxLayout(size_hint=(1., None), height=44, spacing=6, padding=6)
        self.on = ToggleButton(text='Bumps', state='down', size_hint_x=.16)
        self.on.bind(state=self.changed)
        self.deep = ToggleButton(
            text='Parallax', state='down', size_hint_x=.18)
        self.deep.bind(state=self.changed)
        self.high = Slider(min=0., max=2.5, value=1.)
        self.high.bind(value=self.changed)
        self.moving = ToggleButton(text='Light', state='down', size_hint_x=.16)
        bar.add_widget(self.on)
        bar.add_widget(self.deep)
        bar.add_widget(Label(text='Lower', size_hint_x=.1))
        bar.add_widget(self.high)
        bar.add_widget(Label(text='Higher', size_hint_x=.1))
        bar.add_widget(self.moving)
        root.add_widget(bar)

        self.light = 40.
        self.turned = 0.
        self.changed()
        Clock.schedule_interval(self.move, 0.)
        Clock.schedule_interval(self.say, .5)
        return root

    def wall_input(self, high: float, deep: bool) -> bytes:
        # The class `Wall` of bricks.py: four float4, one after the other.
        return struct.pack(
            '<16f', *WALL, BRICK_HEIGHT * high, STEPS if deep else 0., 0.,
            0.)

    def changed(self, *largs: object) -> None:
        # How high everything is: what the slider says, or not at all.
        high = self.high.value if self.on.state == 'down' else 0.
        deep = self.deep.state == 'down'
        for material, height in self.raised:
            material.input.height = height * high
            material.input.parallax = STEPS if deep else 0
            material.update()
        for material, bump in self.mapped:
            material.input.bump = bump * high
            material.update()
        if self.wall is not None:
            self.wall.input = self.wall_input(high, deep)
        self.say(0.)

    def move(self, dt: float) -> None:
        if self.moving.state == 'down':
            self.light = (self.light + dt * 50.) % 360.
        # The light swings from one side of the room to the other, above
        # the camera: from the side it grazes the wall, and every bump has
        # a bright side and a dark one.
        side = radians(78. * sin(radians(self.light)))
        self.view.scene.light_direction = (-sin(side), -.7, -cos(side))
        self.turned = (self.turned + dt * 14.) % 360.
        self.medal.rotation = (0., 28. * sin(radians(self.turned * 2.)), 0.)
        if self.helmet is not None:
            self.helmet.rotation = (0., self.turned, 0.)

    def say(self, dt: float) -> None:
        if self.on.state == 'down':
            bumps = 'bumps {:.0f} %{}'.format(
                self.high.value * 100.,
                ' with parallax' if self.deep.state == 'down' else '')
        else:
            bumps = 'no bumps'
        self.status.text = '{}   {} draws, {:.0f} frames a second'.format(
            bumps, self.view.scene.draw_count, Clock.get_fps())


if __name__ == '__main__':
    Bumps().run()
