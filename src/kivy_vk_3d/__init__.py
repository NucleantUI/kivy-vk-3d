# Docstrings: __init__.pyi.
#
# `import kivy_vk` comes first in an app, before anything else of Kivy:
# it hands Kivy the window this library draws in.

from __future__ import annotations

from kivy_vk_3d.scene import (
    SHIPPED_SHADERS, Camera, Geometry, Look, Material, Node, Scene3D)
from kivy_vk_3d.model import Model, load
from kivy_vk_3d.controls import OrbitControl

__all__ = (
    'Camera', 'Geometry', 'Look', 'Material', 'Model', 'Node',
    'OrbitControl', 'Scene3D', 'View3D', 'SHIPPED_SHADERS', 'load')

__version__ = '0.1.0'


def __getattr__(name: str) -> object:
    # The widget is Kivy's uix, which makes the window when it is imported:
    # whoever only loads a file or draws into an Fbo does not need one yet.
    if name == 'View3D':
        from kivy_vk_3d.view import View3D
        return View3D
    raise AttributeError(
        'module {!r} has no attribute {!r}'.format(__name__, name))
