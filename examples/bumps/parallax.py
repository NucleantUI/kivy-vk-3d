"""The least there is to parallax mapping: one flat rectangle, seen at a
slant.

    uv run python examples/bumps/parallax.py

A pavement that is two triangles. skia-python draws two pictures of it,
its colours and its heights in greys, white for high (with kivy-vk-skia
installed: ``uv sync --group skia``; without it, Kivy's own instructions
draw plainer ones). The material is the library's ``'textured'`` with the
two as its textures ``albedo`` and ``height``.

Four ways to show the same rectangle:

- "Flat": the colours alone;
- "Bumps": lit as if it had the heights, and as flat as before when the
  camera moves;
- "Parallax": parallax mapping, ``Look(parallax=...)``. Every pixel shows
  what the eye's line meets when it is followed down into the heights:
  the stones hide the joints behind them, and go by faster than the
  joints when the camera moves. The rectangle is still flat for everything
  else: the ball that lies on the drain's cover is cut off where the
  rectangle is;
- "Relief": the same from the material ``'relief'``, which also says how
  deep every pixel lies. The ball lies on the cover, and the water that
  stands a little under the top of the stones is seen where the pavement
  is lower than it: in the joints and on the cover.

The camera goes round by itself until the pavement is dragged. The slider
makes the stones lower and higher.
"""

from __future__ import annotations

from random import Random
from typing import NamedTuple

import kivy_vk  # noqa: F401  before anything of Kivy that opens the window

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402
from kivy.graphics import Color, Ellipse, Fbo, Rectangle  # noqa: E402
from kivy.uix.boxlayout import BoxLayout  # noqa: E402
from kivy.uix.floatlayout import FloatLayout  # noqa: E402
from kivy.uix.label import Label  # noqa: E402
from kivy.uix.slider import Slider  # noqa: E402
from kivy.uix.togglebutton import ToggleButton  # noqa: E402

from kivy_vk_3d import Geometry, Look, Material, View3D  # noqa: E402

#: The two pictures, in pixels, for a pavement 4 by 4.
SIZE: int = 1024
#: How high a stone stands over the joints when the slider is in the
#: middle, in the units of the world.
HEIGHT: float = .07
#: In how many steps at most the eye's line is followed.
STEPS: int = 48

#: How far a ball is across, and where it lies on the drain's cover:
#: between two of its slots.
BALL: float = .26
BALL_AT: tuple[float, float] = (.3, -.24)
#: How high the drain's cover is, and how high the water stands, from the
#: joints (0) to the top of the highest stone (1).
COVER: float = .45
WATER: float = .5

#: The colours of the joints, of the drain's cover and of its slots.
JOINT: tuple[int, int, int] = (52, 47, 40)
IRON: tuple[int, int, int] = (64, 66, 72)
SLOT: tuple[int, int, int] = (14, 14, 16)


class Stone(NamedTuple):
    """One stone of the pavement, in parts of the picture: where its left
    and top are, how wide and high it is, how far it stands out (0 to 1)
    and its colour."""
    x: float
    y: float
    width: float
    height: float
    level: float
    color: tuple[int, int, int]


def stones() -> list[Stone]:
    # Rows of stones, no two as wide, inside a kerb that goes all round.
    # The same ones every time: both pictures are drawn from them.
    chance = Random(7)
    edge, gap, rows = .05, .012, 8
    row_height = (1. - 2. * edge + gap) / rows
    found: list[Stone] = []
    for row in range(rows):
        x = edge
        while x < 1. - edge - 1e-6:
            width = min(chance.uniform(.09, .21), 1. - edge - x)
            if 1. - edge - (x + width) < .06:
                # What is left is too narrow for a stone of its own.
                width = 1. - edge - x
            warm = chance.random()
            light = chance.uniform(.86, 1.1)
            found.append(Stone(
                x, edge + row * row_height, width - gap, row_height - gap,
                chance.uniform(.78, 1.), tuple(
                    min(int((cold + (hot - cold) * warm) * light), 255)
                    for cold, hot in ((112, 156), (118, 142), (126, 122)))))
            x += width
    return found


