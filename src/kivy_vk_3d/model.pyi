"""
Models
======

A glTF file as what a scene places::

    import kivy_vk
    from kivy_vk_3d import View3D, load

    view = View3D()
    duck = load('duck.glb')
    view.scene.place(duck, position=(0, 0, 0))
    view.scene.place(duck, position=(2, 0, 0), rotation=(0, 90, 0))
    view.scene.frame()

The file is read once: every place a model is put in shares its vertices,
its textures and its materials.

Its images are decoded by Kivy's image loaders, so a file can have what
they read (PNG and JPEG everywhere). Only the images a material paints
with are decoded: the colour, the light a surface gives off, and the
normal map. The roughness and occlusion maps of a file are not used yet.

A material of the file becomes a :class:`~kivy_vk_3d.scene.Material` of
``'textured'``, or of ``'unlit'`` where the file says so, with the file's
colour, its textures (``albedo``, ``emissive``, and ``normal`` with the
file's scale as the ``bump`` of its :class:`~kivy_vk_3d.scene.Look`), its
two sides and its alpha mode: ``BLEND`` is blended, and of ``MASK`` what
is under the cutoff is not painted. The tangents of a file are not read:
which way a normal map lies on the surface is worked out where it is
drawn.

Main thread only, as it makes textures. (:func:`kivy_vk_3d.gltf.load`,
which reads the file without them, runs anywhere.)
"""

from collections.abc import Buffer
from os import PathLike

from kivy.graphics.texture import Texture

from kivy_vk_3d import gltf
from kivy_vk_3d.scene import Geometry, Material, Node

__all__ = ('Model', 'load')


class Model:
    """What :func:`load` made of a file.

    ``scene.place(model)`` puts a copy of :attr:`root` into the scene and
    returns it. The copies share what is drawn; where each is, and which
    material each of its nodes has, is its own.
    """

    root: Node
    """The file's nodes, under one node that has the model's name. It is
    not in a scene itself: it is what :meth:`instance` copies."""

    geometries: tuple[Geometry, ...]
    """One for each primitive of the file, in the file's order."""

    materials: tuple[Material, ...]
    """The file's materials, in the file's order, then the one that
    paints what has none in the file, if anything has none. They are
    shared by every copy: a changed colour shows on all of them."""

    textures: tuple[Texture | None, ...]
    """The file's textures, in the file's order. None for one that no
    material paints with, and for one whose image could not be had (the
    log says which and why)."""

    asset: gltf.Asset | None
    """The file as it was read."""

    name: str

    def __init__(
        self, root: Node, geometries: tuple[Geometry, ...] = (),
        materials: tuple[Material, ...] = (),
        textures: tuple[Texture | None, ...] = (),
        asset: gltf.Asset | None = None, name: str = ''
    ) -> None: ...

    def instance(self) -> Node:
        """A copy of :attr:`root` to put somewhere: what
        ``scene.place(model)`` adds."""

    @property
    def bounds(self) -> tuple[
            tuple[float, float, float], tuple[float, float, float]] | None:
        """The least and the greatest of what the model reaches, or None
        when it draws nothing. ``camera.frame(model.bounds)`` shows all of
        it."""


def load(
    source: str | PathLike[str] | Buffer, name: str | None = None
) -> Model:
    """Reads a ``.gltf`` or a ``.glb`` and makes it ready to draw.

    :Parameters:
        `source`: path, or bytes
            A path is looked for as it is, then among Kivy's resources
            (``kivy.resources``). Bytes have to hold everything, as a
            ``.glb`` does.
        `name`: str, defaults to None
            The model's name and that of its root node. Without one: the
            file's name without its ending.

    :raises kivy_vk_3d.gltf.GltfError: when the file cannot be read.
    """
