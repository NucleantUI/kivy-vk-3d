# Fetches what the loader is compiled from, into ./deps:
#
#     uv run --no-project tools/fetch_dependencies.py
#
# (--no-project: the project itself cannot be built before this has run.)
#
# - fastgltf, which reads glTF;
# - simdjson and simdutf, which fastgltf reads JSON and base64 with, each as
#   the one header and the one source file their releases come with.
#
# The versions of the two are the ones fastgltf's own CMake script fetches,
# and the hashes of their files are the ones that script checks. What is
# there already, with the right hash, is not fetched again.
#
# Nothing here is built: setup.py compiles the files into the extension.

from __future__ import annotations

import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parent.parent
DEPS: Path = ROOT / 'deps'

#: What setup.py looks at to know that everything is there, and uv to know
#: that it changed.
VERSIONS: Path = DEPS / 'versions.json'


@dataclass(frozen=True)
class File:
    #: Where it goes, from ./deps.
    path: str
    url: str
    sha256: str


@dataclass(frozen=True)
class Archive:
    #: The folder it is unpacked into, from ./deps, without the one folder
    #: the archive has at its top.
    path: str
    url: str
    sha256: str
    #: What of it is kept: the folders and files at its top.
    kept: tuple[str, ...]


FASTGLTF: str = '1.0.3'
SIMDJSON: str = '5.3.0'
SIMDUTF: str = '9.3.3'

ARCHIVES: tuple[Archive, ...] = (
    Archive(
        path='fastgltf',
        url='https://github.com/spnda/fastgltf/archive/refs/tags/'
            'v{}.tar.gz'.format(FASTGLTF),
        # Of the archive GitHub makes for the tag, as fetched 2026-12-28.
        sha256='db5216d977854a5ca80acc43d6a2211bb69fb8d536d130cb61ceef5dd5f6de82',
        kept=('include', 'src', 'LICENSE.md', 'README.md'),
    ),
)

FILES: tuple[File, ...] = (
    File(
        path='simdjson/simdjson.h',
        url='https://github.com/simdjson/simdjson/releases/download/'
            'v{}/simdjson.h'.format(SIMDJSON),
        sha256='d2a524c7614cb841b7d4d64576990c7adebc7075fa2ca46b7da2e3390e32f48d',
    ),
    File(
        path='simdjson/simdjson.cpp',
        url='https://github.com/simdjson/simdjson/releases/download/'
            'v{}/simdjson.cpp'.format(SIMDJSON),
        sha256='dc1fbb68da44d1886e2c44451650f2082e7afca2f504f1bdffbef3d0634c71bf',
    ),
    File(
        path='simdjson/LICENSE',
        url='https://raw.githubusercontent.com/simdjson/simdjson/'
            'v{}/LICENSE'.format(SIMDJSON),
        sha256='',
    ),
    File(
        path='simdutf/simdutf.h',
        url='https://github.com/simdutf/simdutf/releases/download/'
            'v{}/simdutf.h'.format(SIMDUTF),
        sha256='90d39faf26030d18a6caec00b34a09ca4855804e7c2a9d59bf93d5d506347486',
    ),
    File(
        path='simdutf/simdutf.cpp',
        url='https://github.com/simdutf/simdutf/releases/download/'
            'v{}/simdutf.cpp'.format(SIMDUTF),
        sha256='566033aa28edfaaa12aff8dfcfc720bc0dea0af1c0a0462bbd903c4cba1814b7',
    ),
    File(
        path='simdutf/LICENSE-MIT',
        url='https://raw.githubusercontent.com/simdutf/simdutf/'
            'v{}/LICENSE-MIT'.format(SIMDUTF),
        sha256='',
    ),
)


def fetch(url: str) -> bytes:
    print('fetching {}'.format(url), file=sys.stderr)
    request = urllib.request.Request(
        url, headers={'User-Agent': 'fetch_dependencies.py'})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def checked(name: str, data: bytes, sha256: str) -> bytes:
    # A file without a hash here is a licence text: read by people only.
    found = hashlib.sha256(data).hexdigest()
    if sha256 and found != sha256:
        raise SystemExit(
            '{}: its SHA-256 is {}, and {} was expected. Nothing of it was '
            'kept.'.format(name, found, sha256))
    return data


def versions() -> dict[str, str]:
    return {
        'fastgltf': FASTGLTF, 'simdjson': SIMDJSON, 'simdutf': SIMDUTF,
        'archives': ' '.join(archive.sha256 for archive in ARCHIVES),
    }


def have_file(file: File) -> bool:
    path = DEPS / file.path
    if not path.is_file():
        return False
    return not file.sha256 or \
        hashlib.sha256(path.read_bytes()).hexdigest() == file.sha256


def unpack(archive: Archive, data: bytes) -> None:
    # Only regular files and folders, under the one folder at the top of
    # the archive, and of those only what is kept.
    target = DEPS / archive.path
    shutil.rmtree(target, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as tar:
        for member in tar:
            parts = Path(member.name).parts[1:]
            if not parts or parts[0] not in archive.kept:
                continue
            if '..' in parts or not (member.isfile() or member.isdir()):
                continue
            path = target.joinpath(*parts)
            if member.isdir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            if source is not None:
                path.write_bytes(source.read())


def main() -> None:
    DEPS.mkdir(exist_ok=True)
    known: dict[str, str] = {}
    if VERSIONS.is_file():
        known = json.loads(VERSIONS.read_text())
    wanted = versions()

    for archive in ARCHIVES:
        if known.get('archives') == wanted['archives'] and \
                (DEPS / archive.path / 'include').is_dir():
            continue
        unpack(archive, checked(
            archive.path, fetch(archive.url), archive.sha256))
    for file in FILES:
        if have_file(file):
            continue
        path = DEPS / file.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(checked(file.path, fetch(file.url), file.sha256))

    # Written last: with it there, everything is.
    VERSIONS.write_text(json.dumps(wanted, indent=4) + '\n')
    print('deps: fastgltf {}, simdjson {}, simdutf {}'.format(
        FASTGLTF, SIMDJSON, SIMDUTF), file=sys.stderr)


if __name__ == '__main__':
    main()
