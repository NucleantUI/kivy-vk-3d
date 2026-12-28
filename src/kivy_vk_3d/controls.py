# Docstrings: controls.pyi.

from __future__ import annotations

from math import asin, atan2, cos, degrees, hypot, radians, sin, sqrt, tan
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kivy.input.motionevent import MotionEvent
    from kivy.uix.widget import Widget

    from kivy_vk_3d.scene import Camera

__all__ = ('OrbitControl', )

Vector = tuple[float, float, float]


class OrbitControl:
    def __init__(
            self, camera: Camera, *, rotate_speed: float = .4,
            zoom_speed: float = 1.1, min_distance: float = .01,
            max_distance: float = 1e6, min_elevation: float = -89.,
            max_elevation: float = 89.) -> None:
        self.camera = camera
        self.rotate_speed = rotate_speed
        self.zoom_speed = zoom_speed
        self.min_distance = min_distance
        self.max_distance = max_distance
        self.min_elevation = min_elevation
        self.max_elevation = max_elevation
        self.enabled = True
        self.target: Vector = (0., 0., 0.)
        self.distance = 1.
        self.azimuth = 0.
        self.elevation = 0.
        # The touches that are on the widget, by their uid: where each is.
        self._touches: dict[int, tuple[float, float]] = {}
        self.sync()

    def sync(self) -> None:
        camera = self.camera
        self.target = camera.target
        x, y, z = (
            camera.position[axis] - self.target[axis] for axis in range(3))
        self.distance = max(sqrt(x * x + y * y + z * z), 1e-9)
        self.elevation = degrees(asin(max(-1., min(1., y / self.distance))))
        self.azimuth = degrees(atan2(x, z))

    def apply(self) -> None:
        self.distance = max(
            self.min_distance, min(self.max_distance, self.distance))
        self.elevation = max(
            self.min_elevation, min(self.max_elevation, self.elevation))
        up, around = radians(self.elevation), radians(self.azimuth)
        camera = self.camera
        camera.position = (
            self.target[0] + self.distance * cos(up) * sin(around),
            self.target[1] + self.distance * sin(up),
            self.target[2] + self.distance * cos(up) * cos(around))
        camera.target = self.target

    def rotate(self, dx: float, dy: float) -> None:
        # What is looked at follows the pointer: the camera goes the other
        # way round it.
        self.azimuth -= dx * self.rotate_speed
        self.elevation -= dy * self.rotate_speed
        self.apply()

    def zoom(self, factor: float) -> None:
        if self.camera.orthographic:
            self.camera.height = self.camera.height * factor
        else:
            self.distance *= factor
        self.apply()

    def pan(self, dx: float, dy: float, height: float) -> None:
        # By as much of the world as the pixels are where the target is.
        camera = self.camera
        if camera.orthographic:
            seen = camera.height
        else:
            seen = 2. * self.distance * tan(radians(camera.fov) * .5)
        each = seen / max(height, 1.)
        up, around = radians(self.elevation), radians(self.azimuth)
        right = (cos(around), 0., -sin(around))
        above = (
            -sin(up) * sin(around), cos(up), -sin(up) * cos(around))
        self.target = tuple(
            self.target[axis]
            - right[axis] * dx * each - above[axis] * dy * each
            for axis in range(3))
        self.apply()

    def on_touch_down(self, widget: Widget, touch: MotionEvent) -> bool:
        if not self.enabled or not widget.collide_point(*touch.pos):
            return False
        if not self._touches:
            # From where the camera is: it may have been put elsewhere
            # since the last touch.
            self.sync()
        if touch.is_mouse_scrolling:
            if touch.button == 'scrolldown':
                self.zoom(1. / self.zoom_speed)
            elif touch.button == 'scrollup':
                self.zoom(self.zoom_speed)
            return True
        touch.grab(widget)
        self._touches[touch.uid] = touch.pos
        return True

    def on_touch_move(self, widget: Widget, touch: MotionEvent) -> bool:
        if touch.grab_current is not widget or \
                touch.uid not in self._touches:
            return False
        before = dict(self._touches)
        self._touches[touch.uid] = touch.pos
        if len(self._touches) == 1:
            if getattr(touch, 'button', 'left') in ('right', 'middle'):
                self.pan(touch.dx, touch.dy, widget.height)
            else:
                self.rotate(touch.dx, touch.dy)
            return True
        # Two fingers: apart or together is nearer or further, and
        # together across the widget moves what is looked at.
        others = [uid for uid in self._touches if uid != touch.uid]
        other = self._touches[others[0]]
        was = hypot(
            before[touch.uid][0] - other[0], before[touch.uid][1] - other[1])
        now = hypot(touch.x - other[0], touch.y - other[1])
        if was > 1. and now > 1.:
            self.zoom(was / now)
        self.pan(touch.dx * .5, touch.dy * .5, widget.height)
        return True

    def on_touch_up(self, widget: Widget, touch: MotionEvent) -> bool:
        if touch.grab_current is not widget:
            return False
        touch.ungrab(widget)
        self._touches.pop(touch.uid, None)
        return True
