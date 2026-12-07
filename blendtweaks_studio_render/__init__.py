"""BlendTweaks Studio Render — One-Click 3D Asset Studio Render Pack Addon."""

from __future__ import annotations

import bpy
from bpy.props import PointerProperty

from . import operators, properties, ui

bl_info = {
    "name": "BlendTweaks Studio Render",
    "author": "BlendTweaks",
    "version": (1, 0, 1),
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
    if properties._on_load_post not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(properties._on_load_post)
    bpy.app.timers.register(properties.apply_saved_output_dir_to_scenes, first_interval=0.1)


def unregister() -> None:
    if properties._on_load_post in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(properties._on_load_post)
    if hasattr(bpy.types.Scene, "btsr_props"):
        del bpy.types.Scene.btsr_props
    for cls in reversed(ALL_CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
