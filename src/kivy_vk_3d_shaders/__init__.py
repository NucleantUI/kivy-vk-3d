# What a material's shader imports. This package is PySpirv, not Python:
# every file in it is written in the subset PySpirv compiles, and it is
# declared under the `pyspirv.modules` entry point so that an app's shaders
# find it where kivy-vk-3d is installed.
#
#     from pyspirv import *
#     from kivy_vk_3d_shaders import Surface, unplaced, lit

from .surface import Surface, lit, toward_eye, unplaced

__all__ = ["Surface", "lit", "toward_eye", "unplaced"]
