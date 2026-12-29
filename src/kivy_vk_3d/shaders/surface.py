from pyspirv import *


# How many steps a line is followed into heights at most, unless a material
# says otherwise.
STEPS = 32.0


# What the scene tells a material at every draw: its vertex stage, and its
# fragment stage too when that asks for it. The library writes it:
# kivy_vk_3d/scene.pxd has the same fields in the same order. Change the
# two together.
class Placement:
    view_projection: float4x4   # the world into clip space, y up and depth from 0 to 1
    model: float4x4             # the mesh into the world
    normal: float4x4            # the same for normals: the inverse of `model`, transposed
    color: float4               # the material's colour
    light: float4               # xyz: towards the light, 1 long. w: the light there is without it
    eye: float4                 # xyz: where the camera is, in the world. w: how many pixels wide a point is drawn


# What the fragment stage of a material is told about the surface it
# paints: what its vertex stage returns.
class Surface:
    position: float4
    point_size: float   # how many pixels wide a point is drawn, where the mesh is one of points
    uv: float2        # the model's texture coordinate; (0, 0) is the bottom left of the picture
    normal: float3    # in the world, not 1 long: see toward_eye()
    world: float3     # where the surface is, in the world
    color: float4     # the vertex's colour times the material's
    light: float4     # xyz: towards the light, 1 long. w: the light there is without it
    eye: float3       # where the camera is, in the world


# What the fragment stage of a material returns when it says how deep what
# it painted lies, and not only its colour: see depth_under().
class Painted:
    color: float4
    depth_greater: float   # the depth, which is the mesh's there or further away, never nearer


# A vertex as a mesh has it, where the scene puts it. `texcoord` is as a
# glTF file has it, (0, 0) at the top left of the image.
def place(position: float3, normal: float3, texcoord: float2, color: float4, placement: Placement) -> Surface:
    world = placement.model * float4(position, 1.0)
    return Surface(placement.view_projection * world, point_size=placement.eye.w,
                   uv=float2(texcoord.x, 1.0 - texcoord.y),
                   normal=(placement.normal * float4(normal, 0.0)).xyz, world=world.xyz,
                   color=color * placement.color, light=placement.light, eye=placement.eye.xyz)


# The vertex stage of a material that leaves its mesh where the scene puts
# it, which is nearly every one. A material takes it as it is:
#
#     from kivy_vk_3d.shaders import Surface, vertex
#
# One that has something of its own to do first writes its own `vertex`,
# and calls place() with what it made of the vertex.
def vertex(position: float3, normal: float3, texcoord: float2, color: float4, placement: Placement) -> Surface:
    return place(position, normal, texcoord, color, placement)


# The surface's normal, 1 long, on the side the camera sees: the back of a
# surface that is drawn from both sides is lit as a front.
def toward_eye(s: Surface) -> float3:
    n = normalize(s.normal)
    if dot(n, s.eye - s.world) < 0.0:
        n = -n
    return n


# How much light reaches a surface whose normal is `n` (in the world, 1
# long): from the light there is without the scene's light (in its shadow)
# up to 1 (facing it).
def lit_along(s: Surface, n: float3) -> float:
    return s.light.w + (1.0 - s.light.w) * max(dot(n, s.light.xyz), 0.0)


# The same for the surface as the mesh has it, without bumps.
def lit(s: Surface) -> float:
    return lit_along(s, toward_eye(s))


# Bumps. A surface with bumps is the mesh's, lit as if it leaned: its
# normal is turned, nothing is moved. How much it leans is a slope, an
# arrow in the world that lies in the surface, points the way the surface
# rises and is as long as it rises steeply (1: at 45 degrees). Slopes add
# up: bumps on bumps are the sum of both.
#
# Everything here asks how the surface changes from one pixel to the next
# (dfdx, dfdy), so it is called before a `discard()`, not after it.


