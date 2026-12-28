from pyspirv import *


# What the scene tells the vertex stage of a material at every draw. The
# library writes it: kivy_vk_3d/scene.pxd has the same fields in the same
# order. Change the two together.
class Placement:
    view_projection: float4x4   # the world into clip space, y up and depth from 0 to 1
    model: float4x4             # the mesh into the world
    normal: float4x4            # the same for normals: the inverse of `model`, transposed
    color: float4               # the material's colour
    light: float4               # xyz: towards the light, 1 long. w: the light there is without it
    eye: float4                 # xyz: where the camera is, in the world


# What the fragment stage of a material is told about the surface it
# paints: what its vertex stage returns.
class Surface:
    position: float4
    uv: float2        # the model's texture coordinate; (0, 0) is the bottom left of the picture
    normal: float3    # in the world, not 1 long: see toward_eye()
    world: float3     # where the surface is, in the world
    color: float4     # the vertex's colour times the material's
    light: float4     # xyz: towards the light, 1 long. w: the light there is without it
    eye: float3       # where the camera is, in the world


# A vertex as a mesh has it, where the scene puts it: what a material's
# `vertex` returns, unless it has something of its own to do first.
#
#     def vertex(position: float3, normal: float3, texcoord: float2, color: float4,
#                placement: Placement) -> Surface:
#         return place(position, normal, texcoord, color, placement)
#
# `texcoord` is as a glTF file has it, (0, 0) at the top left of the image.
def place(position: float3, normal: float3, texcoord: float2, color: float4, placement: Placement) -> Surface:
    world = placement.model * float4(position, 1.0)
    return Surface(placement.view_projection * world, uv=float2(texcoord.x, 1.0 - texcoord.y),
                   normal=(placement.normal * float4(normal, 0.0)).xyz, world=world.xyz,
                   color=color * placement.color, light=placement.light, eye=placement.eye.xyz)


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
