# What a material's shader imports. This package is PySpirv, not Python:
# every file in it is written in the subset PySpirv compiles, and it is
# declared under the `pyspirv.modules` entry point so that an app's shaders
# find it where kivy-vk-3d is installed.
#
#     from pyspirv import *
#     from kivy_vk_3d.shaders import Surface, vertex, lit
#
# surface.py says what each of them is. look.py has what the materials that
# come with the library are made of.

from .surface import (
    STEPS, Painted, Placement, Surface, bumped, depth_under, height_slope, leaning, line_from, line_of_sight, lit,
    lit_along, map_slope, mapped, met, place, steps_along, sunk, sunk_in, toward_eye, vertex)

__all__ = [
    "STEPS", "Painted", "Placement", "Surface", "bumped", "depth_under", "height_slope", "leaning", "line_from",
    "line_of_sight", "lit", "lit_along", "map_slope", "mapped", "met", "place", "steps_along", "sunk", "sunk_in",
    "toward_eye", "vertex"]
