# 04 — Skia and PySpirv as the textures of objects

Done: see "Status" at the end. Overview: `00-overview.md`.

## Goal

What already draws on a 2D plane draws the skin of a 3D object:

    from kivy_vk_skia import SkiaPyCanvas

    class Label(SkiaPyCanvas):
        def on_first_draw(self) -> None:
            self.canvas.clear(skia.ColorWHITE)
            self.canvas.drawString('Hello', 20, 60, font, paint)

    label = Label(rect=(0, 0, 512, 512))
    scene.add(label)                             # one of the scene's pictures
    crate.material.set_texture('albedo', label)

    # Later: draw on it again, and the object shows it.
    label.canvas.drawCircle(256, 256, 40, paint)
    label.ask_update()

## Three ways, nothing new in kivy-vk

A material's texture is whatever a `VkShader` takes: a Kivy `Texture`, a
`VkImage` or a `VkCanvas`.

1. **The model's own image.** `load()` decodes it with Kivy's image
   provider into a `Texture` and gives it to the material. Nothing to do.
2. **A picture Skia drew.** A `SkiaPyCanvas` is a `VkCanvas`. Given to a
   material, its image is sampled.
3. **A picture a PySpirv shader drew.** A `VkCanvas` with a post shader, or
   a `VkRenderContext` with a `VkDraw`: canvases again.
   `kivy_vk_3d.compile.compile_picture()` compiles such a shader.
4. **A picture Kivy's own instructions drew.** In an `Fbo`, whose
   `texture` the material takes. Not in a `VkCanvas`: what Kivy's
   instructions draw there is cut to the GL viewport (the window's size, or
   that of the `Fbo` the scene is in), so a picture larger than that loses
   its edge. An `Fbo` has a size of its own.

And beside those, the material itself can be the PySpirv shader: a
procedural surface (marble, a grid, something that moves with `time`)
needs no texture at all. That is 03.

## The scene's pictures

A canvas only has an image once it has been drawn. zelda-vk puts its sheet
into the widget's canvas, far outside the window. Here the scene does it:

- Instructions added to a `Scene3D` (`scene.add(canvas)`) are its
  **pictures**, not part of the 3D world. They are drawn before the scene,
  each into its own image, and never shown by themselves.
- Being children of the scene, they flag it when they change: a Skia
  canvas that is drawn on and asked to update has the scene drawn again
  with the new picture. Nobody calls `update()` on a shader.

How "never shown": the scene draws them while a small image of its own is
the target, so what they lay over "what holds them" lands nowhere.

A picture's `rect` gives its size in pixels, and its position does not
matter.

## What to watch

- **A picture is as many pixels as its `rect` takes up where it is drawn**,
  by Kivy's matrices. Inside a scaled widget it would be larger. The scene
  draws its pictures with the matrices it is drawn with itself; if that
  turns out to surprise, they get the identity instead.
- **Skia's alpha is premultiplied.** `textured` multiplies colour by the
  texture as it is, which is right for an opaque picture. A transparent
  Skia picture on a blended material wants the `'premultiplied'` blend.
- **An animated picture redraws the scene every frame**, with every mesh
  uploaded again (00, finding 5). Fine for a few objects. It stops when
  the picture stands still.
- **An `Fbo`'s texture is copied once per frame of the Clock.** kivy-vk
  takes a texture that is not stored upright through a copy, and makes
  the copy again when the Clock has moved on. What is drawn into an `Fbo`
  shows on the object at the next frame, and the scene has to be told
  (`scene.ask_update()`), as an `Fbo` is not one of its pictures.
- **A canvas that is also in a widget tree** is drawn there, and has its
  image from that. It can still be a material's texture; the scene just is
  not told when it changes, and `scene.ask_update()` says it.

## Steps

1. `Scene3D` draws its children as pictures before its content.
2. A test with a plain `VkCanvas` holding a Kivy rectangle as the texture
   of a quad, and the change of that rectangle's colour reaching the
   scene's image. (Kept small enough for the viewport; a test with an
   `Fbo` was added beside it.)
3. A test with a PySpirv post shader as the picture.
4. In the example: a crate whose sides Skia paints, with kivy-vk-skia
   installed; the example runs without it otherwise.

## Status

Done, 2026-12-28. `Scene3D._draw_pictures` in `scene.pyx`;
`tests/test_pictures.py` (a Skia canvas, a shader picture, a shader picture
that moves) and the picture tests in `tests/test_scene.py`;
`examples/viewer`.

What the tests show: a `SkiaPyCanvas` placed far outside what is shown is
the skin of a plane, the right way up; drawing on it again and
`ask_update()` has the scene drawn again by itself; one picture serves
several materials; an animated shader picture redraws the scene at every
frame and no longer when it is stopped.

The example has a crate that skia-python paints again every second, a
ball and a screen showing a moving PySpirv picture, a floor painted by a
PySpirv material, and Kivy's widgets over it. It runs without
kivy-vk-skia and without pyspirv, with plainer things in their place.

Different from the plan: the fourth way (Kivy's own instructions, through
an `Fbo`), found when a picture came out cut.
