"""Core studio rendering engine for BlendTweaks Studio Render.

Preserves exact framing, 3-point distance-squared studio lighting, world
LightPath separation, clay+wireframe, UV checker, and 360 turntable logic,
while safely snapshotting and restoring the user's Blender scene.
"""

from __future__ import annotations

from array import array
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

STUDIO_COLLECTION_NAME = "BTSR_Studio_Rig"
STUDIO_WORLD_NAME = "BTSR_Studio_World"

BEAUTY_ANGLES: list[tuple[str, float, float]] = [
    ("02_angle_1.png", 35.0, 18.0),
    ("03_angle_2.png", 130.0, 20.0),
    ("04_angle_3.png", 225.0, 18.0),
    ("05_angle_4.png", 315.0, 28.0),
    ("06_angle_5.png", 0.0, 38.0),
]


@dataclass
class RenderConfig:
    output_dir: Path
    res_x: int = 1920
    res_y: int = 1080
    engine_mode: str = "AUTO"  # AUTO, EEVEE, CYCLES
    samples: int = 32
    camera_margin: float = 1.15
    use_selected_only: bool = False
    render_search_main: bool = True
    render_beauty_angles: bool = True
    render_wireframe: bool = True
    render_uv_checker: bool = True
    render_turntable: bool = True
    turntable_frames: int = 36


@dataclass
class RenderTask:
    kind: str  # "search_main", "beauty", "wireframe", "uv_checker", "turntable"
    label: str
    filepath: Path
    azimuth_deg: float
    elev_deg: float
    distance_mult: float = 1.0


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def get_target_meshes(context: bpy.types.Context, selected_only: bool = False) -> list[bpy.types.Object]:
    if selected_only:
        return [obj for obj in context.selected_objects if obj.type == "MESH" and not obj.hide_render]
    return [obj for obj in context.scene.objects if obj.type == "MESH" and not obj.hide_render]


def compute_bounds(mesh_objs: list[bpy.types.Object]) -> tuple[Vector, Vector, Vector, float]:
    min_v = Vector((float("inf"), float("inf"), float("inf")))
    max_v = Vector((float("-inf"), float("-inf"), float("-inf")))
    for obj in mesh_objs:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_v.x = min(min_v.x, wc.x)
            min_v.y = min(min_v.y, wc.y)
            min_v.z = min(min_v.z, wc.z)
            max_v.x = max(max_v.x, wc.x)
            max_v.y = max(max_v.y, wc.y)
            max_v.z = max(max_v.z, wc.z)
    center = (min_v + max_v) * 0.5
    radius = max((max_v - min_v).length * 0.5, 0.01)
    return min_v, max_v, center, radius


def resolve_render_engine(engine_mode: str) -> str:
    available = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    if engine_mode == "CYCLES" and "CYCLES" in available:
        return "CYCLES"
    if engine_mode == "EEVEE":
        if "BLENDER_EEVEE" in available:
            return "BLENDER_EEVEE"
        if "BLENDER_EEVEE_NEXT" in available:
            return "BLENDER_EEVEE_NEXT"
    # AUTO (exact priority from original render_export.py)
    if "BLENDER_EEVEE" in available:
        return "BLENDER_EEVEE"
    if "BLENDER_EEVEE_NEXT" in available:
        return "BLENDER_EEVEE_NEXT"
    if "CYCLES" in available:
        return "CYCLES"
    return available[0]


def setup_render_engine(scene: bpy.types.Scene, res_x: int, res_y: int, engine_mode: str = "AUTO", samples: int = 32) -> None:
    engine = resolve_render_engine(engine_mode)
    scene.render.engine = engine

    if engine in {"BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"}:
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = samples
    elif engine == "CYCLES":
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False


