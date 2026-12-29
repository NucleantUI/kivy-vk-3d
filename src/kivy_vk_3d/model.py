# Docstrings: model.pyi.

from __future__ import annotations

from io import BytesIO
from os import PathLike, fspath
from os.path import basename, exists, splitext
from typing import TYPE_CHECKING

from kivy.logger import Logger
from kivy.resources import resource_find

from kivy_vk_3d import gltf
from kivy_vk_3d.scene import Geometry, Look, Material, Node

if TYPE_CHECKING:
    from kivy.graphics.texture import Texture

__all__ = ('Model', 'load')

#: What Kivy's image loaders are asked for, by what a file says an image is.
_EXTENSIONS: dict[str, str] = {
    'image/png': 'png', 'image/jpeg': 'jpg', 'image/webp': 'webp'}

#: How a texture without mipmaps is filtered, by what a file asks for.
_FILTERS: dict[str | None, str] = {
    None: 'linear', 'linear': 'linear', 'nearest': 'nearest',
    'nearest_mipmap_nearest': 'nearest', 'nearest_mipmap_linear': 'nearest',
    'linear_mipmap_nearest': 'linear', 'linear_mipmap_linear': 'linear'}

#: What a file asks for that does without mipmaps. Anything else, and a
#: file that says nothing, gets them.
_NO_MIPMAPS: tuple[str, ...] = ('nearest', 'linear')


def _extension(image: gltf.Image) -> str:
    # By what the file says, else by how the bytes start.
    known = _EXTENSIONS.get(image.mime_type)
    if known is not None:
        return known
    start = bytes(memoryview(image.data)[:12])
    if start.startswith(b'\x89PNG'):
        return 'png'
    if start.startswith(b'\xff\xd8'):
        return 'jpg'
    if start[:4] == b'RIFF' and start[8:12] == b'WEBP':
        return 'webp'
    return 'png'


def _texture(
        image: gltf.Image, sampler: gltf.Sampler | None) -> Texture | None:
    # The image decoded by Kivy, sampled the way the file says. None, and a
    # line in the log, for one that cannot be had: the model is still
    # drawn, without it.
    asked = sampler.min_filter if sampler is not None else None
    mipmaps = asked not in _NO_MIPMAPS
    try:
        texture = _decoded(image, mipmaps)
        if mipmaps and not _whole(texture):
            # Not a power of two wide and high: Kivy makes a larger texture
            # then and hands back a part of it, which kivy-vk gives a shader
            # as a copy without mipmaps (and, today, a black one). So this
            # one does without.
            mipmaps = False
            texture = _decoded(image, False)
    except Exception as error:
        Logger.warning('kivy_vk_3d: image {!r} left out: {}'.format(
            image.name or image.path or '', error))
        return None
    # A texture of Kivy's wraps the same way in both directions.
    texture.wrap = sampler.wrap_s if sampler is not None else 'repeat'
    if sampler is not None:
        texture.mag_filter = _FILTERS[sampler.mag_filter]
    if mipmaps:
        texture.min_filter = asked or 'linear_mipmap_linear'
    else:
        texture.min_filter = _FILTERS[asked]
    return texture


def _decoded(image: gltf.Image, mipmaps: bool) -> Texture:
    from kivy.core.image import Image as CoreImage
    if image.data is not None:
        core = CoreImage(
            BytesIO(image.data.tobytes()), ext=_extension(image),
            nocache=True, mipmap=mipmaps)
    elif image.path is not None:
        core = CoreImage(
            resource_find(image.path) or image.path, nocache=True,
            mipmap=mipmaps)
    else:
        raise ValueError('the file has neither its bytes nor a path')
    texture = core.texture
    if texture is None:
        raise ValueError('nothing decodes it')
    return texture


def _whole(texture: Texture) -> bool:
    # Stored as the picture it is, all of it: what kivy-vk hands a shader
    # as it is, with its mipmaps.
    return tuple(texture.uvpos) == (0., 1.) and \
        tuple(texture.uvsize) == (1., -1.)


