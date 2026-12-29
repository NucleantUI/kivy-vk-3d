from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex, lit


# A material of the example's own: squares of two colours, lit by the
# scene's light. main.py packs the input: three float4, 48 bytes.
class Checker:
    first: float4
    second: float4
    squares: float4   # x: how many squares across the surface


# The vertex stage is the library's, imported above: it puts each vertex
# of the mesh where the scene has it. Only the painting is written here.
def fragment(s: Surface, checker: Checker) -> float4:
    cell = floor(s.uv * checker.squares.x)
    odd = fract((cell.x + cell.y) * 0.5) * 2.0
    rgb = mix(checker.first.rgb, checker.second.rgb, odd)
    return float4(rgb * s.color.rgb * lit(s), 1.0)
