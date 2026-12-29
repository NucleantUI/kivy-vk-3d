"""Brings more of Khronos's glTF sample models into examples/models/more.

    uv run --no-project examples/fetch_models.py

The gallery (examples/gallery/main.py) shows what is there, and
`examples/viewer/main.py examples/models/more/BoxTextured.glb` puts one
into the room.

Each file comes from one commit of
https://github.com/KhronosGroup/glTF-Sample-Assets and is checked against
the hash written here before it is kept. The models have licences of their
own, which this prints: read them before using a model for anything else.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

COMMIT: str = '6927e3f720516e33929f0361d564a2c075f4b3d2'
SOURCE: str = (
    'https://raw.githubusercontent.com/KhronosGroup/glTF-Sample-Assets/'
    '{commit}/Models/{name}/glTF-Binary/{name}.glb')
ABOUT: str = (
    'https://github.com/KhronosGroup/glTF-Sample-Assets/blob/'
    '{commit}/Models/{name}/README.md')

#: Name, SHA-256, megabytes, and what its licence is.
MODELS: tuple[tuple[str, str, float, str], ...] = (
    ('AlphaBlendModeTest',
     '37c3577d143071b42dd46e9d942b157837eb25c6340112171d7faecaa987b14e', 3.0,
     'CC BY 4.0 (Analytical Graphics, Inc., Ed Mackey)'),
    ('BoxTextured',
     'b510eca2e2ef33f62f9ed57d6e7ce2d10ebb2bdebc4a8e59d347719ba81abdf4', .01,
     'CC BY 4.0 (Cesium); the logo on it is a trademark of Cesium'),
    ('BoxVertexColors',
     '9c48227f33b0ba2fbcf23b98ebf60d1c8ae0c6e6c5281e0aa3cc58affee10382', .01,
     'CC0 1.0 (Marco Hutter)'),
)

INTO: Path = Path(__file__).resolve().parent / 'models' / 'more'


def fetch(name: str, sha256: str) -> str:
    target = INTO / (name + '.glb')
    if target.is_file() and \
            hashlib.sha256(target.read_bytes()).hexdigest() == sha256:
        return 'there already'
    url = SOURCE.format(commit=COMMIT, name=name)
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    found = hashlib.sha256(data).hexdigest()
    if found != sha256:
        raise SystemExit(
            '{}: not the file expected (SHA-256 {}). Nothing was kept.'.format(
                url, found))
    target.write_bytes(data)
    return 'fetched'


def main() -> None:
    INTO.mkdir(parents=True, exist_ok=True)
    for name, sha256, megabytes, licence in MODELS:
        print('{}.glb ({} MB): '.format(name, megabytes), end='', flush=True)
        print(fetch(name, sha256))
        print('    licence: {}'.format(licence))
        print('    {}'.format(ABOUT.format(commit=COMMIT, name=name)))
    print('In', INTO)


if __name__ == '__main__':
    sys.exit(main())
