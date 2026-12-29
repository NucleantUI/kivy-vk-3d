from pyspirv import *
from .surface import Surface, height_slope, leaning, lit_along, map_slope, sunk, toward_eye


# What the materials that come with the library are told about a surface.
# kivy_vk_3d.Look packs it.
class Look:
    emissive: float4   # rgb: the light the surface gives off by itself
    alpha: float4      # x: 1 when the surface is blended. y: the alpha below which it is not painted (0: none)
    bumps: float4      # x: how much of the normal map is taken (0: there is none). y: how high white is over black in the height map, in the world's units (0: there is none). z: in how many steps the eye's line is followed into the height map (0: it is not)


# What `textured` and `relief` paint. The first is the colour: the texture
# times the colour, in the scene's light, and the light the surface gives
# off by itself where `emissive` says it does (everywhere, when no picture
# is set for it). The second is how far under the mesh that was found, in
# the units of the world: 0 unless the height map has parallax.
#
# `normal` is a normal map and `height` a height map (white is high): the
# surface is lit as if it had the bumps they describe. Where the look says
# so, the height map has parallax too: every picture is read where the
# eye's line meets its heights, not where it meets the mesh.
def shaded(s: Surface, albedo: Texture, emissive: Texture, normal: Texture, height: Texture,
           look: Look) -> tuple[float4, float]:
    # How fast the texture goes by, from one pixel to the next: which of
    # its mipmaps to read. Taken before anything is thrown away.
    dx = dfdx(s.uv)
    dy = dfdy(s.uv)
    # The bumps, which ask the same of the surface: before that too.
    n = toward_eye(s)
    uv = s.uv
    under = 0.0
    if look.bumps.x != 0.0 or look.bumps.y != 0.0:
        slope = float3(0.0)
        if look.bumps.y != 0.0:
            if look.bumps.z != 0.0:
                found = sunk(s, height, look.bumps.y, look.bumps.z)
                uv = found.xy
                under = found.z * abs(look.bumps.y)
            here = height(uv, dx, dy).r
            slope += height_slope(
                s, (height(uv + dx, dx, dy).r - here) * look.bumps.y,
                (height(uv + dy, dx, dy).r - here) * look.bumps.y)
        if look.bumps.x != 0.0:
            slope += map_slope(s, normal(uv, dx, dy).rgb, look.bumps.x)
        n = leaning(s, slope)
    base = albedo(uv, dx, dy) * s.color
    # A cutoff: what is under it is not there, and hides nothing.
    if base.a < look.alpha.y:
        discard()
    rgb = base.rgb * lit_along(s, n) + look.emissive.rgb * emissive(uv, dx, dy).rgb
    # What is not blended is written as it is, and has no holes.
    return float4(rgb, mix(1.0, base.a, look.alpha.x)), under
