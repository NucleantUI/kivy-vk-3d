from pyspirv import *
from kivy_vk_3d_shaders import Placement, Surface, place, lit


# A material of the example's own: squares of two colours, lit by the
# scene's light. main.py packs the input: three float4, 48 bytes.
class Checker:
    first: float4
    second: float4
    squares: float4   # x: how many squares across the surface


# Where the scene puts each vertex of the mesh: place() does what a
# material's vertex stage usually does.
def vertex(position: float3, normal: float3, texcoord: float2, color: float4, placement: Placement) -> Surface:
    return place(position, normal, texcoord, color, placement)


def fragment(s: Surface, checker: Checker) -> float4:
    cell = floor(s.uv * checker.squares.x)
    odd = fract((cell.x + cell.y) * 0.5) * 2.0
    rgb = mix(checker.first.rgb, checker.second.rgb, odd)
    return float4(rgb * s.color.rgb * lit(s), 1.0)
