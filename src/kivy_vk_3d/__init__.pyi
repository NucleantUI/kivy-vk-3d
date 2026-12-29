"""
kivy-vk-3d
==========

Objects in space on kivy-vk's Vulkan window: models loaded from glTF
files, painted with textures, placed in a scene and seen through a camera
that can be moved round them. Kivy does the rest of the screen, and what
it, Skia or a PySpirv shader draws on a plane can be the skin of an
object.

``import kivy_vk`` comes first in an app, before anything else of Kivy::

    import kivy_vk
    from kivy_vk_3d import View3D, Geometry, Material, load

==============================  =========================================
:mod:`kivy_vk_3d.scene`         :class:`Scene3D`, :class:`Camera`,
                                :class:`Node`, :class:`Geometry`,
                                :class:`Material`, :class:`Look`
:mod:`kivy_vk_3d.model`         :func:`load` and the :class:`Model` it
                                makes of a glTF file
:mod:`kivy_vk_3d.view`          :class:`View3D`, the widget
:mod:`kivy_vk_3d.controls`      :class:`OrbitControl`
:mod:`kivy_vk_3d.gltf`          the file itself, as buffers
:mod:`kivy_vk_3d.compile`       compiling a material written in PySpirv
``kivy_vk_3d.shaders``          what such a material imports (PySpirv)
==============================  =========================================
"""

from kivy_vk_3d.controls import OrbitControl as OrbitControl
from kivy_vk_3d.model import Model as Model, load as load
from kivy_vk_3d.scene import (
    SHIPPED_SHADERS as SHIPPED_SHADERS, Camera as Camera,
    Geometry as Geometry, Look as Look, Material as Material, Node as Node,
    Scene3D as Scene3D)
from kivy_vk_3d.view import View3D as View3D

__all__ = (
    'Camera', 'Geometry', 'Look', 'Material', 'Model', 'Node',
    'OrbitControl', 'Scene3D', 'View3D', 'SHIPPED_SHADERS', 'load')

__version__: str
