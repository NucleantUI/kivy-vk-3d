from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex
from kivy_vk_3d.shaders.look import Look, shaded


# The texture times the colour, in the scene's light, with the bumps of a
# normal map and of a height map: what a loaded model is painted with.
# look.py has all of it.
#
# A height map with parallax shows what the eye's line meets in it, at the
# depth of the mesh: `relief` is the same with the depth of what it shows.
def fragment(s: Surface, albedo: Texture, emissive: Texture, normal: Texture, height: Texture, look: Look) -> float4:
    return shaded(s, albedo, emissive, normal, height, look)[0]
