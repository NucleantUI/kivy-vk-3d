# Docstrings: view.pyi.

from __future__ import annotations

from typing import TYPE_CHECKING

from kivy.graphics import Color, Rectangle
from kivy.properties import BooleanProperty, ColorProperty
from kivy.uix.widget import Widget

from kivy_vk_3d.controls import OrbitControl
from kivy_vk_3d.scene import Scene3D

if TYPE_CHECKING:
    from kivy.input.motionevent import MotionEvent

__all__ = ('View3D', )


class View3D(Widget):
    background_color = ColorProperty((0., 0., 0., 0.))
    interactive = BooleanProperty(True)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        with self.canvas:
            self._background_color = Color(*self.background_color)
            self._background = Rectangle(pos=self.pos, size=self.size)
        self.scene = Scene3D(rect=(*self.pos, *self.size))
        self.canvas.add(self.scene)
        self.controls = OrbitControl(self.scene.camera)
        self.bind(
            pos=self._placed, size=self._placed,
            background_color=self._painted, interactive=self._enabled)

    def _placed(self, *largs: object) -> None:
        self._background.pos = self.pos
        self._background.size = self.size
        self.scene.rect = (*self.pos, *self.size)

    def _painted(self, *largs: object) -> None:
        self._background_color.rgba = self.background_color

    def _enabled(self, *largs: object) -> None:
        self.controls.enabled = self.interactive

    def on_touch_down(self, touch: MotionEvent) -> bool:
        if super().on_touch_down(touch):
            return True
        return self.controls.on_touch_down(self, touch)

    def on_touch_move(self, touch: MotionEvent) -> bool:
        if self.controls.on_touch_move(self, touch):
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch: MotionEvent) -> bool:
        if self.controls.on_touch_up(self, touch):
            return True
        return super().on_touch_up(touch)
