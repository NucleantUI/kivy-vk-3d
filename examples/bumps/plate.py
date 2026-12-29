"""The least there is to bumps: one flat rectangle and a picture of heights.

    uv run python examples/bumps/plate.py

The rectangle is two triangles that face the camera. What stands out of it
is a picture in greys, white for high, that skia-python draws (with
kivy-vk-skia installed: ``uv sync --group skia``; without it, Kivy's own
instructions draw a plainer one). The material is the library's
``'textured'`` with that picture as its texture ``height``.

The light comes from where the pointer is: move it round the window, and
every bump has its bright side towards it. Drag turns the plate.
"""

from __future__ import annotations

import kivy_vk  # noqa: F401  before anything of Kivy that opens the window

from kivy.app import App  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.graphics import Color, Ellipse, Fbo, Rectangle  # noqa: E402
from kivy.uix.floatlayout import FloatLayout  # noqa: E402
from kivy.uix.label import Label  # noqa: E402

from kivy_vk_3d import Geometry, Look, Material, View3D  # noqa: E402

#: The picture of heights, in pixels, for a plate 3 wide and 2 high.
SIZE: tuple[int, int] = (768, 512)


def skia_heights() -> object | None:
    # What stands out of the plate, as skia-python draws it. None without
    # kivy-vk-skia.
    try:
        import skia
        from kivy_vk_skia import SkiaPyCanvas
    except ImportError:
        return None

    class Heights(SkiaPyCanvas):
        def on_first_draw(self) -> None:
            width, height = self.surface_size
            canvas = self.canvas

            def grey(level: int, soft: float, **more: object) -> object:
                # A height, and how gently the surface comes up to it: a
                # blurred edge is a slope, a sharp one a step.
                return skia.Paint(
                    Color=skia.Color(level, level, level), AntiAlias=True,
                    MaskFilter=skia.MaskFilter.MakeBlur(
                        skia.kNormal_BlurStyle, soft), **more)

            canvas.clear(skia.Color(60, 60, 60))
            # A frame that stands out, and a panel pressed in.
            canvas.drawRoundRect(
                skia.Rect.MakeXYWH(
                    width * .05, height * .07, width * .9, height * .86),
                30, 30, grey(255, 5., Style=skia.Paint.kStroke_Style,
                             StrokeWidth=22))
            canvas.drawRoundRect(
                skia.Rect.MakeXYWH(
                    width * .12, height * .5, width * .76, height * .3),
                16, 16, grey(0, 4.))
            # Letters that stand out, and rivets: half balls.
            font = skia.Font(skia.Typeface(''), height * .24)
            font.setEmbolden(True)
            text = 'BUMPS'
            canvas.drawString(
                text, (width - font.measureText(text)) * .5, height * .4,
                font, grey(230, 2.5))
            for rivet in range(7):
                canvas.drawCircle(
                    width * (.2 + rivet * .1), height * .65, 16,
                    grey(255, 7.))

    return Heights(rect=(0, 0, *SIZE))


def kivy_heights() -> Fbo:
    # A plainer picture by Kivy's own instructions: steps, no slopes.
    width, height = SIZE
    fbo = Fbo(size=SIZE)
    with fbo:
        Color(.24, .24, .24, 1.)
        Rectangle(pos=(0, 0), size=SIZE)
        Color(1., 1., 1., 1.)
        for rivet in range(7):
            Ellipse(
                pos=(width * (.2 + rivet * .1) - 22, height * .5 - 22),
                size=(44, 44))
    fbo.draw()
    return fbo


class Plate(App):
    def build(self) -> FloatLayout:
        root = FloatLayout()
        self.view = view = View3D(background_color=(.07, .08, .1, 1.))
        scene = view.scene
        root.add_widget(view)
        scene.ambient = .1

        heights = skia_heights()
        if heights is not None:
            # A canvas is a picture of the scene's: drawn before it.
            scene.add(heights)
        # White is .04 over black: the plate is 3 wide.
        steel = Material(
            'textured', color=(.62, .66, .72, 1.), input=Look(height=.04),
            textures={'height': heights if heights is not None
                      else kivy_heights().texture})
        scene.place(Geometry.plane(3., 2.), material=steel, name='plate')

        scene.camera.position = (0., 0., 3.6)
        scene.camera.look_at((0., 0., 0.))
        scene.light_direction = (.6, -.5, -1.)

        root.add_widget(Label(
            text='The light comes from where the pointer is',
            size_hint=(1., None), height=36, pos_hint={'top': 1.}))
        Window.bind(mouse_pos=self.aim)
        return root

    def aim(self, window: object, position: tuple[float, float]) -> None:
        # From the pointer, a little in front of the plate, to its middle.
        across = position[0] / max(Window.width, 1) * 2. - 1.
        along = position[1] / max(Window.height, 1) * 2. - 1.
        self.view.scene.light_direction = (-across, -along, -.45)


if __name__ == '__main__':
    Plate().run()
