"""
The widget
==========

A scene in Kivy's widget tree: it is drawn where the widget is, at the
widget's size, and its camera goes round by touch. Everything else of
Kivy goes over and under it as over any widget::

    import kivy_vk  # before anything of Kivy that opens the window
    from kivy.app import App
    from kivy.uix.floatlayout import FloatLayout
    from kivy.uix.label import Label
    from kivy_vk_3d import View3D, load


    class Viewer(App):
        def build(self):
            root = FloatLayout()
            view = View3D(background_color=(.1, .1, .12, 1))
            view.scene.place(load('duck.glb'))
            view.scene.frame()
            root.add_widget(view)
            root.add_widget(Label(text='A duck', size_hint=(1, .1)))
            return root


    Viewer().run()

In kv, after ``#:import View3D kivy_vk_3d.View3D`` or a
``Factory.register``.
"""

from kivy.input.motionevent import MotionEvent
from kivy.uix.widget import Widget

from kivy_vk_3d.controls import OrbitControl
from kivy_vk_3d.scene import Scene3D

__all__ = ('View3D', )


class View3D(Widget):
    """A widget that shows a :class:`~kivy_vk_3d.scene.Scene3D`."""

    background_color: tuple[float, float, float, float]
    """What is behind the scene: a ColorProperty, defaults to
    (0, 0, 0, 0), which lets the widgets under it show through where
    the scene draws nothing."""

    interactive: bool
    """Whether touches move the camera: a BooleanProperty, defaults to
    True."""

    scene: Scene3D
    """The scene. Its rectangle follows the widget."""

    controls: OrbitControl
    """What moves the scene's camera by touch, from wherever the camera
    is when the touch starts."""

    def __init__(self, **kwargs: object) -> None: ...

    def on_touch_down(self, touch: MotionEvent) -> bool: ...

    def on_touch_move(self, touch: MotionEvent) -> bool: ...

    def on_touch_up(self, touch: MotionEvent) -> bool: ...
