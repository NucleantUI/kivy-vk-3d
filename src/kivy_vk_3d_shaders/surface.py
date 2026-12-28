from pyspirv import *


# What the fragment stage of a material is told about the surface it
# paints. The library's vertex stage (kivy_vk_3d/shaders/mesh.vert) writes
# these fields at these places: change the two together.
class Surface:
    position: float4
    uv: float2        # the model's texture coordinate; (0, 0) is the bottom left of the picture
    normal: float3    # in the world, not 1 long: see toward_eye()
    world: float3     # where the surface is, in the world
    color: float4     # the vertex's colour times the material's
    light: float4     # xyz: towards the light, 1 long. w: the light there is without it
    eye: float3       # where the camera is, in the world


# What a material's `vertex` returns. It stands in: the library places the
# vertices itself, and only the class it returns matters.
def unplaced() -> Surface:
    return Surface(float4(0.0, 0.0, 0.0, 1.0), uv=float2(0.0), normal=float3(0.0, 0.0, 1.0), world=float3(0.0),
                   color=float4(1.0), light=float4(0.0, 1.0, 0.0, 1.0), eye=float3(0.0))


# The surface's normal, 1 long, on the side the camera sees: the back of a
# surface that is drawn from both sides is lit as a front.
def toward_eye(s: Surface) -> float3:
    n = normalize(s.normal)
    if dot(n, s.eye - s.world) < 0.0:
        n = -n
    return n


# How much light reaches the surface, from the light there is without the
# scene's light (in its shadow) up to 1 (facing it).
def lit(s: Surface) -> float:
    return s.light.w + (1.0 - s.light.w) * max(dot(toward_eye(s), s.light.xyz), 0.0)
