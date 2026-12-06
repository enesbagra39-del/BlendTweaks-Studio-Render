"""Scene properties for BlendTweaks Studio Render."""

from __future__ import annotations

import json
import re
from pathlib import Path

import bpy
from bpy.app.handlers import persistent
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    StringProperty,
)

DEFAULT_OUTPUT_PLACEHOLDER = ""
_SUPPRESS_SAVE = False


def _settings_file() -> Path:
    cfg_dir = bpy.utils.user_resource("CONFIG", path="blendtweaks_studio_render", create=True)
    if cfg_dir:
        return Path(cfg_dir) / "settings.json"
    return Path.home() / ".blendtweaks_studio_render.json"


def load_saved_output_dir() -> str:
    try:
        path = _settings_file()
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            val = str(data.get("output_dir", "")).strip()
            if val:
                return val
    except Exception:
        pass
    return ""


def save_output_dir(raw_path: str) -> None:
    val = (raw_path or "").strip()
    if not val:
        return
    try:
        path = _settings_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"output_dir": val}, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def _on_output_dir_changed(self, context: bpy.types.Context) -> None:
    if _SUPPRESS_SAVE:
        return
    val = (self.output_dir or "").strip()
    if val:
        save_output_dir(val)


def apply_saved_output_dir_to_scenes() -> None:
    global _SUPPRESS_SAVE
    saved = load_saved_output_dir()
    if not saved:
        return
    _SUPPRESS_SAVE = True
    try:
        for scene in bpy.data.scenes:
            props = getattr(scene, "btsr_props", None)
            if props is not None and not (props.output_dir or "").strip():
                props.output_dir = saved
    finally:
        _SUPPRESS_SAVE = False


@persistent
def _on_load_post(_dummy) -> None:
    apply_saved_output_dir_to_scenes()


def sanitize_folder_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (name or "").strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip(" ._")
    return cleaned or "Studio_Render"


def resolve_base_output_dir(raw_path: str) -> Path:
    raw = (raw_path or "").strip()
    if not raw:
        saved = load_saved_output_dir()
        if saved:
            raw = saved

    if not raw:
        if bpy.data.filepath:
            return (Path(bpy.data.filepath).parent / "studio_renders").resolve()
        return (Path.home() / "Desktop" / "BlendTweaks_Renders").resolve()

    if raw.startswith("//") and not bpy.data.filepath:
        sub = raw[2:].lstrip("/\\") or "BlendTweaks_Renders"
        return (Path.home() / "Desktop" / sub).resolve()

    return Path(bpy.path.abspath(raw)).resolve()


def resolve_output_dir(raw_path: str) -> Path:
    return resolve_base_output_dir(raw_path)


def detect_asset_name(context: bpy.types.Context, props: BTSR_Properties) -> str:
    custom = (props.asset_name or "").strip()
    if custom:
        return sanitize_folder_name(custom)

    if props.target_mode == "SELECTED":
        active = context.active_object
        if active and active.type == "MESH" and active in context.selected_objects:
            return sanitize_folder_name(active.name)
        sel_meshes = [o for o in context.selected_objects if o.type == "MESH"]
        if sel_meshes:
            return sanitize_folder_name(sel_meshes[0].name)

    if bpy.data.filepath:
        return sanitize_folder_name(Path(bpy.data.filepath).stem)

    scene_meshes = [o for o in context.scene.objects if o.type == "MESH" and not o.hide_render]
    if scene_meshes:
        return sanitize_folder_name(scene_meshes[0].name)

    return "Studio_Render"


def get_unique_render_dir(base_dir: Path, asset_name: str, create_subfolder: bool = True) -> Path:
    if not create_subfolder:
        return base_dir

    safe_name = sanitize_folder_name(asset_name)
    candidate = base_dir / safe_name
    if not candidate.exists():
        return candidate

    index = 2
    while True:
        candidate = base_dir / f"{safe_name}_{index:02d}"
        if not candidate.exists():
            return candidate
        index += 1


from .engine import (
    STUDIO_COLLECTION_NAME,
    compute_bounds,
    create_studio_rig,
    get_target_meshes,
)


