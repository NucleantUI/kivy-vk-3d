"""
glTF files
==========

What a ``.gltf`` or ``.glb`` file holds, read by fastgltf and handed over
as it is needed to draw: every primitive as one block of vertices in one
layout and one block of 32-bit indices, each a buffer of Python's that
copies nothing::

    from kivy_vk_3d import gltf

    asset = gltf.load('duck.glb')
    for mesh in asset.meshes:
        for primitive in mesh.primitives:
            vertices = memoryview(primitive.vertices)   # no copy
            print(primitive.vertex_count, primitive.index_count)

:func:`kivy_vk_3d.load` is what an app calls: it makes of an
:class:`Asset` the nodes, geometries and materials a scene draws. This
module is for who wants the file itself, and needs neither a window nor
Kivy.

A vertex is :data:`VERTEX_SIZE` bytes, whatever the file had:

========  ======  ================================================
bytes     format  what
========  ======  ================================================
0 - 11    3 f     position
12 - 23   3 f     normal; made from the triangles when the file has
                  none
24 - 31   2 f     texture coordinate, glTF's: (0, 0) is the top left
                  of the image. (0, 0) when the file has none
32 - 35   4 B     colour, 0 - 255 each. White when the file has none
========  ======  ================================================

What is read: meshes with their positions, normals, first texture
coordinates and first colours, indexed or not, of every topology (a
triangle fan becomes triangles, a line loop a line strip); materials with
their factors and the numbers of their textures; textures, samplers and
images; the nodes, with their place as translation, rotation and scale;
the scenes. What is not: skins, animations, morph targets, cameras,
lights, tangents, the second texture coordinates, and compressed meshes
(Draco, meshopt), which a file has to be without.

Everything read is what the file says and is not changed afterwards: the
objects cannot be written to.

Reading leaves the GIL, so a large file can be read on a thread.
"""

from collections.abc import Buffer
from os import PathLike

__all__ = (
    'Asset', 'Data', 'GltfError', 'Image', 'Material', 'Mesh', 'Node',
    'Primitive', 'Sampler', 'Scene', 'Texture', 'VERTEX_LAYOUT',
    'VERTEX_SIZE', 'fastgltf_version', 'load')

VERTEX_SIZE: int
"""The bytes of one vertex: 36."""

VERTEX_LAYOUT: tuple[tuple[str, int, str], ...]
"""What a vertex is made of: the name of each part, the byte it starts at,
and its format as ``struct`` writes it."""

fastgltf_version: str
"""The version of fastgltf the library was built with."""


class GltfError(ValueError):
    """A file that cannot be read: not there, not glTF, or with something
    in it that the file itself contradicts. Its text says what."""


class Data:
    """Bytes of a file, as a read-only buffer: ``memoryview(data)``,
    ``bytes(data)``, or anything else that takes a buffer reads them where
    they are. They stay for as long as the object does, with or without
    the :class:`Asset`."""

    def __buffer__(self, flags: int, /) -> memoryview: ...

    def __len__(self) -> int:
        """How many items: bytes for vertices and images, indices for
        indices."""

    @property
    def nbytes(self) -> int: ...

    @property
    def itemsize(self) -> int:
        """1, or 4 for indices."""

    def tobytes(self) -> bytes:
        """A copy."""


class Primitive:
    """One piece of a mesh: what one draw call draws, with one
    material."""

    @property
    def vertices(self) -> Data:
        """:attr:`vertex_count` vertices of :data:`VERTEX_SIZE` bytes."""

    @property
    def indices(self) -> Data:
        """:attr:`index_count` unsigned 32-bit numbers. A primitive that
        had none in the file has 0, 1, 2 and so on."""

    @property
    def vertex_count(self) -> int: ...

    @property
    def index_count(self) -> int: ...

    @property
    def mode(self) -> str:
        """'points', 'lines', 'line_strip', 'triangles' or
        'triangle_strip'."""

    @property
    def material(self) -> int | None:
        """The number of its material in :attr:`Asset.materials`, or
        None."""

    @property
    def bounds(self) -> tuple[
            tuple[float, float, float], tuple[float, float, float]]:
        """The least and the greatest of its positions."""

    @property
    def has_normals(self) -> bool:
        """Whether the normals are the file's. False: they were made from
        the triangles, flat where vertices are not shared."""

    @property
    def has_texcoords(self) -> bool: ...

    @property
    def has_colors(self) -> bool: ...


class Mesh:
    @property
    def name(self) -> str: ...

    @property
    def primitives(self) -> tuple[Primitive, ...]: ...


