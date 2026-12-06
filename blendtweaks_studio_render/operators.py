"""Operators for BlendTweaks Studio Render."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import bpy

from .engine import (
    RenderConfig,
    StudioRenderSession,
    compute_bounds,
    create_studio_rig,
    get_target_meshes,
    remove_studio_rig,
)
from .properties import (
    detect_asset_name,
    get_unique_render_dir,
    resolve_base_output_dir,
)
from . import updater


def _redraw_ui(context: bpy.types.Context) -> None:
    if context.screen:
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


class BTSR_OT_render_pack(bpy.types.Operator):
    """Render the full studio pack (Search Main, 5 Angles, Wireframe, UV Checker, 360 Turntable)"""

    bl_idname = "btsr.render_pack"
    bl_label = "Render Studio Pack"
    bl_options = {"REGISTER"}

    _timer: bpy.types.Timer | None = None
    _session: StudioRenderSession | None = None
    _current_index: int = 0
    _cancel_flag: bool = False
    _cancel_handler = None

    def _build_config(self, context: bpy.types.Context) -> RenderConfig:
        props = context.scene.btsr_props
        base_dir = resolve_base_output_dir(props.output_dir)
        asset_name = detect_asset_name(context, props)
        final_out_dir = get_unique_render_dir(base_dir, asset_name, create_subfolder=props.auto_subfolder)
        return RenderConfig(
            output_dir=final_out_dir,
            res_x=props.res_x,
            res_y=props.res_y,
            engine_mode=props.engine_mode,
            samples=props.samples,
            camera_margin=props.camera_margin,
            use_selected_only=(props.target_mode == "SELECTED"),
            render_search_main=props.render_search_main,
            render_beauty_angles=props.render_beauty_angles,
            render_wireframe=props.render_wireframe,
            render_uv_checker=props.render_uv_checker,
            render_turntable=props.render_turntable,
            turntable_frames=props.turntable_frames,
        )

    def _detach_cancel_handler(self) -> None:
        if self._cancel_handler is not None:
            if self._cancel_handler in bpy.app.handlers.render_cancel:
                bpy.app.handlers.render_cancel.remove(self._cancel_handler)
            self._cancel_handler = None

    def _finish(self, context: bpy.types.Context, cancelled: bool = False) -> None:
        wm = context.window_manager
        props = context.scene.btsr_props

        self._detach_cancel_handler()

        if self._timer is not None:
            wm.event_timer_remove(self._timer)
            self._timer = None

        wm.progress_end()

        rendered_count = 0
        out_dir = ""
        if self._session is not None:
            rendered_count = len(self._session.rendered_files)
            out_dir = str(self._session.config.output_dir)
            self._session.cleanup()
            self._session = None

        if out_dir and rendered_count > 0:
            props.last_output_dir = out_dir

        props.is_rendering = False
        props.cancel_requested = False
        props.progress_pct = 0.0
        props.progress_text = ""
        self._cancel_flag = False
        _redraw_ui(context)

        if cancelled:
            self.report({"WARNING"}, f"Studio render cancelled ({rendered_count} images saved to {out_dir}).")
        else:
            self.report({"INFO"}, f"Studio render complete! Saved {rendered_count} images to {out_dir}")

    def execute(self, context: bpy.types.Context) -> set[str]:
        """Synchronous execution (used in headless/background mode)."""
        props = context.scene.btsr_props
        config = self._build_config(context)
        meshes = get_target_meshes(context, selected_only=config.use_selected_only)

        if not meshes:
            self.report({"ERROR"}, "No visible mesh objects found to render.")
            return {"CANCELLED"}

        session = StudioRenderSession(scene=context.scene, mesh_objs=meshes, config=config)
        try:
            session.start()
            for idx in range(len(session.tasks)):
                _, cancelled = session.execute_task(idx)
                if cancelled:
                    break
        except Exception as exc:
            self.report({"ERROR"}, f"Studio render failed: {exc}")
            return {"CANCELLED"}
        finally:
            if session.rendered_files:
                props.last_output_dir = str(config.output_dir)
            session.cleanup()
            props.is_rendering = False
            props.cancel_requested = False
            props.progress_text = ""
            props.progress_pct = 0.0

        self.report({"INFO"}, f"Rendered {len(session.rendered_files)} images to {config.output_dir}")
        return {"FINISHED"}

    def invoke(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        if bpy.app.background:
            return self.execute(context)

        props = context.scene.btsr_props
        if props.is_rendering:
            self.report({"WARNING"}, "A studio render is already in progress.")
            return {"CANCELLED"}

        config = self._build_config(context)
        meshes = get_target_meshes(context, selected_only=config.use_selected_only)
        if not meshes:
            self.report({"ERROR"}, "No visible mesh objects found to render.")
            return {"CANCELLED"}

        self._session = StudioRenderSession(scene=context.scene, mesh_objs=meshes, config=config)
        try:
            self._session.start()
        except Exception as exc:
            self._session.cleanup()
            self._session = None
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        self._current_index = 0
        self._cancel_flag = False
        total = len(self._session.tasks)

        props.is_rendering = True
        props.cancel_requested = False
        props.progress_pct = 0.0
        props.progress_text = f"Starting (0/{total})..."
        _redraw_ui(context)

        def _on_render_cancel(_scene, _depsgraph=None):
            self._cancel_flag = True

        self._cancel_handler = _on_render_cancel
        bpy.app.handlers.render_cancel.append(self._cancel_handler)

        wm = context.window_manager
        wm.progress_begin(0, total)
        self._timer = wm.event_timer_add(0.15, window=context.window)
        wm.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context: bpy.types.Context, event: bpy.types.Event) -> set[str]:
        props = context.scene.btsr_props

        if event.type == "ESC" or self._cancel_flag or props.cancel_requested:
            self._finish(context, cancelled=True)
            return {"CANCELLED"}

        if event.type != "TIMER":
            return {"PASS_THROUGH"}

        if self._session is None:
            self._finish(context, cancelled=True)
            return {"CANCELLED"}

        total = len(self._session.tasks)
        if self._current_index >= total:
            self._finish(context, cancelled=False)
            return {"FINISHED"}

        task = self._session.tasks[self._current_index]
        props.progress_text = f"Rendering {task.label} ({self._current_index + 1}/{total})"
        props.progress_pct = (self._current_index / total) * 100.0
        _redraw_ui(context)

        try:
            _, frame_cancelled = self._session.execute_task(self._current_index)
        except Exception as exc:
            self.report({"ERROR"}, f"Error rendering {task.label}: {exc}")
            self._finish(context, cancelled=True)
            return {"CANCELLED"}

        if frame_cancelled or self._cancel_flag or props.cancel_requested:
            self._finish(context, cancelled=True)
            return {"CANCELLED"}

        self._current_index += 1
        context.window_manager.progress_update(self._current_index)
        props.progress_pct = (self._current_index / total) * 100.0
        _redraw_ui(context)

        if self._current_index >= total:
            self._finish(context, cancelled=False)
            return {"FINISHED"}

        return {"RUNNING_MODAL"}


class BTSR_OT_cancel_render(bpy.types.Operator):
    """Cancel the currently running studio render pack safely"""

    bl_idname = "btsr.cancel_render"
    bl_label = "Cancel Render"

    def execute(self, context: bpy.types.Context) -> set[str]:
        context.scene.btsr_props.cancel_requested = True
        self.report({"INFO"}, "Cancelling studio render...")
        return {"FINISHED"}


class BTSR_OT_preview_rig(bpy.types.Operator):
    """Spawn the 3-point studio camera and lights to preview framing in the viewport"""

    bl_idname = "btsr.preview_rig"
    bl_label = "Preview Studio Rig"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        props = context.scene.btsr_props
        meshes = get_target_meshes(context, selected_only=(props.target_mode == "SELECTED"))
        if not meshes:
            self.report({"ERROR"}, "No visible mesh objects found.")
            return {"CANCELLED"}

        _, _, center, radius = compute_bounds(meshes)
        create_studio_rig(context.scene, center, radius, camera_margin=props.camera_margin)
        self.report({"INFO"}, "Studio camera & 3-point lighting rig created in 'BTSR_Studio_Rig'.")
        return {"FINISHED"}


class BTSR_OT_clear_rig(bpy.types.Operator):
    """Remove the preview studio rig from the scene"""

    bl_idname = "btsr.clear_rig"
    bl_label = "Clear Rig"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context: bpy.types.Context) -> set[str]:
        remove_studio_rig(context.scene)
        self.report({"INFO"}, "Studio rig removed.")
        return {"FINISHED"}


class BTSR_OT_open_output(bpy.types.Operator):
    """Open the last rendered model folder (or base output folder) in file explorer"""

    bl_idname = "btsr.open_output"
    bl_label = "Open Output Folder"

    def execute(self, context: bpy.types.Context) -> set[str]:
        props = context.scene.btsr_props
        last_dir = Path(props.last_output_dir) if props.last_output_dir else None
        if last_dir and last_dir.is_dir():
            out_dir = last_dir
        else:
            out_dir = resolve_base_output_dir(props.output_dir)
            out_dir.mkdir(parents=True, exist_ok=True)

        if sys.platform == "win32":
            os.startfile(str(out_dir))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(out_dir)])
        else:
            subprocess.Popen(["xdg-open", str(out_dir)])
        return {"FINISHED"}


class BTSR_OT_check_updates(bpy.types.Operator):
    """Check GitHub Releases for a newer version of BlendTweaks Studio Render"""

    bl_idname = "btsr.check_updates"
    bl_label = "Check for Updates"

    def execute(self, context: bpy.types.Context) -> set[str]:
        ok = updater.check_for_updates_async()
        _redraw_ui(context)
        if not ok:
            self.report({"WARNING"}, updater.STATE.message)
        else:
            self.report({"INFO"}, "Checking GitHub for updates...")
        return {"FINISHED"}


CLASSES = (
    BTSR_OT_render_pack,
    BTSR_OT_cancel_render,
    BTSR_OT_preview_rig,
    BTSR_OT_clear_rig,
    BTSR_OT_open_output,
    BTSR_OT_check_updates,
)
