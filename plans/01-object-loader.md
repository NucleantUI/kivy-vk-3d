# 01 — Object loader: fastgltf, wrapped

Done: see "Status" at the end. Overview: `00-overview.md`.

## Goal

`kivy_vk_3d.gltf`: a glTF file read by fastgltf and handed to Python as
buffers. It knows nothing of Kivy or Vulkan, and can be used alone.

    from kivy_vk_3d import gltf

    asset = gltf.load('duck.glb')          # or bytes
    primitive = asset.meshes[0].primitives[0]
    memoryview(primitive.vertices)         # 36 bytes a vertex, see below
    memoryview(primitive.indices)          # uint32
    asset.materials[primitive.material].base_color_factor
    asset.images[0].data                   # the PNG or JPEG as it is in the file

## Where it comes from

- fastgltf 1.0.3 (MIT). C++20. Sources used: `parser.cpp`, `io.cpp`,
  `base64.cpp`, `crc32.cpp`, `uri.cpp`, `validate.cpp`. Not `exporter.cpp`:
  nothing is written.
- simdjson 5.3.0 and simdutf 9.3.3 (MIT / Apache 2.0), each one `.h` and one
  `.cpp`, the versions and hashes fastgltf's own CMake script pins. simdutf
  with its base64 feature only, as fastgltf builds it.

## Shape

Three layers, each small:

1. **`gltf_shim.h` / `gltf_shim.cpp`**: C++ that uses fastgltf and exposes a
   plain C interface. `kv3d_gltf_load_path` and `kv3d_gltf_load_bytes`
   return one struct of flat arrays that own their memory; `kv3d_gltf_free`
   lets go of it. All of fastgltf's variants, optionals and templates stay
   inside this file.
2. **`gltf.pyx`**: Cython classes over those arrays. Each array is exposed
   through the buffer protocol without a copy, and keeps the asset alive
   while a `memoryview` of it is held.
3. **`gltf.pyi`**: the documentation, as kivy-vk keeps it.

## What is read

| From the file | As |
|---|---|
| Primitives | One interleaved vertex array and one index array each |
| `POSITION`, `NORMAL`, `TEXCOORD_0`, `COLOR_0` | The standard vertex (below), whatever type the accessor has: fastgltf converts, and handles sparse accessors and byte strides |
| Indices | `uint32`. A primitive without indices gets 0, 1, 2, … |
| Modes | Triangles, strips, lines, points pass through as the topology. A fan becomes triangles and a line loop a line strip |
| Materials | Name, base colour factor, metallic and roughness factors, emissive factor and strength, alpha mode and cutoff, double sided, unlit, and the number of each of its five textures |
| Textures, samplers | Which image, wrapping, filters |
| Images | The encoded bytes and their MIME type; a path for a file beside the glTF |
| Nodes | Name, translation, rotation and scale (a matrix is taken apart into them), mesh, children, whether it is visible |
| Scenes | Their root nodes, and which is the default |

**The standard vertex**, 36 bytes, the same for every primitive so that one
vertex stage draws them all:

| Offset | What | Format |
|---|---|---|
| 0 | position | 3 × float32 |
| 12 | normal | 3 × float32 |
| 24 | texcoord | 2 × float32, as in the file: (0, 0) is the top left of the image |
| 32 | colour | 4 × uint8, normalised; white when the file has none |

A primitive without normals gets them worked out from its triangles. One
without texture coordinates gets zeros.

Not read now: skins, animations, morph targets, tangents, second texture
coordinates, cameras, lights, and the compression extensions (the load
fails with a message that names the extension the file requires).

## Checked already

- fastgltf 1.0.3's sources and what its CMake script downloads, 2026-12-28.
  Its interface differs from the 0.x one in places: the shim is written
  against these headers, not from memory.
- This machine: clang with C++20, `cmake` not needed (the sources are
  compiled by setuptools as part of the extension).

## What to watch

- **C++20 for the shim and fastgltf only.** The Cython-generated file is
  compiled as it always is. setuptools compiles every source of an
  extension with the same flags, so `-std=c++20` goes to all of them; that
  has to be accepted by Cython's output too (it is, for Cython 3.1+).
- **macOS 11 as the oldest system**, as kivy-vk has it. fastgltf uses
  `std::filesystem`, which needs 10.15. If it uses anything newer the
  build says so.
- **Exceptions must not leave the shim.** Every entry point catches and
  returns a message.
- **Files beside the glTF.** A `.gltf` names its `.bin` and its images by
  relative path. Buffers are loaded by fastgltf (`LoadExternalBuffers`);
  images are left as paths for Kivy to open, so that Kivy's resource
  search and Android's assets keep working.
- **Loading from bytes** has no folder to resolve paths in: only
  self-contained files (`.glb`, or `.gltf` with data URIs) load that way,
  unless the caller says the folder (`gltf.load(data, directory=...)`).
  fastgltf refuses to look for external buffers without a folder, so the
  shim asks for them only when it has one, and says which buffer is
  missing otherwise.
- **simdjson picks its code path when it runs**, by the CPU. The fallback
  for old x86 is compiled in, so nothing has to be passed for it.
- **Wheel size.** The two amalgamations are large. Measure the extension
  once it builds; strip it in release builds.

## Steps

1. `tools/fetch_dependencies.py`: download the three archives at the pinned
   versions into `deps/`, check SHA-256, unpack. Run again does nothing.
2. The shim: load, convert, free. A command-line test of it is not needed;
   the Cython module is the test surface.
3. `gltf.pyx` and `gltf.pyi`.
4. Tests on files written by the tests themselves (a triangle and a cube as
   `.gltf` with data URIs and as `.glb`, with and without normals, indices,
   16-bit and 8-bit accessors, a texture), and on one Khronos sample model
   fetched for the purpose and not kept in the repository.

## Status

Done, 2026-12-28. `src/kivy_vk_3d/gltf_shim.h`, `gltf_shim.cpp`, `gltf.pyx`,
`gltf.pyi`, `tools/fetch_dependencies.py`; `tests/test_gltf.py`, 13 tests
on files the tests write themselves.

Different from the plan:

- Nodes are handed over as translation, rotation and scale, not as a
  matrix: that is what a scene's node takes, and fastgltf takes a matrix
  apart itself.
- Bytes can be loaded with a `directory`, for a `.gltf` whose buffers are
  beside it.
- The Khronos sample models are not in the test suite, since they are not
  kept here. They were loaded and drawn by hand instead: Duck (`.glb`, and
  `.gltf` with its `.bin` and `.png` beside it), BoxTextured,
  BoxVertexColors, Fox, DamagedHelmet and AlphaBlendModeTest all load and
  look as the Khronos pictures of them do. The largest (14 556 vertices,
  46 356 indices) parses in 6 ms.
- The extension is 1.4 MB on macOS x86_64, not stripped.
