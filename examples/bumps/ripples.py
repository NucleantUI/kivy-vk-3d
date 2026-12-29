from pyspirv import *


# A wave that goes out from where a drop fell, lower the further it is.
def drop(p: float2, at: float2, time: float) -> float:
    far = length(p - at)
    return sin(far * 46.0 - time * 5.0) / (1.0 + far * 7.0)


# A picture of heights, not of colours: white is high, black is low, and
# grey is the water at rest. It paints a plane of kivy-vk's, which a
# material takes as its `height`.
def main(uv: float2, time: float) -> float4:
    high = drop(uv, float2(0.3, 0.36), time) + drop(uv, float2(0.74, 0.62), time * 1.15)
    grey = 0.5 + 0.25 * high
    return float4(grey, grey, grey, 1.0)
