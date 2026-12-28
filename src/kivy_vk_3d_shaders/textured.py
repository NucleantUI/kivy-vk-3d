from pyspirv import *
from kivy_vk_3d_shaders import Placement, Surface, place, lit


# kivy_vk_3d.Look packs it.
class Look:
    emissive: float4   # rgb: the light the surface gives off by itself
    alpha: float4      # x: 1 when the surface is blended. y: the alpha below which it is not painted (0: none)


def vertex(position: float3, normal: float3, texcoord: float2, color: float4, placement: Placement) -> Surface:
    return place(position, normal, texcoord, color, placement)


# The texture times the colour, in the scene's light, and the light the
# surface gives off by itself where `emissive` says it does (everywhere,
# when no picture is set for it). What a loaded model is painted with.
def fragment(s: Surface, albedo: Texture, emissive: Texture, look: Look) -> float4:
    # How fast the texture goes by, from one pixel to the next: which of
    # its mipmaps to read. Taken before anything is thrown away.
    dx = dfdx(s.uv)
    dy = dfdy(s.uv)
    base = albedo(s.uv, dx, dy) * s.color
    # A cutoff: what is under it is not there, and hides nothing.
    if base.a < look.alpha.y:
        discard()
    rgb = base.rgb * lit(s) + look.emissive.rgb * emissive(s.uv, dx, dy).rgb
    # What is not blended is written as it is, and has no holes.
    return float4(rgb, mix(1.0, base.a, look.alpha.x))
