"""BlendTweaks Studio Render — One-Click 3D Asset Studio Render Pack Addon."""

from __future__ import annotations

import bpy
from bpy.props import PointerProperty

from . import operators, properties, ui

bl_info = {
    "name": "BlendTweaks Studio Render",
    "author": "BlendTweaks",
    "version": (1, 0, 2),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar (N) > BlendTweaks",
    "description": (
        "One-click studio render pack: 1:1 RGB(247) hero shot, 5 studio angles, "
        "clay+wireframe, UV checker, and 360-degree turntable with smart auto-framing "
        "and inverse-square 3-point lighting."
    ),
    "category": "Render",
}

ALL_CLASSES = (
    *properties.CLASSES,
    *operators.CLASSES,
    *ui.CLASSES,
)


def register() -> None:
    for cls in ALL_CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.btsr_props = PointerProperty(type=properties.BTSR_Properties)


def unregister() -> None:
    if hasattr(bpy.types.Scene, "btsr_props"):
        del bpy.types.Scene.btsr_props
    for cls in reversed(ALL_CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