def skia_pictures() -> tuple[object, object] | None:
    # The pavement as skia-python draws it: its colours, and its heights.
    # None without kivy-vk-skia.
    try:
        import skia
        from kivy_vk_skia import SkiaPyCanvas
    except ImportError:
        return None

    def cover(canvas: object, disc: object, rim: object, slot: object
              ) -> None:
        # The drain in the middle: a disc, a rim round it, and slots.
        middle = SIZE * .5
        canvas.drawCircle(middle, middle, SIZE * .125, disc)
        canvas.drawCircle(middle, middle, SIZE * .125, rim)
        for index in range(5):
            wide = SIZE * (.17, .2, .21, .2, .17)[index]
            canvas.drawRoundRect(
                skia.Rect.MakeXYWH(
                    middle - wide * .5, middle + SIZE * (index - 2) * .04
                    - SIZE * .009, wide, SIZE * .018), 8, 8, slot)

    class Colours(SkiaPyCanvas):
        def on_first_draw(self) -> None:
            canvas = self.canvas
            chance = Random(11)
            canvas.clear(skia.Color(*JOINT))
            # The kerb, then the stones, each with specks of its own.
            kerb = skia.Paint(
                Color=skia.Color(120, 116, 108), AntiAlias=True,
                Style=skia.Paint.kStroke_Style, StrokeWidth=SIZE * .07)
            canvas.drawRect(skia.Rect.MakeWH(SIZE, SIZE), kerb)
            for stone in stones():
                canvas.drawRoundRect(
                    skia.Rect.MakeXYWH(
                        stone.x * SIZE, stone.y * SIZE, stone.width * SIZE,
                        stone.height * SIZE), 9, 9,
                    skia.Paint(Color=skia.Color(*stone.color), AntiAlias=True))
                for speck in range(int(stone.width * stone.height * 6000)):
                    shade = chance.choice((30, 235))
                    canvas.drawCircle(
                        (stone.x + chance.uniform(.08, .92) * stone.width)
                        * SIZE,
                        (stone.y + chance.uniform(.1, .9) * stone.height)
                        * SIZE, chance.uniform(1., 3.2),
                        skia.Paint(Color=skia.Color(
                            shade, shade, shade, chance.randint(18, 60)),
                            AntiAlias=True))
            cover(
                canvas, skia.Paint(Color=skia.Color(*IRON), AntiAlias=True),
                skia.Paint(
                    Color=skia.Color(96, 98, 104), AntiAlias=True,
                    Style=skia.Paint.kStroke_Style, StrokeWidth=SIZE * .012),
                skia.Paint(Color=skia.Color(*SLOT), AntiAlias=True))

    class Heights(SkiaPyCanvas):
        def on_first_draw(self) -> None:
            canvas = self.canvas

            def grey(level: float, soft: float, **more: object) -> object:
                # A height, and how gently the surface comes up to it: a
                # blurred edge is a slope, a sharp one a step.
                part = int(level * 255.)
                return skia.Paint(
                    Color=skia.Color(part, part, part), AntiAlias=True,
                    MaskFilter=skia.MaskFilter.MakeBlur(
                        skia.kNormal_BlurStyle, soft), **more)

            # The joints are the lowest there is, the kerb the highest.
            canvas.clear(skia.ColorBLACK)
            canvas.drawRect(skia.Rect.MakeWH(SIZE, SIZE), grey(
                1., 4., Style=skia.Paint.kStroke_Style,
                StrokeWidth=SIZE * .07))
            for stone in stones():
                canvas.drawRoundRect(
                    skia.Rect.MakeXYWH(
                        stone.x * SIZE, stone.y * SIZE, stone.width * SIZE,
                        stone.height * SIZE), 9, 9, grey(stone.level, 4.5))
            # The cover lies a little under the stones, and its slots go
            # all the way down.
            cover(
                canvas, grey(COVER, 2.), grey(
                    .7, 2., Style=skia.Paint.kStroke_Style,
                    StrokeWidth=SIZE * .012), grey(0., 1.5))

    rect = (0, 0, SIZE, SIZE)
    return Colours(rect=rect), Heights(rect=rect)


