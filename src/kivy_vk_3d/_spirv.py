"""What a SPIR-V module of PySpirv's says that kivy-vk's reflection does
not: the names of an entry point's inputs and outputs, and which class of
the source each of its input buffers holds.

kivy-vk says what a program takes from outside (blocks, textures, vertex
inputs), each by the name of its variable. PySpirv calls the buffer of a
class input `uInput` or `uInput_<Class>`, and wraps the class in a
structure of its own: the class's name, with the module it comes from, is
the name of the structure inside. That is what tells the scene's buffer
from a material's own.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

__all__ = ('class_inputs', 'interface')

_MAGIC: int = 0x07230203
_OP_NAME: int = 5
_OP_ENTRY_POINT: int = 15
_OP_TYPE_ARRAY: int = 28
_OP_TYPE_RUNTIME_ARRAY: int = 29
_OP_TYPE_STRUCT: int = 30
_OP_TYPE_POINTER: int = 32
_OP_VARIABLE: int = 59
_OP_DECORATE: int = 71
_DECORATION_BLOCK: int = 2
_DECORATION_BUFFER_BLOCK: int = 3
_DECORATION_LOCATION: int = 30
_DECORATION_BINDING: int = 33
_STORAGE_INPUT: int = 1
_STORAGE_OUTPUT: int = 3


@dataclass
class _Module:
    names: dict[int, str] = field(default_factory=dict)
    locations: dict[int, int] = field(default_factory=dict)
    bindings: dict[int, int] = field(default_factory=dict)
    #: The structures that are blocks.
    blocks: set[int] = field(default_factory=set)
    #: A variable: the pointer it is, and where it is kept.
    variables: dict[int, tuple[int, int]] = field(default_factory=dict)
    #: A pointer: what it points at.
    pointers: dict[int, int] = field(default_factory=dict)
    #: A structure: what its members are.
    structures: dict[int, tuple[int, ...]] = field(default_factory=dict)
    #: A list: what its elements are.
    lists: dict[int, int] = field(default_factory=dict)
    #: An entry point: the variables it reads and writes.
    entries: dict[str, tuple[int, ...]] = field(default_factory=dict)


def _text(words: tuple[int, ...]) -> tuple[str, int]:
    # A string of SPIR-V: its bytes in words, ended by a zero byte. With
    # how many words it took.
    data = b''.join(struct.pack('<I', word) for word in words)
    end = data.index(b'\0')
    return data[:end].decode('utf-8', 'replace'), end // 4 + 1


def _read(spirv: bytes) -> _Module:
    if len(spirv) < 20 or len(spirv) % 4:
        raise ValueError('not SPIR-V: {} bytes'.format(len(spirv)))
    words = struct.unpack('<{}I'.format(len(spirv) // 4), spirv)
    if words[0] != _MAGIC:
        raise ValueError('not SPIR-V: it does not start as SPIR-V does')
    module = _Module()
    at = 5
    while at < len(words):
        count = words[at] >> 16
        code = words[at] & 0xffff
        if count == 0:
            raise ValueError('not SPIR-V: an instruction of no length')
        operands = words[at + 1:at + count]
        if code == _OP_NAME and count >= 3:
            module.names[words[at + 1]] = _text(operands[1:])[0]
        elif code == _OP_ENTRY_POINT and count >= 4:
            name, taken = _text(operands[2:])
            module.entries[name] = operands[2 + taken:]
        elif code == _OP_DECORATE and count >= 3:
            target, decoration = words[at + 1], words[at + 2]
            if decoration in (_DECORATION_BLOCK, _DECORATION_BUFFER_BLOCK):
                module.blocks.add(target)
            elif count >= 4 and decoration == _DECORATION_LOCATION:
                module.locations[target] = words[at + 3]
            elif count >= 4 and decoration == _DECORATION_BINDING:
                module.bindings[target] = words[at + 3]
        elif code == _OP_VARIABLE and count >= 4:
            module.variables[words[at + 2]] = (words[at + 1], words[at + 3])
        elif code == _OP_TYPE_POINTER and count >= 4:
            module.pointers[words[at + 1]] = words[at + 3]
        elif code == _OP_TYPE_STRUCT and count >= 2:
            module.structures[words[at + 1]] = words[at + 2:at + count]
        elif code in (_OP_TYPE_ARRAY, _OP_TYPE_RUNTIME_ARRAY) and count >= 3:
            module.lists[words[at + 1]] = words[at + 2]
        at += count
    return module


def interface(
        spirv: bytes, entry: str | None = None
) -> tuple[dict[str, int], dict[str, int]]:
    """The inputs and the outputs of an entry point: name to location.

    `entry` is the entry point's name; None for the only one there is. What
    has no location (`gl_Position`, `gl_FragCoord`) is left out. The inputs
    of a vertex stage are its vertex attributes.
    """
    module = _read(spirv)
    entries = module.entries
    if entry is None:
        if len(entries) != 1:
            raise ValueError(
                'the module has the entry points {}: name one'.format(
                    ', '.join(sorted(entries)) or 'none'))
        entry = next(iter(entries))
    if entry not in entries:
        raise ValueError('the module has no entry point "{}", only {}'.format(
            entry, ', '.join(sorted(entries)) or 'none'))
    inputs: dict[str, int] = {}
    outputs: dict[str, int] = {}
    for variable in entries[entry]:
        if variable not in module.locations:
            continue
        name = module.names.get(variable, '#{}'.format(variable))
        storage = module.variables.get(variable, (0, -1))[1]
        if storage == _STORAGE_INPUT:
            inputs[name] = module.locations[variable]
        elif storage == _STORAGE_OUTPUT:
            outputs[name] = module.locations[variable]
    return inputs, outputs


def class_inputs(spirv: bytes) -> dict[int, str]:
    """The class inputs of a PySpirv module: binding to the class's name.

    A class input is a buffer that holds one structure, or a list of one:
    the class of the source, named as PySpirv names it. A class the shader
    defines itself has its bare name (`Look`); one it imports has the
    module that defines it in front (`kivy_vk_3d.shaders.surface.Placement`),
    however it was imported.
    """
    module = _read(spirv)
    found: dict[int, str] = {}
    for variable, (pointer, _) in module.variables.items():
        block = module.pointers.get(pointer)
        if variable not in module.bindings or block not in module.blocks:
            continue
        members = module.structures.get(block, ())
        if len(members) != 1:
            continue
        held = module.lists.get(members[0], members[0])
        if held in module.structures and held in module.names:
            found[module.bindings[variable]] = module.names[held]
    return found
