from pyspirv import *


# A picture that a shader makes and that moves: waves of two colours. It
# paints a plane of kivy-vk's, which a material takes as its texture.
def main(uv: float2, time: float) -> float4:
    p = uv * 2.0 - 1.0
    wave = sin(p.x * 6.0 + time) + sin(p.y * 5.0 - time * 1.3) + sin(length(p) * 9.0 - time * 2.0)
    shade = 0.5 + 0.5 * sin(wave * 1.5)
    rgb = mix(float3(0.05, 0.1, 0.35), float3(1.0, 0.55, 0.1), shade)
    return float4(rgb, 1.0)