def set_world_color(
    world: bpy.types.World,
    rgb_srgb: tuple[float, float, float],
    strength: float = 1.0,
    ambient_strength: float | None = None,
) -> None:
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    cam_bg = nt.nodes.new(type="ShaderNodeBackground")
    cam_bg.inputs["Color"].default_value = (
        srgb_to_linear(rgb_srgb[0]),
        srgb_to_linear(rgb_srgb[1]),
        srgb_to_linear(rgb_srgb[2]),
        1.0,
    )
    cam_bg.inputs["Strength"].default_value = strength
    out = nt.nodes.new(type="ShaderNodeOutputWorld")

    # Camera sees exact target background color while object receives balanced ambient light
    if ambient_strength is not None:
        amb_bg = nt.nodes.new(type="ShaderNodeBackground")
        amb_bg.inputs["Color"].default_value = (0.5, 0.52, 0.56, 1.0)
        amb_bg.inputs["Strength"].default_value = ambient_strength

        lp = nt.nodes.new(type="ShaderNodeLightPath")
        mix = nt.nodes.new(type="ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
        nt.links.new(amb_bg.outputs["Background"], mix.inputs[1])
        nt.links.new(cam_bg.outputs["Background"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(cam_bg.outputs["Background"], out.inputs["Surface"])


def place_camera(cam_obj: bpy.types.Object, center: Vector, distance: float, azimuth_deg: float, elev_deg: float) -> None:
    az = math.radians(azimuth_deg)
    el = math.radians(elev_deg)
    x = center.x + distance * math.cos(el) * math.sin(az)
    y = center.y - distance * math.cos(el) * math.cos(az)
    z = center.z + distance * math.sin(el)
    cam_obj.location = Vector((x, y, z))


def get_or_create_studio_collection(scene: bpy.types.Scene) -> bpy.types.Collection:
    coll = bpy.data.collections.get(STUDIO_COLLECTION_NAME)
    if coll is None:
        coll = bpy.data.collections.new(STUDIO_COLLECTION_NAME)
        scene.collection.children.link(coll)
    elif coll.name not in scene.collection.children:
        scene.collection.children.link(coll)
    return coll


def remove_studio_rig(scene: bpy.types.Scene) -> None:
    coll = bpy.data.collections.get(STUDIO_COLLECTION_NAME)
    if coll is None:
        return

    prev_cam_name = coll.get("btsr_prev_camera", "")
    rig_cam_active = scene.camera is not None and scene.camera.name in coll.objects

    for obj in list(coll.objects):
        data = obj.data
        obj_type = obj.type
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and data.users == 0:
            if obj_type == "CAMERA":
                bpy.data.cameras.remove(data)
            elif obj_type == "LIGHT":
                bpy.data.lights.remove(data)
    if coll.name in scene.collection.children:
        scene.collection.children.unlink(coll)
    if coll.users == 0:
        bpy.data.collections.remove(coll)

    if rig_cam_active:
        prev_cam = bpy.data.objects.get(prev_cam_name) if prev_cam_name else None
        if prev_cam and prev_cam.type == "CAMERA":
            scene.camera = prev_cam
        else:
            fallback = next((o for o in scene.objects if o.type == "CAMERA"), None)
            scene.camera = fallback


def create_studio_rig(
    scene: bpy.types.Scene, center: Vector, radius: float, camera_margin: float = 1.15
) -> tuple[bpy.types.Object, bpy.types.Object, float, list[bpy.types.Object]]:
    prev_cam_name = scene.camera.name if (scene.camera and scene.camera.name != "Studio_Camera") else ""
    remove_studio_rig(scene)
    coll = get_or_create_studio_collection(scene)
    if prev_cam_name:
        coll["btsr_prev_camera"] = prev_cam_name

    created_objs: list[bpy.types.Object] = []

    # Target Empty (smart framing center)
    target = bpy.data.objects.new("Studio_Target", None)
    target.location = center
    coll.objects.link(target)
    created_objs.append(target)

    # Studio Camera
    cam_data = bpy.data.cameras.new("Studio_Camera")
    cam_data.lens = 50.0
    cam_data.clip_start = max(0.001, radius * 0.01)
    cam_data.clip_end = max(1000.0, radius * 100.0)
    cam_obj = bpy.data.objects.new("Studio_Camera", cam_data)
    coll.objects.link(cam_obj)
    created_objs.append(cam_obj)
    scene.camera = cam_obj

    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    # Distance calculation: 1.0 fits bounding sphere; default 1.15 adds clean studio margin
    fov = cam_data.angle_y if hasattr(cam_data, "angle_y") else cam_data.angle
    distance = (radius / math.sin(max(fov * 0.5, 0.2))) * max(camera_margin, 0.5)

    # 3-Point Studio Lighting (inverse-square scaled by distance^2)
    light_specs = [
        ("Studio_Key", (distance * 0.85, -distance * 0.85, distance * 0.9), 26.0 * (distance ** 2), (1.0, 0.98, 0.95)),
        ("Studio_Fill", (-distance * 0.95, -distance * 0.6, distance * 0.45), 11.0 * (distance ** 2), (0.92, 0.96, 1.0)),
        ("Studio_Rim", (0.0, distance * 1.0, distance * 0.75), 16.0 * (distance ** 2), (1.0, 1.0, 1.0)),
    ]
    for name, offset, energy, color in light_specs:
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = max(energy, 0.12)
        ldata.size = max(radius * 1.6, 0.05)
        ldata.color = color
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        lobj.location = center + Vector(offset)
        coll.objects.link(lobj)
        created_objs.append(lobj)
        lt = lobj.constraints.new(type="TRACK_TO")
        lt.target = target
        lt.track_axis = "TRACK_NEGATIVE_Z"
        lt.up_axis = "UP_Y"

    place_camera(cam_obj, center, distance, azimuth_deg=35.0, elev_deg=20.0)
    return cam_obj, target, distance, created_objs


def build_clay_and_wire_materials() -> tuple[bpy.types.Material, bpy.types.Material]:
    clay = bpy.data.materials.new("BTSR_Studio_Clay_Mat")
    clay.use_nodes = True
    bsdf = clay.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.72, 0.74, 0.78, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.65

    wire = bpy.data.materials.new("BTSR_Studio_Wire_Mat")
    wire.use_nodes = True
    wbsdf = wire.node_tree.nodes.get("Principled BSDF")
    if wbsdf:
        wbsdf.inputs["Base Color"].default_value = (0.04, 0.05, 0.07, 1.0)
        wbsdf.inputs["Roughness"].default_value = 0.8
    return clay, wire


def build_uv_checker_material() -> tuple[bpy.types.Material, bpy.types.Image]:
    mat = bpy.data.materials.new("BTSR_Studio_UV_Checker_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")

    img = bpy.data.images.new("BTSR_Studio_UV_Grid", width=1024, height=1024)
    img.generated_type = "COLOR_GRID"

    tex = nt.nodes.new(type="ShaderNodeTexImage")
    tex.image = img

    if bsdf:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.55
    return mat, img


def build_render_queue(config: RenderConfig) -> list[RenderTask]:
    renders_dir = config.output_dir
    turntable_dir = renders_dir / "turntable"
    tasks: list[RenderTask] = []

    if config.render_search_main:
        tasks.append(
            RenderTask(
                kind="search_main",
                label="01_search_main.png",
                filepath=renders_dir / "01_search_main.png",
                azimuth_deg=35.0,
                elev_deg=20.0,
                distance_mult=1.0,
            )
        )

    if config.render_beauty_angles:
        for fname, az, el in BEAUTY_ANGLES:
            tasks.append(
                RenderTask(
                    kind="beauty",
                    label=fname,
                    filepath=renders_dir / fname,
                    azimuth_deg=az,
                    elev_deg=el,
                )
            )

    if config.render_turntable and config.turntable_frames > 0:
        for i in range(config.turntable_frames):
            az = (360.0 / config.turntable_frames) * i
            fname = f"frame_{i + 1:03d}.png"
            tasks.append(
                RenderTask(
                    kind="turntable",
                    label=f"turntable/{fname}",
                    filepath=turntable_dir / fname,
                    azimuth_deg=az,
                    elev_deg=18.0,
                )
            )

    if config.render_wireframe:
        tasks.append(
            RenderTask(
                kind="wireframe",
                label="07_wireframe.png",
                filepath=renders_dir / "07_wireframe.png",
                azimuth_deg=35.0,
                elev_deg=20.0,
            )
        )
        tasks.append(
            RenderTask(
                kind="wireframe",
                label="08_wireframe_back.png",
                filepath=renders_dir / "08_wireframe_back.png",
                azimuth_deg=215.0,
                elev_deg=22.0,
            )
        )

    if config.render_uv_checker:
        tasks.append(
            RenderTask(
                kind="uv_checker",
                label="09_uv_checker.png",
                filepath=renders_dir / "09_uv_checker.png",
                azimuth_deg=35.0,
                elev_deg=20.0,
            )
        )

    return tasks


@dataclass
class StudioRenderSession:
    """Manages non-destructive setup, step-by-step execution, and full scene cleanup."""

    scene: bpy.types.Scene
    mesh_objs: list[bpy.types.Object]
    config: RenderConfig
    tasks: list[RenderTask] = field(default_factory=list)
    rendered_files: list[str] = field(default_factory=list)

    # Internal state
    _saved_scene: dict[str, Any] = field(default_factory=dict)
    _saved_hide_render: dict[str, bool] = field(default_factory=dict)
    _saved_mesh_hide_render: dict[str, bool] = field(default_factory=dict)
    _original_mesh_mats: dict[str, list[bpy.types.Material | None]] = field(default_factory=dict)
    _original_poly_mat_indices: dict[str, array] = field(default_factory=dict)
    _original_obj_slots: dict[str, list[tuple[str, bpy.types.Material | None]]] = field(default_factory=dict)
    _added_mods: list[tuple[bpy.types.Object, str]] = field(default_factory=list)
    _studio_world: bpy.types.World | None = None
    _clay_mat: bpy.types.Material | None = None
    _wire_mat: bpy.types.Material | None = None
    _uv_mat: bpy.types.Material | None = None
    _uv_img: bpy.types.Image | None = None
    _cam_obj: bpy.types.Object | None = None
    _center: Vector = field(default_factory=lambda: Vector((0.0, 0.0, 0.0)))
    _radius: float = 1.0
    _distance: float = 3.0
    _active_mode: str = ""
    _started: bool = False

    def start(self) -> None:
        if not self.mesh_objs:
            raise RuntimeError("No mesh objects found to render.")

        self.tasks = build_render_queue(self.config)
        if not self.tasks:
            raise RuntimeError("No render passes enabled.")

        scene = self.scene

        # 1. Snapshot scene settings (store names, not raw RNA pointers, to avoid ReferenceError)
        saved_cam_name = ""
        rig_coll = bpy.data.collections.get(STUDIO_COLLECTION_NAME)
        if scene.camera is not None:
            if rig_coll and scene.camera.name in rig_coll.objects:
                saved_cam_name = str(rig_coll.get("btsr_prev_camera", ""))
            else:
                saved_cam_name = scene.camera.name

        self._saved_scene = {
            "engine": scene.render.engine,
            "res_x": scene.render.resolution_x,
            "res_y": scene.render.resolution_y,
            "res_pct": scene.render.resolution_percentage,
            "filepath": scene.render.filepath,
            "file_format": scene.render.image_settings.file_format,
            "color_mode": scene.render.image_settings.color_mode,
            "film_transparent": scene.render.film_transparent,
            "view_transform": scene.view_settings.view_transform,
            "camera_name": saved_cam_name,
            "world_name": scene.world.name if scene.world else "",
        }
        if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
            self._saved_scene["eevee_samples"] = scene.eevee.taa_render_samples
        if hasattr(scene, "cycles"):
            self._saved_scene["cycles_samples"] = scene.cycles.samples
            self._saved_scene["cycles_denoising"] = scene.cycles.use_denoising

        # 2. Snapshot & hide existing cameras/lights
        for obj in list(scene.objects):
            if obj.type in {"CAMERA", "LIGHT"}:
                self._saved_hide_render[obj.name] = obj.hide_render
                obj.hide_render = True

        # If rendering selected only, temporarily hide unselected meshes
        if self.config.use_selected_only:
            target_names = {o.name for o in self.mesh_objs}
            for obj in list(scene.objects):
                if obj.type == "MESH" and obj.name not in target_names:
                    self._saved_mesh_hide_render[obj.name] = obj.hide_render
                    obj.hide_render = True

        # 3. Backup original materials, per-face material_index, and object-linked slots
        self._original_mesh_mats.clear()
        self._original_poly_mat_indices.clear()
        self._original_obj_slots.clear()
        for obj in self.mesh_objs:
            mesh = obj.data
            if mesh.name not in self._original_mesh_mats:
                self._original_mesh_mats[mesh.name] = list(mesh.materials)
                poly_count = len(mesh.polygons)
                idx_buf = array("i", [0] * poly_count)
                if poly_count > 0:
                    mesh.polygons.foreach_get("material_index", idx_buf)
                self._original_poly_mat_indices[mesh.name] = idx_buf
            self._original_obj_slots[obj.name] = [(slot.link, slot.material) for slot in obj.material_slots]

        # 4. Compute bounds & create temporary studio world + rig
        _, _, self._center, self._radius = compute_bounds(self.mesh_objs)
        setup_render_engine(
            scene,
            self.config.res_x,
            self.config.res_y,
            engine_mode=self.config.engine_mode,
            samples=self.config.samples,
        )

        self._studio_world = bpy.data.worlds.new(STUDIO_WORLD_NAME)
        scene.world = self._studio_world

        self._cam_obj, _, self._distance, _ = create_studio_rig(
            scene, self._center, self._radius, camera_margin=self.config.camera_margin
        )
        self._active_mode = ""
        self._started = True

    def _clear_wireframe_modifiers(self) -> None:
        for obj, mod_name in self._added_mods:
            if obj and obj.name in bpy.data.objects and mod_name in obj.modifiers:
                obj.modifiers.remove(obj.modifiers[mod_name])
        self._added_mods.clear()

    def _restore_original_materials(self) -> None:
        restored_meshes: set[str] = set()
        for obj in self.mesh_objs:
            if not obj or obj.name not in bpy.data.objects:
                continue
            mesh = obj.data
            if mesh.name not in restored_meshes and mesh.name in self._original_mesh_mats:
                mesh.materials.clear()
                for mat in self._original_mesh_mats[mesh.name]:
                    mesh.materials.append(mat)
                saved_indices = self._original_poly_mat_indices.get(mesh.name)
                if saved_indices is not None and len(saved_indices) == len(mesh.polygons) and len(saved_indices) > 0:
                    mesh.polygons.foreach_set("material_index", saved_indices)
                mesh.update()
                restored_meshes.add(mesh.name)

            saved_slots = self._original_obj_slots.get(obj.name)
            if saved_slots:
                for slot, (link_type, mat) in zip(obj.material_slots, saved_slots):
                    slot.link = link_type
                    if link_type == "OBJECT":
                        slot.material = mat

    def _prepare_mode(self, kind: str) -> None:
        if self._active_mode == kind:
            return

        scene = self.scene
        assert self._studio_world is not None

        # Leaving wireframe -> remove temporary modifiers
        if self._active_mode == "wireframe":
            self._clear_wireframe_modifiers()

        # Leaving wireframe or uv_checker -> restore original materials if entering a textured pass
        if self._active_mode in {"wireframe", "uv_checker"} and kind in {"search_main", "beauty", "turntable"}:
            self._restore_original_materials()

        if kind == "search_main":
            search_size = (
                max(1200, min(self.config.res_x, self.config.res_y))
                if self.config.res_x >= 1200
                else min(self.config.res_x, self.config.res_y)
            )
            scene.render.resolution_x = search_size
            scene.render.resolution_y = search_size
            scene.view_settings.view_transform = "Standard"
            set_world_color(
                self._studio_world,
                (247 / 255.0, 247 / 255.0, 247 / 255.0),
                strength=1.0,
                ambient_strength=0.25,
            )
        else:
            scene.render.resolution_x = self.config.res_x
            scene.render.resolution_y = self.config.res_y
            scene.view_settings.view_transform = self._saved_scene["view_transform"]
            set_world_color(self._studio_world, (0.14, 0.16, 0.20), strength=0.65)

        if kind == "wireframe":
            if self._clay_mat is None or self._wire_mat is None:
                self._clay_mat, self._wire_mat = build_clay_and_wire_materials()
            wire_thickness = max(self._radius * 0.0025, 0.001)
            for obj in self.mesh_objs:
                obj.data.materials.clear()
                obj.data.materials.append(self._clay_mat)
                obj.data.materials.append(self._wire_mat)
                mod = obj.modifiers.new(name="BTSR_Wireframe_Preview", type="WIREFRAME")
                mod.thickness = wire_thickness
                mod.use_replace = False
                mod.material_offset = 1
                self._added_mods.append((obj, mod.name))

        elif kind == "uv_checker":
            if self._uv_mat is None:
                self._uv_mat, self._uv_img = build_uv_checker_material()
            for obj in self.mesh_objs:
                obj.data.materials.clear()
                obj.data.materials.append(self._uv_mat)

        self._active_mode = kind

    def execute_task(self, index: int) -> tuple[str, bool]:
        """Render a single task. Returns (filepath, was_cancelled)."""
        task = self.tasks[index]
        self._prepare_mode(task.kind)

        assert self._cam_obj is not None
        place_camera(
            self._cam_obj,
            self._center,
            self._distance * task.distance_mult,
            azimuth_deg=task.azimuth_deg,
            elev_deg=task.elev_deg,
        )

        task.filepath.parent.mkdir(parents=True, exist_ok=True)
        self.scene.render.filepath = str(task.filepath)
        res = bpy.ops.render.render(write_still=True)

        out_path = str(task.filepath)
        cancelled = ("FINISHED" not in res)
        if not cancelled:
            self.rendered_files.append(out_path)
        return out_path, cancelled

    def cleanup(self) -> None:
        if not self._started:
            return

        scene = self.scene
        try:
            self._clear_wireframe_modifiers()
            self._restore_original_materials()
            remove_studio_rig(scene)

            # Restore world & remove temporary studio world
            world_name = self._saved_scene.get("world_name", "")
            scene.world = bpy.data.worlds.get(world_name) if world_name else None
            if self._studio_world and self._studio_world.name in bpy.data.worlds:
                bpy.data.worlds.remove(self._studio_world)

            # Remove temporary materials and UV grid image
            for mat in (self._clay_mat, self._wire_mat, self._uv_mat):
                if mat and mat.name in bpy.data.materials:
                    bpy.data.materials.remove(mat)
            if self._uv_img and self._uv_img.name in bpy.data.images:
                bpy.data.images.remove(self._uv_img)

            # Restore hide_render flags
            for name, was_hidden in self._saved_hide_render.items():
                obj = bpy.data.objects.get(name)
                if obj:
                    obj.hide_render = was_hidden
            for name, was_hidden in self._saved_mesh_hide_render.items():
                obj = bpy.data.objects.get(name)
                if obj:
                    obj.hide_render = was_hidden

            # Restore scene render settings
            if self._saved_scene:
                cam_name = self._saved_scene.get("camera_name", "")
                restored_cam = bpy.data.objects.get(cam_name) if cam_name else None
                if restored_cam and restored_cam.type == "CAMERA":
                    scene.camera = restored_cam
                else:
                    scene.camera = next((o for o in scene.objects if o.type == "CAMERA"), None)
                scene.render.engine = self._saved_scene["engine"]
                scene.render.resolution_x = self._saved_scene["res_x"]
                scene.render.resolution_y = self._saved_scene["res_y"]
                scene.render.resolution_percentage = self._saved_scene["res_pct"]
                scene.render.filepath = self._saved_scene["filepath"]
                scene.render.image_settings.file_format = self._saved_scene["file_format"]
                scene.render.image_settings.color_mode = self._saved_scene["color_mode"]
                scene.render.film_transparent = self._saved_scene["film_transparent"]
                scene.view_settings.view_transform = self._saved_scene["view_transform"]
                if "eevee_samples" in self._saved_scene and hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
                    scene.eevee.taa_render_samples = self._saved_scene["eevee_samples"]
                if "cycles_samples" in self._saved_scene and hasattr(scene, "cycles"):
                    scene.cycles.samples = self._saved_scene["cycles_samples"]
                    scene.cycles.use_denoising = self._saved_scene["cycles_denoising"]
        finally:
            self._started = False
