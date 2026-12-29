"""
The scene
=========

A :class:`Scene3D` is a canvas of kivy-vk's: it goes into a canvas of
Kivy's like any instruction, draws its nodes through its camera into an
image of its own, with a depth buffer, and lays the image over what holds
it. It is drawn again only when something it is made of changed::

    import kivy_vk  # before anything of Kivy that opens the window
    from kivy_vk_3d import Geometry, Material, Scene3D

    scene = Scene3D(rect=(0, 0, 800, 600))
    widget.canvas.add(scene)

    crate = scene.place(Geometry.box(1.), position=(0, .5, 0))
    crate.rotation = (0, 45, 0)
    scene.camera.position = (0, 2, 6)
    scene.camera.look_at((0, .5, 0))

The world is glTF's: right-handed, +y up, and a camera looks along its -z.
Front faces are counter-clockwise. Angles are degrees.

In Cython the classes are inherited from ``scene.pxd``.

Main thread only.
"""

from collections.abc import Iterator, Mapping, Sequence
from os import PathLike
from typing import Any, Literal

from kivy.graphics.texture import Texture
from kivy_vk.graphics.vk_instructions import (
    Blend, BytesLike, ShaderBuffer, ShaderInput, TextureGiven, VkCanvas,
    VkShader)

__all__ = (
    'Camera', 'Geometry', 'Look', 'Material', 'Node', 'Scene3D',
    'VERTEX_SIZE', 'SHIPPED_SHADERS')

Vector = tuple[float, float, float]
Quaternion = tuple[float, float, float, float]
Matrix = tuple[float, ...]
Bounds = tuple[Vector, Vector]
Rect = tuple[float, float, float, float]
Mode = Literal[
    'points', 'lines', 'line_strip', 'triangles', 'triangle_strip']
ShaderGiven = str | PathLike[str] | bytes | bytearray | memoryview

VERTEX_SIZE: int
"""The bytes of one vertex: 36. See :class:`Geometry`."""

SHIPPED_SHADERS: tuple[str, ...]
"""The names of the materials that come with the library: ``'textured'``,
``'relief'`` and ``'unlit'``."""