# The slope a normal map gives: `lean` is what the map has at s.uv, rgb
# from 0 to 1 as glTF has them (red leans to the right of the picture,
# green to its top, blue is straight out), `strength` how much of its
# leaning is taken (1: all of it).
#
# Which way the picture's right and top are on the surface is worked out
# from how its place and its uv change from one pixel to the next: a mesh
# needs no tangents for it.
def map_slope(s: Surface, lean: float3, strength: float = 1.0) -> float3:
    n = normalize(s.normal)
    across = dfdx(s.world)
    down = dfdy(s.world)
    uv_across = dfdx(s.uv)
    uv_down = dfdy(s.uv)
    a = cross(down, n)
    b = cross(n, across)
    right = a * uv_across.x + b * uv_down.x
    top = a * uv_across.y + b * uv_down.y
    # Both as long as the longer of them is 1, and the right way round
    # whichever way the surface faces and the screen counts its rows.
    size = sign(dot(across, a)) * inversesqrt(max(max(dot(right, right), dot(top, top)), 1e-30))
    t = lean * 2.0 - 1.0
    return (right * t.x + top * t.y) * (-size * strength / max(t.z, 0.001))


# The slope a height gives: `across` and `down` are how much higher the
# surface is one pixel to the right and one pixel further down the screen,
# in the units of the world. For a height `h` worked out in the shader that
# is dfdx(h) and dfdy(h); for one read from a picture, the picture read
# again one pixel on:
#
#     across = (height(s.uv + dfdx(s.uv)).r - height(s.uv).r) * how_high
def height_slope(s: Surface, across: float, down: float) -> float3:
    n = normalize(s.normal)
    world_across = dfdx(s.world)
    world_down = dfdy(s.world)
    a = cross(world_down, n)
    b = cross(n, world_across)
    area = dot(world_across, a)
    return (a * across + b * down) * (sign(area) / max(abs(area), 1e-20))


# The normal of a surface that leans by `slope`, 1 long, on the side the
# camera sees: what lit_along() takes.
def leaning(s: Surface, slope: float3) -> float3:
    n = normalize(s.normal)
    bent = normalize(n - slope)
    if dot(n, s.eye - s.world) < 0.0:
        bent = -bent
    return bent


# The normal of a surface with a normal map on it: see map_slope().
def mapped(s: Surface, lean: float3, strength: float = 1.0) -> float3:
    return leaning(s, map_slope(s, lean, strength))


# The normal of a surface with bumps of a height: see height_slope().
def bumped(s: Surface, across: float, down: float) -> float3:
    return leaning(s, height_slope(s, across, down))


# Parallax mapping. Bumps change the light and nothing else: seen at a
# slant, a surface with bumps is as flat as the mesh. With parallax, a
# pixel shows what the eye's line meets when it is followed down into the
# heights: what stands out hides what is behind it, and goes by faster
# than what lies low when the camera moves.
#
# The top of the heights is where the mesh is, everything else is under
# it. The mesh itself stays as it is, and so does its outline. A material
# whose `fragment` returns a Painted says how deep what it found lies, and
# then it hides, and is hidden, as the heights are: see depth_under().


# How far the texture coordinate goes along a line that comes from `source`
# (a direction in the world, 1 long, from the surface to where the line
# comes from: the eye, the light), for every unit the line goes down under
# the surface, in the units of the world.
#
# A line that skims the surface would go on for ever: none is taken to be
# flatter than 1 down for 5 along.
def line_from(s: Surface, source: float3) -> float2:
    n = normalize(s.normal)
    across = dfdx(s.world)
    down = dfdy(s.world)
    a = cross(down, n)
    b = cross(n, across)
    area = dot(across, a)
    along = dfdx(s.uv) * dot(a, source) + dfdy(s.uv) * dot(b, source)
    return along * (-sign(area) / (max(abs(area), 1e-20) * max(abs(dot(n, source)), 0.2)))


# The same for the line from the eye: from s.uv, where the line enters the
# heights, to s.uv + line_of_sight(s) * d, where it is d under their top.
def line_of_sight(s: Surface) -> float2:
    return line_from(s, normalize(s.eye - s.world))


