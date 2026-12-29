from pyspirv import *
from kivy_vk_3d.shaders import Surface, vertex, bumped, lit_along, sunk_in


# What main.py packs: 16 floats.
class Wall:
    brick: float4    # rgb: the colour of a brick
    mortar: float4   # rgb: the colour of what is between them
    count: float4    # x: bricks across the surface. y: rows of them
    relief: float4   # x: how far a brick stands out of the mortar, in the world's units. y: in how many steps at most the eye's line is followed down to the mortar (0: it is not, and the wall has bumps without parallax)


# How many bricks there are across the wall, and how many rows of them.
# `fragment` says so before anything asks how high the wall is: a height is
# asked for with a texture coordinate and nothing else, so that the
# library's sunk_in() can ask for one too.
courses = float2(1.0)


# A number from 0 to 1 that is another one for every brick.
def one_of(brick: float2) -> float:
    return fract(sin(dot(brick, float2(12.9898, 78.233))) * 43758.5453)


# Where `uv` is in its brick (xy, 0 to 1 each), and which brick that is
# (zw). Every other row starts half a brick along.
def brick_at(uv: float2) -> float4:
    row = floor(uv.y * courses.y)
    along = uv.x * courses.x + 0.5 * mod(row, 2.0)
    return float4(fract(along), fract(uv.y * courses.y), floor(along), row)


# How high the wall is at `uv`: 0 in the mortar, up to 1 on the face of a
# brick, with rounded edges between. No two bricks stand out as far.
def height_at(uv: float2) -> float:
    b = brick_at(uv)
    # How far it is to the nearest edge of the brick, in rows.
    edge = min(min(b.x, 1.0 - b.x) * courses.y / courses.x * 2.0, min(b.y, 1.0 - b.y))
    return smoothstep(0.04, 0.2, edge) * (0.8 + 0.2 * one_of(b.zw))


# The bumps are worked out, not read from a picture: the height here, and
# the height one pixel to the right and one pixel further down. With
# parallax, "here" is where the eye's line meets the bricks: sunk_in()
# follows the line down into the heights that height_at() gives it.
def fragment(s: Surface, wall: Wall) -> float4:
    global courses
    courses = wall.count.xy
    dx = dfdx(s.uv)
    dy = dfdy(s.uv)
    uv = s.uv
    if wall.relief.y != 0.0:
        uv = sunk_in(s, height_at, wall.relief.x, steps=wall.relief.y).xy
    here = height_at(uv)
    across = height_at(uv + dx) - here
    down = height_at(uv + dy) - here
    n = bumped(s, across * wall.relief.x, down * wall.relief.x)
    b = brick_at(uv)
    brick = wall.brick.rgb * (0.75 + 0.25 * one_of(b.zw))
    rgb = mix(wall.mortar.rgb, brick, smoothstep(0.0, 0.5, here))
    return float4(rgb * s.color.rgb * lit_along(s, n), 1.0)