class Camera:
    """Where the scene is seen from, and how much of it.

    It is at :attr:`position` and looks at :attr:`target`, with :attr:`up`
    up. A camera can be the camera of several scenes; each is drawn again
    when it changes.

    :Parameters:
        `position`: 3 numbers, defaults to (0, 0, 5)
        `target`: 3 numbers, defaults to (0, 0, 0)
        `up`: 3 numbers, defaults to (0, 1, 0)
        `fov`: float, defaults to 50
        `near`: float, defaults to 0.1
        `far`: float, defaults to 1000
        `orthographic`: bool, defaults to False
        `height`: float, defaults to 10
    """

    def __init__(
        self, position: Sequence[float] = (0., 0., 5.),
        target: Sequence[float] = (0., 0., 0.), *,
        up: Sequence[float] = (0., 1., 0.), fov: float = 50.,
        near: float = .1, far: float = 1000., orthographic: bool = False,
        height: float = 10.
    ) -> None: ...

    @property
    def position(self) -> Vector:
        """Where the camera is, in the world."""

    @position.setter
    def position(self, value: Sequence[float]) -> None: ...

    @property
    def target(self) -> Vector:
        """The point it looks at: the middle of the picture."""

    @target.setter
    def target(self, value: Sequence[float]) -> None: ...

    @property
    def up(self) -> Vector:
        """The direction that is up in the picture. Looking straight along
        it, another one is taken."""

    @up.setter
    def up(self, value: Sequence[float]) -> None: ...

    @property
    def fov(self) -> float:
        """How much is seen from the bottom of the picture to its top, in
        degrees. Not for an orthographic camera."""

    @fov.setter
    def fov(self, value: float) -> None: ...

    @property
    def near(self) -> float:
        """How far from the camera what is seen begins. The depth buffer is
        spent between :attr:`near` and :attr:`far`: a `near` that is very
        small leaves little of it for what is far away."""

    @near.setter
    def near(self, value: float) -> None: ...

    @property
    def far(self) -> float:
        """How far from the camera what is seen ends."""

    @far.setter
    def far(self, value: float) -> None: ...

    @property
    def orthographic(self) -> bool:
        """Without perspective: what is far is as large as what is near."""

    @orthographic.setter
    def orthographic(self, value: bool) -> None: ...

    @property
    def height(self) -> float:
        """How much of the world an orthographic camera sees from the
        bottom of the picture to its top."""

    @height.setter
    def height(self, value: float) -> None: ...

    @property
    def distance(self) -> float:
        """How far the camera is from its target."""

    @property
    def direction(self) -> Vector:
        """The way it looks, 1 long."""

    def look_at(
        self, target: Sequence[float], up: Sequence[float] | None = None
    ) -> None:
        """Turns the camera to `target`, where it is."""

    def frame(
        self, bounds: Bounds | None,
        direction: Sequence[float] | None = None, margin: float = 1.2,
        aspect: float = 1.
    ) -> None:
        """Moves the camera so that the box `bounds` (its low and its high
        corner, as :attr:`Node.bounds` gives it) is all in the picture,
        looking the way it looks now or along `direction`. `near` and `far`
        are made to hold the box when they do not. Nothing happens for
        None.

        `aspect` is how wide the picture is for its height: one that is
        taller than wide has less room across, and the camera goes
        further back for it. :meth:`Scene3D.frame` says it by itself."""

    def view_matrix(self) -> Matrix:
        """The world as the camera sees it: 16 numbers, a column after the
        other."""

    def projection_matrix(self, aspect: float = 1.) -> Matrix:
        """What the camera sees into Vulkan's clip space (y down, depth 0
        to 1), for a picture `aspect` times as wide as it is high."""

    def project(
        self, point: Sequence[float], aspect: float = 1.
    ) -> tuple[float, float, float] | None:
        """Where a point of the world is in the picture: x and y from 0 to
        1 with (0, 0) at the bottom left, as Kivy counts, and the depth
        from 0 (at `near`) to 1 (at `far`). Outside those the point is not
        in the picture; None for a point the camera is at."""


class Geometry:
    """Vertices and how they are joined: what a :class:`Material` paints.

    The vertices are bytes, 36 for each vertex, in the one layout every
    mesh is drawn with (``kivy_vk_3d.gltf.VERTEX_LAYOUT``):

    =======  ==========  ==================================================
    offset   what        as
    =======  ==========  ==================================================
    0        position    3 floats
    12       normal      3 floats
    24       texcoord    2 floats; (0, 0) is the top left of the picture
    32       colour      4 bytes, 0 to 255 for 0 to 1
    =======  ==========  ==================================================

    Anything with the buffer protocol holds them: ``bytes``, an ``array``,
    a numpy array, what ``gltf.load()`` read. Nothing is copied: the
    geometry holds what it was given, which is read at every draw and is
    not to change in size.

    A geometry does not change. A node that is to show another shape gets
    another geometry.

    :Parameters:
        `vertices`: buffer
            36 bytes for each vertex.
        `indices`: buffer, defaults to None
            Which vertices are joined, in order. 16-bit numbers when the
            buffer says its items are 2 bytes (``array('H')``), else 32-bit
            ones. None joins the vertices as they come.
        `mode`: str, defaults to 'triangles'
            'points', 'lines', 'line_strip', 'triangles' or
            'triangle_strip'.
    """

    def __init__(
        self, vertices: Any, indices: Any = None, mode: Mode = 'triangles'
    ) -> None: ...

    @property
    def vertices(self) -> Any:
        """What was given as the vertices."""

    @property
    def indices(self) -> Any:
        """What was given as the indices, or None."""

    @property
    def vertex_count(self) -> int: ...

    @property
    def count(self) -> int:
        """How many indices are drawn, or vertices when there are no
        indices."""

    @property
    def index_size(self) -> int:
        """The bytes of an index: 2 or 4; 0 without indices."""

    @property
    def mode(self) -> Mode: ...

    @property
    def bounds(self) -> Bounds:
        """The box the vertices are in: its low and its high corner."""

    @staticmethod
    def from_arrays(
        positions: Sequence[float], normals: Sequence[float] | None = None,
        texcoords: Sequence[float] | None = None,
        colors: Sequence[float] | None = None,
        indices: Sequence[int] | None = None, mode: Mode = 'triangles'
    ) -> Geometry:
        """A geometry from numbers, one after the other: 3 for each
        position and normal, 2 for each texture coordinate, 4 from 0 to 1
        for each colour. Without normals, triangles get them from the way
        they face (counter-clockwise is the front); without colours every
        vertex is white."""

    @staticmethod
    def box(size: float | Sequence[float] = 1.) -> Geometry:
        """A box round the origin, `size` along each side or (x, y, z).
        Each side shows all of a texture, the right way up from outside."""

    @staticmethod
    def plane(width: float = 1., height: float = 1.) -> Geometry:
        """A rectangle round the origin in the plane z = 0, facing +z, that
        shows all of a texture the right way up. One side: a material with
        ``double_sided`` shows it from behind too."""

    @staticmethod
    def sphere(
        radius: float = .5, segments: int = 32, rings: int = 16
    ) -> Geometry:
        """A ball round the origin. A texture goes round it once, its top
        at +y."""


