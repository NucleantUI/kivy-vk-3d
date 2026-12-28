"""What the stages of a SPIR-V module hand each other, by name.

kivy-vk says what a program takes from outside (blocks, textures, vertex
inputs). It does not say what the vertex stage hands the fragment stage,
and that is where a material and the library's vertex stage have to agree.
"""

from __future__ import annotations

import struct

__all__ = ('interface', 'mismatch')

_MAGIC: int = 0x07230203
_OP_NAME: int = 5
_OP_ENTRY_POINT: int = 15
_OP_VARIABLE: int = 59
_OP_DECORATE: int = 71
_DECORATION_LOCATION: int = 30
_STORAGE_INPUT: int = 1
_STORAGE_OUTPUT: int = 3


def _text(words: tuple[int, ...]) -> tuple[str, int]:
    # A string of SPIR-V: its bytes in words, ended by a zero byte. With
    # how many words it took.
    data = b''.join(struct.pack('<I', word) for word in words)
    end = data.index(b'\0')
    return data[:end].decode('utf-8', 'replace'), end // 4 + 1


def interface(
        spirv: bytes, entry: str | None = None
) -> tuple[dict[str, int], dict[str, int]]:
    """The inputs and the outputs of an entry point: name to location.

    `entry` is the entry point's name; None for the only one there is. What
    has no location (`gl_Position`, `gl_FragCoord`) is left out.
    """
    if len(spirv) < 20 or len(spirv) % 4:
        raise ValueError('not SPIR-V: {} bytes'.format(len(spirv)))
    words = struct.unpack('<{}I'.format(len(spirv) // 4), spirv)
    if words[0] != _MAGIC:
        raise ValueError('not SPIR-V: it does not start as SPIR-V does')
    names: dict[int, str] = {}
    locations: dict[int, int] = {}
    storage: dict[int, int] = {}
    entries: dict[str, tuple[int, ...]] = {}
    at = 5
    while at < len(words):
        count = words[at] >> 16
        code = words[at] & 0xffff
        if count == 0:
            raise ValueError('not SPIR-V: an instruction of no length')
        operands = words[at + 1:at + count]
        if code == _OP_NAME:
            names[operands[0]] = _text(operands[1:])[0]
        elif code == _OP_ENTRY_POINT:
            name, taken = _text(operands[2:])
            entries[name] = operands[2 + taken:]
        elif code == _OP_DECORATE and len(operands) >= 3 and \
                operands[1] == _DECORATION_LOCATION:
            locations[operands[0]] = operands[2]
        elif code == _OP_VARIABLE:
            storage[operands[1]] = operands[2]
        at += count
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
        if variable not in locations:
            continue
        name = names.get(variable, '#{}'.format(variable))
        if storage.get(variable) == _STORAGE_INPUT:
            inputs[name] = locations[variable]
        elif storage.get(variable) == _STORAGE_OUTPUT:
            outputs[name] = locations[variable]
    return inputs, outputs


def mismatch(written: dict[str, int], read: dict[str, int]) -> str | None:
    """What a fragment stage reads that the vertex stage does not write
    there, in words; None when everything it reads is written.

    The names differ by their first letter (`v_uv` is written, `f_uv` is
    read), so places are compared: what is read at a place has to be what
    is written at it.
    """
    by_place = {place: name for name, place in written.items()}
    wrong = []
    for name, place in sorted(read.items(), key=lambda item: item[1]):
        there = by_place.get(place)
        if there is None:
            wrong.append('{} at {}, where nothing is written'.format(
                name, place))
        elif there.split('_', 1)[-1] != name.split('_', 1)[-1]:
            wrong.append('{} at {}, where {} is written'.format(
                name, place, there))
    return '; '.join(wrong) or None
