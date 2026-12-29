# Models for the examples

Three of Khronos's glTF sample assets, unchanged, as they are in
[glTF-Sample-Assets](https://github.com/KhronosGroup/glTF-Sample-Assets) at
commit `6927e3f720516e33929f0361d564a2c075f4b3d2`.

They are not under this repository's MIT licence. Each has its own:

| File | Licence | Credits |
|---|---|---|
| `DamagedHelmet.glb` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode) for the rebuild and the conversion to glTF; [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/legalcode) for the earlier version of the model. **Not for commercial use** | © 2018, ctxwing for the rebuild and conversion to glTF; © 2016, theblueturtle_ for the earlier version of the model |
| `Duck.glb` | [SCEA Shared Source License 1.0](SCEA.txt) | © 2006, Sony. Copyright 2005 Sony Computer Entertainment Inc. |
| `Fox.glb` | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/legalcode) for the model; [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode) for the rigging, the animation and the conversion | PixelMannen for the model; tomkranis for rigging and animation; @AsoboStudio and @scurest for the conversion to glTF |

The fox has a skeleton and three animations. The library draws it as it
stands, since it does not play skins or animations yet.

The helmet is here to look at with the examples. Its non-commercial part
means it must not go into anything that is sold: take it out of what is
built on this, or ask its authors.

`more/` is where `examples/fetch_models.py` puts other sample models. It is
not kept in git.