class Look:
    """What the shaders that come with the library take as their input,
    beside the material's colour and texture. A material made from one of
    their names has one.

    After changing one of its values, call :meth:`Material.update`.

    :Parameters:
        `emissive`: 3 numbers, defaults to (0, 0, 0)
            The light the surface gives off by itself: added to its
            colour, whatever the scene's light. Where the material has a
            texture ``emissive``, it is this times the texture.
        `cutoff`: float, defaults to 0
            With a number above 0, what has an alpha under it is not
            painted and the rest is painted whole (glTF's ``MASK``).
            What is not painted hides nothing: the shader throws it away.
        `blended`: bool, defaults to False
            Whether the alpha is written. The material sets it, from its
            ``blend``.
        `bump`: float, defaults to 1
            How much of the leaning of the texture ``normal`` is taken:
            glTF's scale of a normal map. 0 is none of it.
        `height`: float, defaults to 0.02
            How high white is over black in the texture ``height``, in the
            units of the world. It is the world's and not the mesh's: a
            node made twice as large has bumps as high as before, which
            are half as steep. Under 0, white is the low side.
        `parallax`: int, defaults to 0
            With a number above 0, the texture ``height`` has parallax as
            well as light (parallax mapping): for every pixel the eye's
            line is followed down into the heights, in that many steps at
            most, and every texture of the material is read where the
            line meets them. What stands out hides what is behind it. The
            top of the heights is where the mesh is, and the rest is under
            it. Every step reads the texture once: 32 do for heights that
            are a few hundredths of what the surface is wide. 0 leaves the
            bumps in the light alone. In ``'relief'`` what is found is
            also as deep as it is shown: see :class:`Material`.
        `mapped`: bool, defaults to False
            Whether there is a texture ``normal``. The material sets it.
        `raised`: bool, defaults to False
            Whether there is a texture ``height``. The material sets it.
    """

    emissive: Sequence[float]
    cutoff: float
    blended: bool
    bump: float
    height: float
    parallax: int
    mapped: bool
    raised: bool

    def __init__(
        self, emissive: Sequence[float] = (0., 0., 0.), cutoff: float = 0.,
        blended: bool = False, bump: float = 1., height: float = .02,
        parallax: int = 0, mapped: bool = False, raised: bool = False
    ) -> None: ...

    def packed_size(self) -> int: ...

    def pack(self, buffer: ShaderBuffer) -> None: ...

    def copy(self) -> Look: ...


