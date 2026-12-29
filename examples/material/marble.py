from pyspirv import *
from kivy_vk_3d_shaders import Placement, Surface, place, lit


# What main.py packs: 8 floats.
class Marble:
    vein: float4    # rgb: the colour of the veins. a: how strong they are
    scale: float4   # x: how many veins. y: how far they have drifted


def vertex(position: float3, normal: float3, texcoord: float2, color: float4,
           placement: Placement) -> Surface:
    return place(position, normal, texcoord, color, placement)


# Veins through the stone, by where the surface is in the world: they run
# on from one object into the next.
def fragment(s: Surface, marble: Marble) -> float4:
    wave = s.world.x * marble.scale.x + sin(s.world.y * 3.0 + marble.scale.y) * 2.0 + s.world.z * 1.7
    veins = pow(0.5 + 0.5 * sin(wave), 6.0)
    base = mix(s.color.rgb, marble.vein.rgb, veins * marble.vein.a)
    return float4(base * lit(s), 1.0)
