from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex
from kivy_vk_3d.shaders.look import Look


# The texture times the colour, whatever the light: a screen, a sign, a sky.
# `emissive` says where the look's emissive colour is added (everywhere,
# when no picture is set for it). What is not lit has no bumps: nothing
# here reads the look's.
def fragment(s: Surface, albedo: Texture, emissive: Texture, look: Look) -> float4:
    # How fast the texture goes by, from one pixel to the next: which of
    # its mipmaps to read. Taken before anything is thrown away.
    dx = dfdx(s.uv)
    dy = dfdy(s.uv)
    base = albedo(s.uv, dx, dy) * s.color
    # A cutoff: what is under it is not there, and hides nothing.
    if base.a < look.alpha.y:
        discard()
    return float4(base.rgb + look.emissive.rgb * emissive(s.uv, dx, dy).rgb, mix(1.0, base.a, look.alpha.x))