class Material:
    """How a surface is painted: a shader, what it is given, and how what
    it paints is laid over what is there.

    The shader is one that comes with the library, or one's own: a PySpirv
    module with a ``vertex`` and a ``fragment``, compiled with
    ``target = "graphics"`` (see ``kivy_vk_3d.shaders`` and the README).

    Its ``vertex`` takes what it needs of a vertex, by these names, and
    the scene's ``Placement``, which says where the scene puts the mesh,
    the material's colour, the light and the camera:

    ============  ==========  =======================================
    ``position``  ``float3``  has to be taken
    ``normal``    ``float3``
    ``texcoord``  ``float2``  glTF's: (0, 0) is the top left
    ``color``     ``float4``  the vertex's colour, 0 to 1
    ============  ==========  =======================================

    The ``vertex`` of ``kivy_vk_3d.shaders`` makes of them the
    ``Surface`` that the fragment stage of most materials wants: where the
    surface is, its normal, its texture coordinate, its colour, the light
    and the camera. A material takes that stage as it is, and writes only
    its ``fragment``::

        from pyspirv import *
        from kivy_vk_3d.shaders import Surface, vertex, lit

    A ``vertex`` of its own that does something else (moves the vertices
    and then calls ``place()``, hands on a class of its own) is as good.

    A class of the shader's own, in either stage, is the material's
    :attr:`input`. With several, it is the first, and
    ``material.shader.set_block()`` gives the others.

    ``'textured'``, the default, paints the texture ``albedo`` times the
    colour, lit by the scene's light. ``'unlit'`` paints the same without
    the light. Both add the light the surface gives off by itself: the
    ``emissive`` of their :class:`Look` times the texture ``emissive``. A
    texture that is not given is white, so either serves for a plain
    colour.

    ``'textured'`` has bumps too: the surface stays the mesh's and is lit
    as if it leaned. Two textures say how, either or both::

        wall = Material(
            'textured', input=Look(height=.03),
            textures={'albedo': bricks, 'height': bricks_heights})

    ``height`` is a picture of heights, white for high: anything that can
    be drawn in greys, by hand, by Skia or by a shader. Its red is read.
    ``normal`` is a normal map as glTF has them, which :func:`load` sets
    from a file. How high and how much are the ``height`` and the ``bump``
    of the :class:`Look`. A mesh needs no tangents for either. A picture
    has 256 heights: a slope so gentle that it has fewer steps than
    pixels shows them.

    With ``Look(parallax=32)`` the heights have parallax as well: what
    stands out hides what is behind it, and goes by faster when the camera
    moves (parallax mapping). See :class:`Look`.

    ``'relief'`` is ``'textured'`` with one thing more: what a height map
    with parallax shows is also as deep as it is shown. A ball that lies
    in a hollow of the heights is hidden by what rises in front of it, and
    two such surfaces meet where their heights meet. In ``'textured'`` the
    depth stays the mesh's, and whatever is on the surface stands on the
    top of its heights. It is a material of its own because a shader that
    says how deep its pixels are is run for pixels that end up hidden as
    well::

        pavement = Material(
            'relief', input=Look(height=.07, parallax=32),
            textures={'albedo': stones, 'height': stones_heights})

    A material of one's own gets the same from ``bumped()``, ``mapped()``
    and ``lit_along()`` of ``kivy_vk_3d.shaders``, also for a height it
    works out itself, with no picture; parallax from ``sunk()`` for a
    picture and ``sunk_in()`` for a height of its own; and the depth of
    what they find from ``depth_under()``.

    Materials are shared: every node that has one is painted by it, and
    changing it changes them all. :meth:`copy` makes one that is not.

    :Parameters:
        `shader`: str, path or bytes, defaults to 'textured'
            A name of :data:`SHIPPED_SHADERS`; a path to a compiled
            ``.spv``; SPIR-V as bytes; or a path to a PySpirv source
            ending in ``.py``, which is compiled on the spot where
            PySpirv's compiler is installed (``pyspirv[compiler]``; for
            trying things out: an app ships the compiled file).
        `input`: ShaderInput or bytes, defaults to None
            What the shader's own class is given, as kivy-vk's
            ``VkShader.input``: the fields in their order, each at its
            std430 place. A shader that comes with the library gets a
            :class:`Look`.
        `textures`: dict, defaults to None
            The shader's ``Texture`` parameters by name: a ``Texture`` of
            Kivy's, a ``VkImage`` or a ``VkCanvas`` each.
        `color`: 3 or 4 numbers, defaults to (1, 1, 1, 1)
        `blend`: str or None, defaults to None
        `double_sided`: bool, defaults to False
        `depth_test`: bool, defaults to True
        `depth_write`: bool or None, defaults to None
        `point_size`: float, defaults to 1
        `animated`: bool, defaults to False
        `name`: str, defaults to ''
    """

    name: str

    def __init__(
        self, shader: ShaderGiven = 'textured', *,
        input: ShaderInput | BytesLike | None = None,
        textures: Mapping[str, TextureGiven] | None = None,
        color: Sequence[float] = (1., 1., 1., 1.),
        blend: Blend | None = None, double_sided: bool = False,
        depth_test: bool = True, depth_write: bool | None = None,
        point_size: float = 1., animated: bool = False, name: str = ''
    ) -> None: ...

    @property
    def shader(self) -> VkShader:
        """The shader of kivy-vk's the material is. Its ``resources`` say
        what it takes. The buffer of the scene's ``Placement`` is the
        library's: it writes it at every draw."""

    @property
    def input(self) -> ShaderInput | BytesLike | None:
        """What the shader's own class is given. ``ValueError`` when
        something is given to a shader that has no class of its own."""

    @input.setter
    def input(self, value: ShaderInput | BytesLike | None) -> None: ...

    @property
    def textures(self) -> dict[str, TextureGiven]:
        """The textures that were given, by the name of the parameter."""

    def set_texture(self, name: str, texture: TextureGiven | None) -> None:
        """Gives the shader's ``Texture`` parameter `name` a texture: one
        of Kivy's, a ``VkImage``, or a ``VkCanvas`` (what Skia or a shader
        drew). None makes it white again.

        A canvas has to have been drawn to have a picture: added to the
        scene (``scene.add(canvas)``) it is drawn before the scene, and the
        scene is drawn again when it changes."""

    def update(self) -> None:
        """Packs the input again, after a value of it changed."""

    @property
    def color(self) -> tuple[float, float, float, float]:
        """The material's colour, with its alpha: the shader gets it times
        the colour of each vertex."""

    @color.setter
    def color(self, value: Sequence[float]) -> None: ...

    @property
    def blend(self) -> Blend | None:
        """How what is painted is laid over what is there: None (it takes
        its place), 'alpha', 'premultiplied', 'add', or the 6 numbers of
        Vulkan as kivy-vk's ``VkRenderContext.blend`` takes them.

        What is blended is drawn after everything that is not, from the
        back to the front, and does not hide what is drawn behind it
        later (see :attr:`depth_write`). What is not blended is to be
        painted with an alpha of 1; the shaders that come with the library
        see to it."""

    @blend.setter
    def blend(self, value: Blend | None) -> None: ...

    @property
    def double_sided(self) -> bool:
        """Whether the back of a surface is painted too."""

    @double_sided.setter
    def double_sided(self, value: bool) -> None: ...

    @property
    def depth_test(self) -> bool:
        """Whether what is nearer hides it."""

    @depth_test.setter
    def depth_test(self, value: bool) -> None: ...

    @property
    def depth_write(self) -> bool:
        """Whether it hides what is drawn behind it afterwards. Set to
        None, it does unless the material is blended."""

    @depth_write.setter
    def depth_write(self, value: bool | None) -> None: ...

    @property
    def point_size(self) -> float:
        """How many pixels wide a point is drawn, for a mesh of points
        (``mode='points'``): a square that wide, round each vertex. The
        shader's vertex stage gets it as ``placement.eye.w``, and the
        ``Surface`` of ``kivy_vk_3d.shaders`` hands it on as its
        ``point_size``."""

    @point_size.setter
    def point_size(self, value: float) -> None: ...

    @property
    def animated(self) -> bool:
        """Whether the shader paints something else at every frame (it
        reads ``time``): the scenes that draw with it are then drawn at
        every frame."""

    @animated.setter
    def animated(self, value: bool) -> None: ...

    def copy(self, **changes: Any) -> Material:
        """A material like this one, with its own shader, that is changed
        without changing this one. `changes` are arguments of the
        constructor that differ."""