def kivy_pictures() -> tuple[Fbo, Fbo]:
    # Plainer ones by Kivy's own instructions: steps, no slopes. Kivy
    # counts from the bottom, which turns the pavement over and changes
    # nothing else.
    colours, heights = Fbo(size=(SIZE, SIZE)), Fbo(size=(SIZE, SIZE))
    middle = SIZE * .5
    for fbo, high in ((colours, False), (heights, True)):
        with fbo:
            Color(*((1., 1., 1.) if high else (.47, .45, .42)), 1.)
            Rectangle(pos=(0, 0), size=(SIZE, SIZE))
            Color(*((0., 0., 0.) if high else [
                part / 255. for part in JOINT]), 1.)
            Rectangle(
                pos=(SIZE * .035, SIZE * .035), size=(SIZE * .93, SIZE * .93))
            for stone in stones():
                Color(*((stone.level,) * 3 if high else [
                    part / 255. for part in stone.color]), 1.)
                Rectangle(
                    pos=(stone.x * SIZE, stone.y * SIZE),
                    size=(stone.width * SIZE, stone.height * SIZE))
            Color(*((COVER,) * 3 if high else [
                part / 255. for part in IRON]), 1.)
            Ellipse(
                pos=(middle - SIZE * .125, middle - SIZE * .125),
                size=(SIZE * .25, SIZE * .25))
            Color(*((0.,) * 3 if high else [
                part / 255. for part in SLOT]), 1.)
            for index in range(5):
                wide = SIZE * (.17, .2, .21, .2, .17)[index]
                Rectangle(
                    pos=(middle - wide * .5,
                         middle + SIZE * (index - 2) * .04 - SIZE * .009),
                    size=(wide, SIZE * .018))
        fbo.draw()
    return colours, heights


def slab(width: float, height: float) -> Geometry:
    # What the pavement lies on: the four sides and the bottom of a box,
    # its upper edge where the pavement is. It has no top: the pavement is
    # its top, and a top of its own would lie in the joints of a pavement
    # that is as deep as it shows.
    half = width * .5
    # Round the upper edge, counter-clockwise seen from above.
    ring = ((-half, half), (half, half), (half, -half), (-half, -half))
    positions: list[float] = []
    for index, (x, z) in enumerate(ring):
        next_x, next_z = ring[(index + 1) % 4]
        # A side, counter-clockwise seen from outside.
        for corner in (
                (x, -height, z), (next_x, -height, next_z), (next_x, 0., next_z),
                (x, -height, z), (next_x, 0., next_z), (x, 0., z)):
            positions.extend(corner)
    for corner in ring[0], ring[3], ring[2], ring[0], ring[2], ring[1]:
        positions.extend((corner[0], -height, corner[1]))
    return Geometry.from_arrays(positions)


