"""N-Panel UI for BlendTweaks Studio Render."""

from __future__ import annotations

import bpy

from . import updater
from .engine import STUDIO_COLLECTION_NAME
from .properties import (
    detect_asset_name,
    get_unique_render_dir,
    resolve_base_output_dir,
)


def _count_total_shots(props) -> int:
    total = 0
    if props.render_search_main:
        total += 1
    if props.render_beauty_angles:
        total += 5
    if props.render_wireframe:
        total += 2
    if props.render_uv_checker:
        total += 1
    if props.render_turntable:
        total += props.turntable_frames
    return total


class BTSR_PT_main_panel(bpy.types.Panel):
    bl_label = "BlendTweaks Studio Render"
    bl_idname = "BTSR_PT_main_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "BlendTweaks"

    def draw(self, context: bpy.types.Context) -> None:
        layout = self.layout
        props = context.scene.btsr_props

        # Target & Framing
        box = layout.box()
        box.label(text="Target & Framing", icon="OUTLINER_OB_CAMERA")
        toggle = box.row(align=True)
        toggle.prop(props, "target_mode", expand=True)
        box.prop(props, "camera_margin", slider=True)

        # Output & Auto Folder Organization
        box = layout.box()
        box.label(text="Output Folder", icon="FILE_FOLDER")
        row = box.row(align=True)
        row.prop(props, "output_dir", text="")
        row.operator("btsr.open_output", text="", icon="FOLDER_REDIRECT")
        box.prop(props, "auto_subfolder")
        if props.auto_subfolder:
            box.prop(props, "asset_name", text="Name", placeholder="Auto (Model / File Name)")

        base_dir = resolve_base_output_dir(props.output_dir)
        asset_name = detect_asset_name(context, props)
        preview_dir = get_unique_render_dir(base_dir, asset_name, create_subfolder=props.auto_subfolder)
        sub = box.row()
        sub.scale_y = 0.75
        if props.auto_subfolder:
            sub.label(text=f"→ {base_dir.name}/{preview_dir.name}/", icon="INFO")
        else:
            sub.label(text=f"→ {base_dir.name}/", icon="INFO")

        # Engine & Resolution
        box = layout.box()
        box.label(text="Render Settings", icon="SCENE")
        box.prop(props, "engine_mode")
        box.prop(props, "samples")
        row = box.row(align=True)
        row.prop(props, "res_x", text="W")
        row.prop(props, "res_y", text="H")

        # Render Passes
        box = layout.box()
        total_shots = _count_total_shots(props)
        box.label(text=f"Render Passes ({total_shots} images)", icon="RENDER_STILL")
        col = box.column(align=True)
        col.prop(props, "render_search_main")
        col.prop(props, "render_beauty_angles")
        col.prop(props, "render_wireframe")
        col.prop(props, "render_uv_checker")
        col.prop(props, "render_turntable")
        if props.render_turntable:
            sub = col.row()
            sub.prop(props, "turntable_frames", text="Frames")

        # Studio Rig Preview
        row = layout.row(align=True)
        row.operator("btsr.preview_rig", text="Preview Rig", icon="LIGHT_AREA")
        has_rig = STUDIO_COLLECTION_NAME in bpy.data.collections
        sub_clear = row.row(align=True)
        sub_clear.enabled = has_rig
        sub_clear.operator("btsr.clear_rig", text="Clear Rig", icon="TRASH")

        layout.separator(factor=0.5)

        # Main Render Action / Progress + Cancel
        if props.is_rendering:
            prog_box = layout.box()
            prog_box.label(text=props.progress_text or "Rendering...", icon="TIME")
            prog_box.prop(props, "progress_pct", text="Progress", slider=True)
            cancel_row = prog_box.row()
            cancel_row.scale_y = 1.2
            cancel_row.operator("btsr.cancel_render", text="Cancel Render (or press ESC)", icon="CANCEL")
        else:
            btn_row = layout.row()
            btn_row.scale_y = 1.6
            btn_row.enabled = total_shots > 0
            btn_row.operator(
                "btsr.render_pack",
                text=f"Render Studio Pack ({total_shots})",
                icon="RENDER_ANIMATION",
            )

        # Footer / Community Links & Updates
        layout.separator(factor=0.5)
        foot = layout.box()
        foot.label(text=f"BlendTweaks Studio Render v{updater.CURRENT_VERSION_STR}", icon="FUND")
        links = foot.row(align=True)
        op_yt = links.operator("wm.url_open", text="YouTube", icon="PLAY")
        op_yt.url = "https://www.youtube.com/@BlendTweaks"
        op_gh = links.operator("wm.url_open", text="GitHub", icon="URL")
        op_gh.url = "https://github.com/enesbagra39-del/BlendTweaks-Studio-Render"
        op_gr = links.operator("wm.url_open", text="Support", icon="HEART")
        op_gr.url = "https://gaydor05.gumroad.com"

        st = updater.STATE
        if st.status == "update_available":
            upd_row = foot.row()
            upd_row.alert = True
            op_dl = upd_row.operator("wm.url_open", text=f"Download {st.latest_version}", icon="IMPORT")
            op_dl.url = st.release_url
        else:
            upd_row = foot.row()
            upd_row.enabled = (st.status != "checking")
            btn_text = st.message if st.message else "Check for Updates"
            upd_row.operator("btsr.check_updates", text=btn_text, icon="FILE_REFRESH")


CLASSES = (BTSR_PT_main_panel,)