def _material(source: gltf.Material, textures: list[Texture | None]
              ) -> Material:
    look = Look(emissive=tuple(
        part * source.emissive_strength for part in source.emissive_factor),
        bump=source.normal_scale)
    blend = None
    if source.alpha_mode == 'blend':
        blend = 'alpha'
    elif source.alpha_mode == 'mask':
        # What is under the cutoff is thrown away by the shader: it is not
        # painted and hides nothing. The rest is painted whole.
        look.cutoff = max(source.alpha_cutoff, 1e-6)
    material = Material(
        'unlit' if source.unlit else 'textured', input=look,
        color=source.base_color_factor, blend=blend,
        double_sided=source.double_sided, name=source.name)
    maps = [('albedo', source.base_color_texture),
            ('emissive', source.emissive_texture)]
    if not source.unlit:
        # What is not lit has no bumps to show.
        maps.append(('normal', source.normal_texture))
    for sampler, index in maps:
        if index is not None and textures[index] is not None:
            material.set_texture(sampler, textures[index])
    return material


class Model:
    def __init__(
            self, root: Node, geometries: tuple[Geometry, ...] = (),
            materials: tuple[Material, ...] = (),
            textures: tuple[Texture | None, ...] = (),
            asset: gltf.Asset | None = None, name: str = '') -> None:
        self.root = root
        self.geometries = geometries
        self.materials = materials
        self.textures = textures
        self.asset = asset
        self.name = name

    def instance(self) -> Node:
        return self.root.copy()

    @property
    def bounds(self) -> tuple[tuple[float, float, float],
                              tuple[float, float, float]] | None:
        return self.root.bounds

    def __repr__(self) -> str:
        return '<Model {!r}: {} geometries, {} materials>'.format(
            self.name, len(self.geometries), len(self.materials))


def load(source: str | PathLike[str] | bytes | bytearray | memoryview,
         name: str | None = None) -> Model:
    if isinstance(source, (str, PathLike)):
        path = fspath(source)
        if not exists(path):
            path = resource_find(path) or path
        asset = gltf.load(path)
        if name is None:
            name = splitext(basename(path))[0]
    else:
        asset = gltf.load(source)
    if name is None:
        name = ''

    # A texture of the file is an image and how it is sampled: two that
    # share both share the texture. Only what a material paints with is
    # decoded: the maps of a file that nothing here reads (roughness,
    # occlusion) stay bytes.
    painted = {
        index for material in asset.materials
        for index in (
            material.base_color_texture, material.emissive_texture,
            None if material.unlit else material.normal_texture)
        if index is not None}
    decoded: dict[tuple[int, int | None], Texture | None] = {}
    textures: list[Texture | None] = []
    for index, texture in enumerate(asset.textures):
        key = (texture.image, texture.sampler)
        if texture.image is None or index not in painted:
            textures.append(None)
            continue
        if key not in decoded:
            decoded[key] = _texture(
                asset.images[texture.image],
                asset.samplers[texture.sampler]
                if texture.sampler is not None else None)
        textures.append(decoded[key])

    materials = [_material(material, textures) for material in asset.materials]
    # What a primitive without a material is painted with: made when one
    # needs it.
    plain: list[Material] = []

    def material_of(index: int | None) -> Material:
        if index is not None:
            return materials[index]
        if not plain:
            plain.append(Material('textured', name='default'))
        return plain[0]

    meshes: list[list[tuple[Geometry, Material]]] = []
    geometries: list[Geometry] = []
    for mesh in asset.meshes:
        parts = []
        for primitive in mesh.primitives:
            geometry = Geometry(
                primitive.vertices, primitive.indices, primitive.mode)
            geometries.append(geometry)
            parts.append((geometry, material_of(primitive.material)))
        meshes.append(parts)

    def build(index: int) -> Node:
        source_node = asset.nodes[index]
        node = Node(
            source_node.name, position=source_node.translation,
            quaternion=source_node.rotation, scale=source_node.scale,
            visible=source_node.visible)
        if source_node.mesh is not None:
            for geometry, material in meshes[source_node.mesh]:
                node.add_part(geometry, material)
        for child in source_node.children:
            node.add(build(child))
        return node

    if asset.scene is not None:
        roots = asset.scenes[asset.scene].nodes
    else:
        # No scene: every node that is under no other.
        under = {child for node in asset.nodes for child in node.children}
        roots = tuple(
            index for index in range(len(asset.nodes)) if index not in under)
    root = Node(name)
    for index in roots:
        root.add(build(index))
    return Model(
        root, tuple(geometries), tuple(materials + plain), tuple(textures),
        asset, name)
