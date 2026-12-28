# kivy_vk_3d.View3D: the widget with a scene in it, in the window, and the
# pointer that moves its camera.

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from kivy_vk_3d import Geometry, Material, OrbitControl, Scene3D, View3D

from helpers import BLACK, BLUE, RED, Pixel, near

if TYPE_CHECKING:
    from kivy.core.window import WindowBase
    from kivy.uix.widget import Widget


@pytest.fixture(autouse=True)
def window() -> WindowBase:
    from kivy.base import EventLoop
    EventLoop.ensure_window()
    return EventLoop.window


class Touch:
    """What a widget is handed of a finger or the mouse, as far as the
    control reads it."""

    def __init__(self, uid: int, x: float, y: float,
                 button: str = 'left') -> None:
        self.uid = uid
        self.x, self.y = x, y
        self.dx = self.dy = 0.
        self.button = button
        self.is_mouse_scrolling = button.startswith('scroll')
        self.grab_current: Widget | None = None
        self.grabbed: list[Widget] = []

    @property
    def pos(self) -> tuple[float, float]:
        return self.x, self.y

    def grab(self, widget: Widget) -> None:
        self.grabbed.append(widget)

    def ungrab(self, widget: Widget) -> None:
        self.grabbed.remove(widget)

    def move(self, widget: Widget, x: float, y: float) -> bool:
        # As Kivy hands a touch that a widget grabbed back to it.
        self.dx, self.dy = x - self.x, y - self.y
        self.x, self.y = x, y
        self.grab_current = widget
        try:
            return widget.on_touch_move(self)
        finally:
            self.grab_current = None

    def up(self, widget: Widget) -> bool:
        self.grab_current = widget
        try:
            return widget.on_touch_up(self)
        finally:
            self.grab_current = None


def test_a_view_in_the_window(window: WindowBase) -> None:
    def presented(*places: tuple[float, float]) -> list[Pixel]:
        # What the window hands to the display, at places given as parts
        # of its width and of its height from the top.
        surface = window._win.surface
        surface.capture_next_present()
        window.dispatch('on_draw')
        window.dispatch('on_flip')
        image = surface.captured()
        if image is None:
            pytest.skip('the swapchain cannot be read back here')
        width, height, pixels = image
        found = []
        for across, down in places:
            start = (int(height * down) * width + int(width * across)) * 4
            found.append(tuple(pixels[start:start + 4]))
        return found

    # What the tests before this one left on the window is set aside.
    others = list(window.children)
    colour = window.clearcolor
    for other in others:
        window.remove_widget(other)
    window.clearcolor = (0, 0, 0, 1)
    view = View3D(
        size_hint=(None, None), pos=(0, 0),
        size=(window.width / 2., window.height / 2.),
        background_color=(0., 0., 1., 1.))
    assert isinstance(view.scene, Scene3D)
    assert isinstance(view.controls, OrbitControl)
    assert view.controls.camera is view.scene.camera
    view.scene.place(Geometry.box(1.), material=Material(
        'unlit', color=(1., 0., 0., 1.)))
    view.scene.camera.position = (0., 0., 4.)
    window.add_widget(view)
    try:
        # The bottom left quarter of the window: the box in its middle,
        # the widget's own colour round it, and the window elsewhere.
        assert view.scene.rect == (0., 0., *view.size)
        middle, corner, elsewhere = presented(
            (.25, .75), (.03, .97), (.75, .25))
        assert near(middle, RED) and near(corner, BLUE)
        assert near(elsewhere, BLACK)

        # The scene goes where the widget goes.
        view.pos = (window.width / 2., window.height / 2.)
        assert view.scene.rect == (*view.pos, *view.size)
        middle, corner, elsewhere = presented(
            (.75, .25), (.97, .03), (.25, .75))
        assert near(middle, RED) and near(corner, BLUE)
        assert near(elsewhere, BLACK)

        # And is as large as the widget is.
        view.pos = (0, 0)
        view.size = (window.width, window.height)
        middle, corner = presented((.5, .5), (.02, .02))
        assert near(middle, RED) and near(corner, BLUE)
        assert view.scene.image.size[0] >= window.width

        # A colour that lets the window show.
        view.background_color = (0., 0., 0., 0.)
        middle, corner = presented((.5, .5), (.02, .02))
        assert near(middle, RED) and near(corner, BLACK)
    finally:
        window.remove_widget(view)
        for other in reversed(others):
            window.add_widget(other)
        window.clearcolor = colour


def test_the_pointer_moves_the_camera() -> None:
    view = View3D(size_hint=(None, None), pos=(100, 100), size=(400, 200))
    camera = view.scene.camera
    camera.position = (0., 0., 10.)
    view.controls.sync()

    # Outside the widget: not its touch.
    outside = Touch(1, 50., 50.)
    assert not view.on_touch_down(outside)
    assert outside.grabbed == []

    # One finger across the widget turns the camera round what it looks
    # at, and keeps it as far away.
    touch = Touch(2, 200., 200.)
    assert view.on_touch_down(touch)
    assert touch.grabbed == [view]
    assert touch.move(view, 300., 200.)
    assert camera.position[0] < -1. and camera.distance == pytest.approx(10.)
    assert camera.target == (0., 0., 0.)
    assert touch.move(view, 200., 200.)
    assert camera.position == pytest.approx((0., 0., 10.), abs=1e-9)
    assert touch.move(view, 200., 150.)
    assert camera.position[1] > 1.
    touch.move(view, 200., 200.)
    assert touch.up(view)
    assert touch.grabbed == []
    # A touch that is not the widget's is not taken.
    assert not touch.move(view, 300., 300.)

    # The wheel: nearer and further.
    assert view.on_touch_down(Touch(3, 200., 200., 'scrolldown'))
    assert camera.distance < 10.
    nearer = camera.distance
    assert view.on_touch_down(Touch(4, 200., 200., 'scrollup'))
    assert camera.distance == pytest.approx(10.)
    assert nearer == pytest.approx(10. / view.controls.zoom_speed)

    # The right button moves what is looked at, with the camera.
    touch = Touch(5, 200., 200., 'right')
    view.on_touch_down(touch)
    touch.move(view, 250., 200.)
    assert camera.target[0] < 0.
    assert camera.position[0] == pytest.approx(camera.target[0])
    touch.move(view, 200., 200.)
    touch.up(view)
    assert camera.target == pytest.approx((0., 0., 0.), abs=1e-9)

    # Two fingers that go apart: nearer.
    first, second = Touch(6, 200., 200.), Touch(7, 300., 200.)
    view.on_touch_down(first)
    view.on_touch_down(second)
    second.move(view, 400., 200.)
    assert camera.distance == pytest.approx(5., rel=.05)
    first.up(view)
    second.up(view)

    # A camera that was put elsewhere since the last touch is moved from
    # where it is, and not from where the last touch left it.
    camera.position = (0., 0., 30.)
    camera.target = (0., 0., 20.)
    touch = Touch(9, 200., 200.)
    view.on_touch_down(touch)
    touch.move(view, 201., 200.)
    assert camera.target == pytest.approx((0., 0., 20.))
    assert camera.distance == pytest.approx(10.)
    touch.up(view)

    # Switched off, the widget takes no touch.
    view.interactive = False
    assert not view.on_touch_down(Touch(8, 200., 200.))