class Parallax(App):
    def build(self) -> FloatLayout:
        root = FloatLayout()
        self.view = view = View3D(background_color=(.07, .08, .1, 1.))
        scene = view.scene
        root.add_widget(view)
        scene.ambient = .22
        scene.light_direction = (-.55, -.6, -.5)

        pictures = skia_pictures()
        if pictures is not None:
            # A canvas is a picture of the scene's: drawn before it.
            colours, heights = pictures
            scene.add(colours)
            scene.add(heights)
        else:
            colours, heights = (fbo.texture for fbo in kivy_pictures())
        pictures = {'albedo': colours, 'height': heights}
        self.paved = Material(
            'textured', input=Look(height=HEIGHT, parallax=STEPS),
            textures=pictures)
        # The same, at the depth of what it shows.
        self.deep = Material(
            'relief', input=Look(height=HEIGHT, parallax=STEPS),
            textures=pictures)
        # A slab, and the pavement on it: the top of the stones is where
        # the rectangle is.
        scene.place(
            slab(4., .3), material=Material(
                'textured', color=(.3, .29, .27, 1.)))
        self.pavement = scene.place(
            Geometry.plane(4., 4.), rotation=(-90., 0., 0.),
            material=self.paved, name='pavement')
        # What shows how deep the pavement is: a ball on the drain's
        # cover, and water, a sheet that lies flat under the top of the
        # stones. changed() puts both where the heights have them.
        self.ball = scene.place(
            Geometry.sphere(BALL * .5), name='ball',
            material=Material('textured', color=(.8, .2, .13, 1.)))
        self.water = scene.place(
            Geometry.plane(3.72, 3.72), rotation=(-90., 0., 0.),
            name='water', material=Material(
                'unlit', color=(.16, .4, .62, .55), blend='alpha'))

        controls = view.controls
        scene.camera.position = (0., 2.1, 4.3)
        scene.camera.look_at((0., -.1, 0.))
        controls.sync()

        self.status = Label(
            size_hint=(1., None), height=32, pos_hint={'top': 1.},
            halign='left', valign='middle', padding=(12, 0))
        self.status.bind(size=self.status.setter('text_size'))
        root.add_widget(self.status)
        bar = BoxLayout(size_hint=(1., None), height=44, spacing=6, padding=6)
        #: Which of the four ways is shown.
        self.way = 'Relief'
        self.ways: dict[str, ToggleButton] = {}
        for way in ('Flat', 'Bumps', 'Parallax', 'Relief'):
            button = ToggleButton(
                text=way, group='way', allow_no_selection=False,
                state='down' if way == self.way else 'normal',
                size_hint_x=.13)
            button.bind(state=self.chosen)
            self.ways[way] = button
            bar.add_widget(button)
        self.high = Slider(min=.25, max=2.5, value=1.)
        self.high.bind(value=self.changed)
        bar.add_widget(Label(text='Lower', size_hint_x=.1))
        bar.add_widget(self.high)
        bar.add_widget(Label(text='Higher', size_hint_x=.1))
        self.turning = ToggleButton(text='Turn', state='down', size_hint_x=.13)
        bar.add_widget(self.turning)
        root.add_widget(bar)

        view.bind(on_touch_down=self.touched)
        self.changed()
        Clock.schedule_interval(self.move, 0.)
        Clock.schedule_interval(self.say, .5)
        return root

    def chosen(self, button: ToggleButton, state: str) -> None:
        # The button that goes down: the one before it has gone up first.
        if state == 'down':
            self.way = button.text
            self.changed()

    def changed(self, *largs: object) -> None:
        way = self.way
        high = 0. if way == 'Flat' else HEIGHT * self.high.value
        sunk = way in ('Parallax', 'Relief')
        for material in (self.paved, self.deep):
            look = material.input
            look.height = high
            look.parallax = STEPS if sunk else 0
            material.update()
        self.pavement.material = self.deep if way == 'Relief' else self.paved
        # The ball lies on what is shown under it: the rectangle, or the
        # drain's cover under it. The water stands where it stands, and
        # only a pavement that is as deep as it shows can hold it.
        self.ball.position = (
            BALL_AT[0], BALL * .5 - ((1. - COVER) * high if sunk else 0.),
            BALL_AT[1])
        self.water.position = (0., -(1. - WATER) * high, 0.)
        self.water.visible = way == 'Relief'
        self.say(0.)

    def touched(self, view: View3D, touch: object) -> bool:
        # Dragged: the camera is left where the drag puts it.
        if view.collide_point(*touch.pos) and touch.y > 44:
            self.turning.state = 'normal'
        return False

    def move(self, dt: float) -> None:
        if self.turning.state == 'down':
            controls = self.view.controls
            controls.sync()
            controls.azimuth += dt * 9.
            controls.apply()

    def say(self, dt: float) -> None:
        way = self.way
        if way in ('Parallax', 'Relief'):
            way = '{}, {} steps at most'.format(way, STEPS)
        self.status.text = '{}   {:.0f} frames a second'.format(
            way, Clock.get_fps())


if __name__ == '__main__':
    Parallax().run()
