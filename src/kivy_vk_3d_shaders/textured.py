from pyspirv import *
from kivy_vk_3d_shaders import Surface, unplaced, lit


# kivy_vk_3d.Look packs it.
class Look:
    emissive: float4   # rgb: the light the surface gives off by itself
    alpha: float4      # x: 1 when the surface is blended. y: the alpha below which it is not painted (0: none)


def vertex(vertex_index: int, instance_index: int) -> Surface:
    return unplaced()


# The texture times the colour, in the scene's light, and the light the
# surface gives off by itself where `emissive` says it does (everywhere,
# when no picture is set for it). What a loaded model is painted with.
def fragment(s: Surface, albedo: Texture, emissive: Texture, look: Look) -> float4:
    base = albedo(s.uv) * s.color
    rgb = base.rgb * lit(s) + look.emissive.rgb * emissive(s.uv).rgb
    alpha = base.a
    if look.alpha.y > 0.0:
        # A cutoff: what is under it is not there, the rest is all there.
        if alpha < look.alpha.y:
            alpha = 0.0
        else:
            alpha = 1.0
    # What is not blended is written as it is, and has no holes.
    alpha = mix(1.0, alpha, look.alpha.x)
    return float4(rgb, alpha)
