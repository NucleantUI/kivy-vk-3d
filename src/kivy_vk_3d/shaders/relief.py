from pyspirv import *
from kivy_vk_3d.shaders import Painted, Placement, Surface, depth_under, vertex
from kivy_vk_3d.shaders.look import Look, shaded


# What `textured` paints, at the depth of what it shows: where a height map
# has parallax, a pixel lies as far under the mesh as its heights say, so
# what stands in a hollow is hidden by what rises in front of it, and two
# such surfaces meet where their heights meet.
#
# It is a material of its own because a shader that says how deep its
# pixels are is run for pixels that end up hidden as well.
def fragment(s: Surface, albedo: Texture, emissive: Texture, normal: Texture, height: Texture, look: Look,
             placement: Placement) -> Painted:
    color, under = shaded(s, albedo, emissive, normal, height, look)
    return Painted(color, depth_greater=depth_under(s, placement, under))
