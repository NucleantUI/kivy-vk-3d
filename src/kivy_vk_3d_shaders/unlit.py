from pyspirv import *
from kivy_vk_3d_shaders import Surface, unplaced


# kivy_vk_3d.Look packs it.
class Look:
    emissive: float4   # rgb: added to the colour
    alpha: float4      # x: 1 when the surface is blended. y: the alpha below which it is not painted (0: none)


def vertex(vertex_index: int, instance_index: int) -> Surface:
    return unplaced()


# The texture times the colour, whatever the light: a screen, a sign, a sky.
# `emissive` says where the look's emissive colour is added (everywhere,
# when no picture is set for it).
def fragment(s: Surface, albedo: Texture, emissive: Texture, look: Look) -> float4:
    base = albedo(s.uv) * s.color
    alpha = base.a
    if look.alpha.y > 0.0:
        # A cutoff: what is under it is not there, the rest is all there.
        if alpha < look.alpha.y:
            alpha = 0.0
        else:
            alpha = 1.0
    alpha = mix(1.0, alpha, look.alpha.x)
    return float4(base.rgb + look.emissive.rgb * emissive(s.uv).rgb, alpha)
