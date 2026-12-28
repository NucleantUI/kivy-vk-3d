# What the tests share: an Fbo to draw into and its pixels, and glTF files
# written by the tests themselves, so that what a file holds is known.

from __future__ import annotations

import base64
import json
import struct
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kivy.graphics import Fbo

Pixel = tuple[int, ...]

BLACK: Pixel = (0, 0, 0, 255)
RED: Pixel = (255, 0, 0, 255)
GREEN: Pixel = (0, 255, 0, 255)
BLUE: Pixel = (0, 0, 255, 255)
WHITE: Pixel = (255, 255, 255, 255)

# glTF's numbers for what an accessor is made of.
BYTE, UBYTE, SHORT, USHORT, UINT, FLOAT = 5120, 5121, 5122, 5123, 5125, 5126
_FORMATS: dict[int, str] = {
    BYTE: 'b', UBYTE: 'B', SHORT: 'h', USHORT: 'H', UINT: 'I', FLOAT: 'f'}
_COUNTS: dict[str, int] = {
    'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


def make_fbo(width: int, height: int,
             color: Sequence[float] = (0, 0, 0, 1)) -> Fbo:
    from kivy.graphics import ClearBuffers, ClearColor, Fbo
    fbo = Fbo(size=(width, height))
    with fbo:
        ClearColor(*color)
        ClearBuffers()
    return fbo


def at(fbo: Fbo, x: int, y: int) -> Pixel:
    # A pixel of the Fbo, y counted from the bottom as Kivy does.
    fbo.draw()
    start = (y * fbo.size[0] + x) * 4
    return tuple(fbo.pixels[start:start + 4])


def near(got: Sequence[int], want: Sequence[int], slack: int = 3) -> bool:
    return len(got) == len(want) and all(
        abs(a - b) <= slack for a, b in zip(got, want))


def png(width: int, height: int, rows: Sequence[Sequence[Pixel]]) -> bytes:
    # A PNG of RGBA pixels, the top row first.
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack('>I', len(data)) + body + struct.pack(
            '>I', zlib.crc32(body) & 0xffffffff)

    raw = b''.join(
        b'\x00' + b''.join(bytes(pixel) for pixel in row) for row in rows)
    return (
        b'\x89PNG\r\n\x1a\n' +
        chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
        chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


class GltfFile:
    """A glTF file being put together: one buffer, and the JSON over it."""

    def __init__(self) -> None:
        self.data = bytearray()
        self.json: dict = {
            'asset': {'version': '2.0', 'generator': 'kivy-vk-3d tests'},
            'bufferViews': [], 'accessors': []}

    def view(self, data: bytes, stride: int | None = None) -> int:
        while len(self.data) % 4:
            self.data.append(0)
        view = {
            'buffer': 0, 'byteOffset': len(self.data),
            'byteLength': len(data)}
        if stride is not None:
            view['byteStride'] = stride
        self.data += data
        self.json['bufferViews'].append(view)
        return len(self.json['bufferViews']) - 1

    def accessor(
            self, numbers: Sequence[float], kind: str,
            component: int = FLOAT, normalized: bool = False) -> int:
        each = _COUNTS[kind]
        count = len(numbers) // each
        accessor = {
            'bufferView': self.view(struct.pack(
                '<{}{}'.format(len(numbers), _FORMATS[component]), *numbers)),
            'componentType': component, 'count': count, 'type': kind}
        if normalized:
            accessor['normalized'] = True
        if kind == 'VEC3' and component == FLOAT:
            # A file has to say where its positions end.
            accessor['min'] = [
                min(numbers[axis::3]) for axis in range(3)]
            accessor['max'] = [
                max(numbers[axis::3]) for axis in range(3)]
        self.json['accessors'].append(accessor)
        return len(self.json['accessors']) - 1

    def add(self, key: str, value: dict) -> int:
        self.json.setdefault(key, []).append(value)
        return len(self.json[key]) - 1

    def primitive(
            self, positions: Sequence[float], *,
            indices: Sequence[int] | None = None,
            index_type: int = USHORT, mode: int | None = None,
            material: int | None = None,
            **attributes: int) -> dict:
        primitive: dict = {'attributes': {
            'POSITION': self.accessor(positions, 'VEC3'), **attributes}}
        if indices is not None:
            primitive['indices'] = self.accessor(
                indices, 'SCALAR', index_type)
        if mode is not None:
            primitive['mode'] = mode
        if material is not None:
            primitive['material'] = material
        return primitive

    def mesh(self, *primitives: dict, name: str = '') -> int:
        return self.add('meshes', {'name': name, 'primitives': list(primitives)})

    def node(self, **fields: object) -> int:
        return self.add('nodes', dict(fields))

    def scene(self, *nodes: int) -> int:
        index = self.add('scenes', {'nodes': list(nodes)})
        self.json.setdefault('scene', index)
        return index

    def image(self, data: bytes, mime: str = 'image/png') -> int:
        # In the buffer, as a .glb has its images.
        return self.add(
            'images', {'bufferView': self.view(data), 'mimeType': mime})

    def text(self) -> str:
        # A .gltf with its buffer in it.
        document = dict(self.json)
        document['buffers'] = [{
            'byteLength': len(self.data),
            'uri': 'data:application/octet-stream;base64,' +
                   base64.b64encode(bytes(self.data)).decode('ascii')}]
        return json.dumps(document)

    def binary(self) -> bytes:
        # A .glb.
        document = dict(self.json)
        document['buffers'] = [{'byteLength': len(self.data)}]
        text = json.dumps(document).encode('utf-8')
        text += b' ' * (-len(text) % 4)
        data = bytes(self.data) + b'\0' * (-len(self.data) % 4)
        return (
            struct.pack('<4sII', b'glTF', 2, 28 + len(text) + len(data)) +
            struct.pack('<I4s', len(text), b'JSON') + text +
            struct.pack('<I4s', len(data), b'BIN\0') + data)

    def write(self, folder: Path, name: str = 'model') -> Path:
        # A .gltf with its buffer in a file beside it.
        document = dict(self.json)
        document['buffers'] = [{
            'byteLength': len(self.data), 'uri': name + '.bin'}]
        (folder / (name + '.bin')).write_bytes(bytes(self.data))
        path = folder / (name + '.gltf')
        path.write_text(json.dumps(document), encoding='utf-8')
        return path


#: A square in the plane z = 0, 2 across, its corners from the bottom left
#: counter-clockwise, with what a file says of each corner.
SQUARE: tuple[float, ...] = (
    -1., -1., 0., 1., -1., 0., 1., 1., 0., -1., 1., 0.)
SQUARE_INDICES: tuple[int, ...] = (0, 1, 2, 0, 2, 3)
#: glTF's texture coordinates: (0, 0) is the top left of the image.
SQUARE_UV: tuple[float, ...] = (0., 1., 1., 1., 1., 0., 0., 0.)


def square(
        colors: Sequence[float] | None = None, uv: bool = False,
        material: dict | None = None, image: bytes | None = None,
        sampler: dict | None = None
) -> GltfFile:
    # `sampler` is how the image is read: by default its nearest pixel, at
    # its full size, and its edges held.
    file = GltfFile()
    attributes: dict[str, int] = {}
    if uv:
        attributes['TEXCOORD_0'] = file.accessor(SQUARE_UV, 'VEC2')
    if colors is not None:
        attributes['COLOR_0'] = file.accessor(
            colors, 'VEC4' if len(colors) == 16 else 'VEC3')
    index = None
    if material is not None:
        material = dict(material)
        if image is not None:
            texture = file.add('textures', {
                'source': file.image(image),
                'sampler': file.add('samplers', {
                    'magFilter': 9728, 'minFilter': 9728,
                    'wrapS': 33071, 'wrapT': 33071}
                    if sampler is None else sampler)})
            material.setdefault('pbrMetallicRoughness', {})[
                'baseColorTexture'] = {'index': texture}
        index = file.add('materials', material)
    file.scene(file.node(name='square', mesh=file.mesh(file.primitive(
        SQUARE, indices=SQUARE_INDICES, material=index, **attributes),
        name='square')))
    return file