class Node:
    """A place in the world: where it is in the node it is under, what is
    under it, and what is drawn there.

    What is drawn are its :attr:`parts`, each a :class:`Geometry` and the
    :class:`Material` that paints it. Setting anything of a node has the
    scene it is in drawn again.

    :Parameters:
        `name`: str, defaults to ''
        `position`: 3 numbers, defaults to (0, 0, 0)
        `rotation`: 3 numbers, defaults to (0, 0, 0)
        `quaternion`: 4 numbers
            In place of `rotation`.
        `scale`: float or 3 numbers, defaults to 1
        `visible`: bool, defaults to True
        `geometry`: Geometry, defaults to None
            A first part, painted by `material`.
        `material`: Material, defaults to None
    """

    name: str

    def __init__(
        self, name: str = '', *, position: Sequence[float] | None = None,
        rotation: Sequence[float] | None = None,
        quaternion: Sequence[float] | None = None,
        scale: float | Sequence[float] | None = None, visible: bool = True,
        geometry: Geometry | None = None, material: Material | None = None
    ) -> None: ...

    @property
    def position(self) -> Vector:
        """Where the node is in the node it is under."""

    @position.setter
    def position(self, value: Sequence[float]) -> None: ...

    @property
    def rotation(self) -> Vector:
        """How it is turned: degrees round x, round y and round z, done in
        that order. What is read is one way of saying how it is turned, and
        not always the numbers that were set."""

    @rotation.setter
    def rotation(self, value: Sequence[float]) -> None: ...

    @property
    def quaternion(self) -> Quaternion:
        """How it is turned, as (x, y, z, w). What is set is made 1
        long."""

    @quaternion.setter
    def quaternion(self, value: Sequence[float]) -> None: ...

    @property
    def scale(self) -> Vector:
        """How large it is along x, y and z. One number sets all three; a
        number below 0 mirrors."""

    @scale.setter
    def scale(self, value: float | Sequence[float]) -> None: ...

    @property
    def visible(self) -> bool:
        """Whether the node and what is under it are drawn."""

    @visible.setter
    def visible(self, value: bool) -> None: ...

    @property
    def parent(self) -> Node | None: ...

    @property
    def children(self) -> tuple[Node, ...]: ...

    @property
    def scene(self) -> Scene3D | None:
        """The scene the node is in, if any."""

    def add(self, child: Node) -> Node:
        """Puts `child` under this node, taking it from where it was.
        Returns it."""

    def remove(self, child: Node) -> None: ...

    def clear(self) -> None:
        """Takes away every node under this one."""

    @property
    def parts(self) -> tuple[tuple[Geometry, Material], ...]:
        """What is drawn at the node."""

    def add_part(
        self, geometry: Geometry, material: Material | None = None
    ) -> Material:
        """Has `geometry` drawn at the node, painted by `material`, or by
        a new white one. Returns the material."""

    def clear_parts(self) -> None: ...

    @property
    def geometry(self) -> Geometry | None:
        """The first geometry at the node or under it."""

    @property
    def material(self) -> Material | None:
        """The first material at the node or under it. Setting it paints
        everything at the node and under it with one material."""

    @material.setter
    def material(self, material: Material) -> None: ...

    @property
    def materials(self) -> tuple[Material, ...]:
        """Every material at the node and under it, once each."""

    def walk(self) -> Iterator[Node]:
        """The node, then every node under it, a node before what is under
        it."""

    def find(self, name: str) -> Node | None:
        """The first node of :meth:`walk` with that name."""

    def copy(self) -> Node:
        """The node and everything under it again, in no scene. The
        geometries and the materials are the same ones: what is drawn is
        shared, where it is drawn is not."""

    @property
    def local_matrix(self) -> Matrix:
        """The node in the node it is under: 16 numbers, a column after
        the other."""

    @property
    def world_matrix(self) -> Matrix:
        """The node in the world."""

    @property
    def world_position(self) -> Vector: ...

    @property
    def bounds(self) -> Bounds | None:
        """The box of the world that holds what is drawn at the node and
        under it, hidden or not: its low and its high corner. None when
        nothing is."""