# In how many steps a line `way` long (in texture coordinates) is followed,
# `most` at most: two for every pixel it crosses on the screen. What is far
# away, or looked at straight on, takes few.
def steps_along(s: Surface, way: float2, most: float = STEPS) -> float:
    grain = max(length(dfdx(s.uv)), length(dfdy(s.uv)))
    return clamp(ceil(2.0 * length(way) / max(grain, 1e-12)), 2.0, max(most, 2.0))


# Where a line that was followed in steps met the surface: between the
# last step over it and the first one under it, where a straight line
# between the two heights is met. `at` and `line` are where the line is
# after its last step (its texture coordinate, and how far down it is),
# `ground` how far down the surface is there, `over` how far the line was
# over the surface one step earlier, and a step is `way * pace` long.
def met(at: float2, way: float2, pace: float, line: float, ground: float, over: float) -> float3:
    under = line - ground
    back = clamp(under / max(under + over, 1e-6), 0.0, 1.0) * pace
    return float3(at - way * back, line - back)


# Where the eye's line meets the heights of the picture `height` (its red;
# white is `high` over black, in the units of the world, and under 0 black
# is the high side), followed in `steps` steps at most.
#
# xy: the texture coordinate there, to read every picture of the surface
# at. z: how far under the top that is, from 0 to 1 (as deep as it goes).
def sunk(s: Surface, height: Texture, high: float, steps: float = STEPS) -> float3:
    dx = dfdx(s.uv)
    dy = dfdy(s.uv)
    way = line_of_sight(s) * abs(high)
    count = steps_along(s, way, steps)
    pace = 1.0 / count
    # What the picture has at the top: white, or black.
    top = step(0.0, high)
    at = s.uv
    # How far down the line is, and how far down the surface is under it.
    line = 0.0
    ground = abs(top - height(at, dx, dy).r)
    over = ground
    for walked in range(256):
        if line >= ground or float(walked) >= count:
            break
        over = ground - line
        at += way * pace
        line += pace
        ground = abs(top - height(at, dx, dy).r)
    return met(at, way, pace, line, ground, over)


# The same for heights a material works out itself: `height` is a function
# of its own that says how high the surface is at a texture coordinate,
# from 0 to 1.
#
#     def studs(at: float2) -> float:
#         return smoothstep(0.4, 0.3, length(fract(at * 8.0) - 0.5))
#
#     uv = sunk_in(s, studs, 0.05).xy
def sunk_in(s: Surface, height: Callable[[float2], float], high: float, steps: float = STEPS) -> float3:
    way = line_of_sight(s) * abs(high)
    count = steps_along(s, way, steps)
    pace = 1.0 / count
    top = step(0.0, high)
    at = s.uv
    line = 0.0
    ground = abs(top - height(at))
    over = ground
    for walked in range(256):
        if line >= ground or float(walked) >= count:
            break
        over = ground - line
        at += way * pace
        line += pace
        ground = abs(top - height(at))
    return met(at, way, pace, line, ground, over)


# The depth of what the eye's line meets `under` the mesh, in the units of
# the world: for sunk() and sunk_in(), their z times how high the heights
# are. What a `fragment` that returns a Painted gives as its depth:
#
#     def fragment(s: Surface, height: Texture, placement: Placement) -> Painted:
#         found = sunk(s, height, 0.05)
#         ...
#         return Painted(color, depth_greater=depth_under(s, placement, found.z * 0.05))
#
# With nothing under the mesh it is the mesh's own depth, to the bit.
def depth_under(s: Surface, placement: Placement, under: float) -> float:
    if under <= 0.0:
        return s.position.z
    line = normalize(s.world - s.eye)
    # As far along the line as line_from() takes it to be for that depth.
    there = s.world + line * (under / max(abs(dot(normalize(s.normal), line)), 0.2))
    clip = placement.view_projection * float4(there, 1.0)
    return max(clip.z / clip.w, s.position.z)
