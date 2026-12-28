# What a material's shader imports. This package is PySpirv, not Python:
# every file in it is written in the subset PySpirv compiles, and it is
# declared under the `pyspirv.modules` entry point so that an app's shaders
# find it where kivy-vk-3d is installed.
#
#     from pyspirv import *
#     from kivy_vk_3d_shaders import Placement, Surface, place, lit

from .surface import Placement, Surface, lit, place, toward_eye

__all__ = ["Placement", "Surface", "lit", "place", "toward_eye"]