class Scene3D(VkCanvas):
    """A canvas that shows nodes through a camera.

    It is a ``VkCanvas`` of kivy-vk's, with all a canvas has: its ``rect``
    places it in what holds it, ``image`` is the picture it made, and post
    shaders work on that picture.

    What is added to it as to a canvas (``scene.add(instruction)``) is not
    part of the world. Those are its pictures: they are drawn before the
    scene, each into its own image, for materials to take as textures,
    and are not shown anywhere else. A picture needs a ``rect`` for its
    size. See :meth:`Material.set_texture`.

    :Parameters:
        `rect`: tuple, defaults to None
            (x, y, width, height) in the coordinates of what holds the
            scene; None for all of it.
        `camera`: Camera, defaults to None
            A new one, at (0, 0, 5) looking at the origin.
    """

    def __init__(
        self, *, rect: Rect | None = None, camera: Camera | None = None,
        **kwargs: object
    ) -> None: ...

    @property
    def root(self) -> Node:
        """The node everything in the scene is under."""

    @property
    def camera(self) -> Camera: ...

    @camera.setter
    def camera(self, camera: Camera) -> None: ...

    @property
    def light_direction(self) -> Vector:
        """The way the scene's one light shines, as the sun does: the same
        everywhere. Defaults to down and a little to the back left."""

    @light_direction.setter
    def light_direction(self, value: Sequence[float]) -> None: ...

    @property
    def ambient(self) -> float:
        """How bright a surface is that the light does not reach, from 0
        to 1. Defaults to 0.35."""

    @ambient.setter
    def ambient(self, value: float) -> None: ...

    def place(
        self, what: Any, position: Sequence[float] | None = None,
        rotation: Sequence[float] | None = None,
        scale: float | Sequence[float] | None = None, *,
        quaternion: Sequence[float] | None = None,
        material: Material | None = None, parent: Node | None = None,
        name: str | None = None
    ) -> Node:
        """Puts something into the world and returns its node.

        `what` is a :class:`~kivy_vk_3d.model.Model` (a copy of its nodes
        is placed, any number of times; the geometries and materials are
        the model's), a :class:`Geometry` (painted by `material`, or
        white) or a :class:`Node`. It goes under `parent`, or under the
        root. `material`, for a model or a node, paints all of it."""

    def frame(
        self, node: Node | None = None,
        direction: Sequence[float] | None = None, margin: float = 1.2
    ) -> None:
        """Moves the camera so that `node`, or everything, is in the
        picture as large as the scene is now. See :meth:`Camera.frame`."""

    @property
    def draw_count(self) -> int:
        """How many draws the last picture took: one for each part that
        was visible."""

    @property
    def frame_count(self) -> int:
        """How often the scene has been drawn."""
