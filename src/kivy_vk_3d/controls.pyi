"""
Camera controls
===============

:class:`OrbitControl` moves a camera round what it looks at, by touch and
mouse. A :class:`~kivy_vk_3d.view.View3D` has one; a widget of one's own
hands it its touches::

    class Mine(Widget):
        def on_touch_down(self, touch):
            return self.controls.on_touch_down(self, touch)

        def on_touch_move(self, touch):
            return self.controls.on_touch_move(self, touch)

        def on_touch_up(self, touch):
            return self.controls.on_touch_up(self, touch)

======================================  ==================================
One finger, or the left button          round what is looked at
Right or middle button, or two fingers  what is looked at moves
Wheel, or two fingers apart, together   nearer, further
======================================  ==================================

The camera is the scene's: moving it draws the scene again.
"""

from kivy.input.motionevent import MotionEvent
from kivy.uix.widget import Widget

from kivy_vk_3d.scene import Camera

__all__ = ('OrbitControl', )

Vector = tuple[float, float, float]


class OrbitControl:
    """A camera on a ball round its target.

    :Parameters:
        `camera`: Camera
        `rotate_speed`: float, defaults to 0.4
            Degrees for each pixel.
        `zoom_speed`: float, defaults to 1.1
            What the distance is multiplied or divided by at each step of
            the wheel.
        `min_distance`, `max_distance`: float
            How near and how far the camera goes.
        `min_elevation`, `max_elevation`: float, default to -89 and 89
            How far under and over its target the camera goes, in
            degrees.
    """

    camera: Camera
    rotate_speed: float
    zoom_speed: float
    min_distance: float
    max_distance: float
    min_elevation: float
    max_elevation: float

    enabled: bool
    """False: touches are left to whoever else wants them."""

    target: Vector
    """What the camera looks at and goes round."""

    distance: float
    """From the target to the camera."""

    azimuth: float
    """Degrees round the target: 0 is on its +z side, 90 on its +x."""

    elevation: float
    """Degrees above the target's height."""

    def __init__(
        self, camera: Camera, *, rotate_speed: float = .4,
        zoom_speed: float = 1.1, min_distance: float = .01,
        max_distance: float = 1e6, min_elevation: float = -89.,
        max_elevation: float = 89.
    ) -> None: ...

    def sync(self) -> None:
        """Takes :attr:`target`, :attr:`distance`, :attr:`azimuth` and
        :attr:`elevation` from where the camera is. A touch that starts
        does it by itself, so a camera that was put elsewhere in between
        (``camera.frame()``, say) is moved from where it is; call it
        before setting one of the four oneself."""

    def apply(self) -> None:
        """Puts the camera where the four say, within the limits. Call it
        after setting one of them."""

    def rotate(self, dx: float, dy: float) -> None:
        """Round the target by a movement of `dx`, `dy` pixels: what is
        looked at follows the pointer."""

    def zoom(self, factor: float) -> None:
        """The distance times `factor`: under 1 is nearer. Of a camera
        that is orthographic, the height it shows instead."""

    def pan(self, dx: float, dy: float, height: float) -> None:
        """Moves the target with the pointer by `dx`, `dy` pixels, in a
        view that is `height` pixels high."""

    def on_touch_down(self, widget: Widget, touch: MotionEvent) -> bool:
        """True when the touch is on `widget` and was taken."""

    def on_touch_move(self, widget: Widget, touch: MotionEvent) -> bool: ...

    def on_touch_up(self, widget: Widget, touch: MotionEvent) -> bool: ...