def _on_framing_changed(self, context: bpy.types.Context) -> None:
    if self.is_rendering or STUDIO_COLLECTION_NAME not in bpy.data.collections:
        return
    meshes = get_target_meshes(context, selected_only=(self.target_mode == "SELECTED"))
    if not meshes:
        return
    _, _, center, radius = compute_bounds(meshes)
    create_studio_rig(context.scene, center, radius, camera_margin=self.camera_margin)


class BTSR_Properties(bpy.types.PropertyGroup):
    output_dir: StringProperty(
        name="Output Folder",
        description="Base folder where rendered model folders will be saved (remembered across Blender sessions)",
        default=DEFAULT_OUTPUT_PLACEHOLDER,
        subtype="DIR_PATH",
        update=_on_output_dir_changed,
    )

    asset_name: StringProperty(
        name="Model Name",
        description="Optional folder name for this render. Leave empty to auto-detect from selected mesh or .blend name",
        default="",
    )

    auto_subfolder: BoolProperty(
        name="Auto Subfolder per Model",
        description="Automatically create a named folder for each render (adds _02, _03... if it already exists so nothing is overwritten)",
        default=True,
    )

    target_mode: EnumProperty(
        name="Target",
        description="Which mesh objects to frame and render",
        items=[
            ("ALL", "All Scene", "Center and render all visible mesh objects in the scene"),
            ("SELECTED", "Selected Only", "Center and render only currently selected mesh objects (hides others)"),
        ],
        default="ALL",
        update=_on_framing_changed,
    )

    camera_margin: FloatProperty(
        name="Camera Distance",
        description="Framing distance multiplier (1.0 = tight fit, 1.15 = balanced studio margin, higher = farther)",
        default=1.15,
        min=0.5,
        max=3.0,
        step=5,
        precision=2,
        update=_on_framing_changed,
    )

    engine_mode: EnumProperty(
        name="Engine",
        description="Render engine selection (Auto uses EEVEE first, then Cycles)",
        items=[
            ("AUTO", "Auto (EEVEE → Cycles)", "Automatically pick EEVEE if available, otherwise Cycles"),
            ("EEVEE", "EEVEE", "Fast real-time studio renders using EEVEE"),
            ("CYCLES", "Cycles", "Path-traced renders using Cycles with denoising"),
        ],
        default="AUTO",
    )

    samples: IntProperty(
        name="Samples",
        description="Render sample count",
        default=32,
        min=1,
        max=4096,
    )

    res_x: IntProperty(
        name="Width",
        description="Output width in pixels for studio, wireframe, UV, and turntable renders",
        default=1920,
        min=256,
        max=8192,
        subtype="PIXEL",
    )

    res_y: IntProperty(
        name="Height",
        description="Output height in pixels for studio, wireframe, UV, and turntable renders",
        default=1080,
        min=256,
        max=8192,
        subtype="PIXEL",
    )

    # Render passes
    render_search_main: BoolProperty(
        name="Search Main (1:1 RGB 247)",
        description="1200x1200 square marketplace hero shot on pure RGB(247,247,247) background with balanced ambient light",
        default=True,
    )

    render_beauty_angles: BoolProperty(
        name="5 Studio Beauty Angles",
        description="5 curated camera angles on a dark studio background",
        default=True,
    )

    render_wireframe: BoolProperty(
        name="Clay + Wireframe (Front & Back)",
        description="2 clay + wireframe overlay topology shots (front and back)",
        default=True,
    )

    render_uv_checker: BoolProperty(
        name="UV Checker",
        description="1024x1024 color grid UV layout verification shot",
        default=True,
    )

    render_turntable: BoolProperty(
        name="360° Turntable",
        description="Full 360-degree rotating PNG image sequence",
        default=True,
    )

    turntable_frames: IntProperty(
        name="Turntable Frames",
        description="Number of frames in the 360-degree turntable sequence",
        default=36,
        min=4,
        max=360,
    )

    # Runtime UI status
    is_rendering: BoolProperty(name="Is Rendering", default=False)
    cancel_requested: BoolProperty(name="Cancel Requested", default=False)
    progress_text: StringProperty(name="Status", default="")
    progress_pct: FloatProperty(name="Progress", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE")
    last_output_dir: StringProperty(name="Last Output Folder", default="")


CLASSES = (BTSR_Properties,)