class Material:
    """A material as the file has it. Textures are numbers in
    :attr:`Asset.textures`, or None."""

    @property
    def name(self) -> str: ...

    @property
    def base_color_factor(self) -> tuple[float, float, float, float]: ...

    @property
    def metallic_factor(self) -> float: ...

    @property
    def roughness_factor(self) -> float: ...

    @property
    def emissive_factor(self) -> tuple[float, float, float]: ...

    @property
    def emissive_strength(self) -> float:
        """What the emissive factor is multiplied by
        (``KHR_materials_emissive_strength``); 1 without it."""

    @property
    def alpha_mode(self) -> str:
        """'opaque', 'mask' or 'blend'."""

    @property
    def alpha_cutoff(self) -> float: ...

    @property
    def double_sided(self) -> bool: ...

    @property
    def unlit(self) -> bool:
        """Whether the file says it is not lit
        (``KHR_materials_unlit``)."""

    @property
    def base_color_texture(self) -> int | None: ...

    @property
    def metallic_roughness_texture(self) -> int | None: ...

    @property
    def normal_texture(self) -> int | None: ...

    @property
    def normal_scale(self) -> float:
        """What the leaning of the normal map is multiplied by; 1 when the
        file does not say, and without a normal map."""

    @property
    def occlusion_texture(self) -> int | None: ...

    @property
    def emissive_texture(self) -> int | None: ...


class Sampler:
    """How a texture is sampled. A filter the file does not name is
    None."""

    @property
    def mag_filter(self) -> str | None:
        """'nearest' or 'linear'."""

    @property
    def min_filter(self) -> str | None:
        """'nearest', 'linear', or one of the four with mipmaps:
        'linear_mipmap_linear' and so on."""

    @property
    def wrap_s(self) -> str:
        """'repeat', 'mirrored_repeat' or 'clamp_to_edge'."""

    @property
    def wrap_t(self) -> str: ...


class Texture:
    @property
    def name(self) -> str: ...

    @property
    def image(self) -> int | None:
        """The number of its image in :attr:`Asset.images`."""

    @property
    def sampler(self) -> int | None:
        """The number of its sampler in :attr:`Asset.samplers`."""


class Image:
    """An image of the file, not decoded: either its bytes, when it is in
    the file, or the path of the file it is in."""

    @property
    def name(self) -> str: ...

    @property
    def mime_type(self) -> str:
        """'image/png', 'image/jpeg' and the like; '' when the file does
        not say."""

    @property
    def data(self) -> Data | None: ...

    @property
    def path(self) -> str | None:
        """Where the image is, the folder of the glTF file in front of
        what it says."""


class Node:
    """A node of the file: a place, what is drawn there, and the nodes
    that are placed in it. A node that had a matrix has it as these
    three."""

    @property
    def name(self) -> str: ...

    @property
    def translation(self) -> tuple[float, float, float]: ...

    @property
    def rotation(self) -> tuple[float, float, float, float]:
        """A quaternion: x, y, z, w."""

    @property
    def scale(self) -> tuple[float, float, float]: ...

    @property
    def mesh(self) -> int | None:
        """The number of its mesh in :attr:`Asset.meshes`."""

    @property
    def children(self) -> tuple[int, ...]:
        """The numbers of its nodes in :attr:`Asset.nodes`."""

    @property
    def visible(self) -> bool:
        """False where the file hides it (``KHR_node_visibility``)."""


class Scene:
    @property
    def name(self) -> str: ...

    @property
    def nodes(self) -> tuple[int, ...]:
        """The numbers of the nodes it starts from."""


class Asset:
    """A file that was read."""

    @property
    def meshes(self) -> tuple[Mesh, ...]: ...

    @property
    def materials(self) -> tuple[Material, ...]: ...

    @property
    def textures(self) -> tuple[Texture, ...]: ...

    @property
    def samplers(self) -> tuple[Sampler, ...]: ...

    @property
    def images(self) -> tuple[Image, ...]: ...

    @property
    def nodes(self) -> tuple[Node, ...]: ...

    @property
    def scenes(self) -> tuple[Scene, ...]: ...

    @property
    def scene(self) -> int | None:
        """The number of the scene the file says is shown, or None."""

    @property
    def generator(self) -> str: ...

    @property
    def copyright(self) -> str: ...


def load(
    source: str | PathLike[str] | Buffer,
    directory: str | PathLike[str] | None = None
) -> Asset:
    """Reads a ``.gltf`` or a ``.glb``.

    :Parameters:
        `source`: path, or bytes
            The file, or what is in it. Which of the two formats it is, is
            told by how it starts.
        `directory`: path, defaults to None
            For bytes: the folder the file is from, where its buffers and
            images are looked for. Without it, a file given as bytes has
            to have its buffers in itself (as a ``.glb`` does), and the
            paths of its images are as the file has them.

    :raises GltfError: when the file cannot be read.
    """
