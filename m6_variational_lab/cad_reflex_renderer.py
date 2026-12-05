"""CAD-Grade Optical-Geometric Decoupled Quad-Reflex Renderer for Blender 5.2+.

Renders four decoupled diagnostic panels from any registered camera pose in one pass:
  - Panel A (top-left):     Native material & lighting
  - Panel B (top-right):    Neutral Clay MatCap (albedo/texture-free)
  - Panel C (bottom-left):  CAD Zebra / Isophote reflection stripes
  - Panel D (bottom-right): Vertex normal-divergence & curvature anomaly heatmap
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np


def _ensure_bpy():
    import bpy  # type: ignore
    from mathutils import Matrix  # type: ignore

    return bpy, Matrix


def _render_to_rgba(bpy, scene, width: int, height: int, tmp_png: Path) -> np.ndarray:
    """Render current scene to an RGBA float32 array in [0, 1] using Blender."""
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(tmp_png)
    bpy.ops.render.render(write_still=True)

    img = bpy.data.images.load(str(tmp_png), check_existing=False)
    try:
        arr = np.asarray(img.pixels[:], dtype=np.float32).reshape((height, width, 4))
        # Blender image pixels are bottom-to-top; flip vertically for top-down RGB
        return np.flipud(arr).copy()
    finally:
        bpy.data.images.remove(img)


def save_rgba_png(rgba: np.ndarray, out_path: Path) -> None:
    """Save top-down (H, W, 4) float32/uint8 RGBA array via Blender bpy.data.images."""
    bpy, _ = _ensure_bpy()
    arr = rgba.astype(np.float32)
    if arr.max() > 1.01:
        arr = arr / 255.0
    arr = np.clip(arr, 0.0, 1.0)
    h, w, c = arr.shape
    if c == 3:
        alpha = np.ones((h, w, 1), dtype=np.float32)
        arr = np.concatenate([arr, alpha], axis=2)
    flipped = np.flipud(arr).ravel()
    img = bpy.data.images.new("_tmp_save", width=w, height=h, alpha=True)
    try:
        img.pixels.foreach_set(flipped)
        img.filepath_raw = str(out_path)
        img.file_format = "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)


def _select_render_engine(bpy, scene) -> str:
    available = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    for pref in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"):
        if pref in available:
            scene.render.engine = pref
            return pref
    scene.render.engine = available[0]
    return available[0]


def _setup_ortho_camera(bpy, Matrix, scene, world_camera: Sequence[Sequence[float]], ortho_scale: float):
    cam_data = bpy.data.cameras.new("_CAD_Reflex_Cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = float(ortho_scale)
    cam_data.clip_start = 0.001
    cam_data.clip_end = 100.0
    cam_obj = bpy.data.objects.new("_CAD_Reflex_CamObj", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.matrix_world = Matrix([list(r) for r in world_camera])
    scene.camera = cam_obj
    return cam_obj


def _build_clay_material(bpy):
    mat = bpy.data.materials.new("_CAD_Clay")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.58, 0.56, 0.54, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.45
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.35
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _build_zebra_material(bpy, cam_matrix_4x4: np.ndarray, stripe_freq: float = 22.0):
    """Build reflection-vector CAD Zebra stripe shader (albedo/light invariant)."""
    mat = bpy.data.materials.new("_CAD_Zebra")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.inputs["Strength"].default_value = 1.0

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    # Reflection direction R = 2*(I.N)*N - I
    dot_in = nt.nodes.new("ShaderNodeVectorMath")
    dot_in.operation = "DOT_PRODUCT"
    nt.links.new(geom.outputs["Incoming"], dot_in.inputs[0])
    nt.links.new(geom.outputs["Normal"], dot_in.inputs[1])

    scale2 = nt.nodes.new("ShaderNodeMath")
    scale2.operation = "MULTIPLY"
    scale2.inputs[1].default_value = 2.0
    nt.links.new(dot_in.outputs["Value"], scale2.inputs[0])

    n_scaled = nt.nodes.new("ShaderNodeVectorMath")
    n_scaled.operation = "SCALE"
    nt.links.new(geom.outputs["Normal"], n_scaled.inputs[0])
    nt.links.new(scale2.outputs["Value"], n_scaled.inputs["Scale"])

    refl = nt.nodes.new("ShaderNodeVectorMath")
    refl.operation = "SUBTRACT"
    nt.links.new(n_scaled.outputs["Vector"], refl.inputs[0])
    nt.links.new(geom.outputs["Incoming"], refl.inputs[1])

    # Project reflection vector onto diagonal camera axis (right + 0.7 * up)
    cam_right = cam_matrix_4x4[:3, 0]
    cam_up = cam_matrix_4x4[:3, 1]
    stripe_axis = cam_right + 0.7 * cam_up
    stripe_axis = stripe_axis / max(float(np.linalg.norm(stripe_axis)), 1e-12)

    axis_dot = nt.nodes.new("ShaderNodeVectorMath")
    axis_dot.operation = "DOT_PRODUCT"
    axis_dot.inputs[1].default_value = (float(stripe_axis[0]), float(stripe_axis[1]), float(stripe_axis[2]))
    nt.links.new(refl.outputs["Vector"], axis_dot.inputs[0])

    freq_mul = nt.nodes.new("ShaderNodeMath")
    freq_mul.operation = "MULTIPLY"
    freq_mul.inputs[1].default_value = float(stripe_freq * np.pi)
    nt.links.new(axis_dot.outputs["Value"], freq_mul.inputs[0])

    sine = nt.nodes.new("ShaderNodeMath")
    sine.operation = "SINE"
    nt.links.new(freq_mul.outputs["Value"], sine.inputs[0])

    # Smooth hard edge via map range / clamp for crisp yet anti-aliased CAD stripes
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "LINEAR"
    ramp.color_ramp.elements[0].position = 0.44
    ramp.color_ramp.elements[0].color = (0.04, 0.04, 0.05, 1.0)
    ramp.color_ramp.elements[1].position = 0.56
    ramp.color_ramp.elements[1].color = (0.96, 0.96, 0.98, 1.0)

    shift = nt.nodes.new("ShaderNodeMath")
    shift.operation = "MULTIPLY_ADD"
    shift.inputs[1].default_value = 0.5
    shift.inputs[2].default_value = 0.5
    nt.links.new(sine.outputs["Value"], shift.inputs[0])
    nt.links.new(shift.outputs["Value"], ramp.inputs["Fac"])

    nt.links.new(ramp.outputs["Color"], emis.inputs["Color"])
    nt.links.new(emis.outputs["Emission"], out.inputs["Surface"])
    return mat


def _build_heatmap_material(bpy, attr_name: str):
    mat = bpy.data.materials.new("_CAD_Heatmap")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emis = nt.nodes.new("ShaderNodeEmission")
    emis.inputs["Strength"].default_value = 1.0
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = attr_name
    nt.links.new(attr.outputs["Color"], emis.inputs["Color"])
    nt.links.new(emis.outputs["Emission"], out.inputs["Surface"])
    return mat


def _jet_rgb(vals: np.ndarray) -> np.ndarray:
    """Map scalar values in [0, 1] to clean perceptual heatmap RGBA."""
    v = np.clip(vals, 0.0, 1.0)
    r = np.clip(1.5 - np.abs(4.0 * v - 3.0), 0.0, 1.0)
    g = np.clip(1.5 - np.abs(4.0 * v - 2.0), 0.0, 1.0)
    b = np.clip(1.5 - np.abs(4.0 * v - 1.0), 0.0, 1.0)
    a = np.ones_like(v)
    return np.stack([r, g, b, a], axis=1).astype(np.float32)


def compute_mesh_diagnostic_scalars(obj) -> Dict[str, Any]:
    """Compute per-vertex normal divergence (deg) and discrete geometric curvature."""
    bpy, _ = _ensure_bpy()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    try:
        mesh.calc_loop_triangles()
        n_v = len(mesh.vertices)
        coords = np.empty(n_v * 3, dtype=np.float64)
        mesh.vertices.foreach_get("co", coords)
        coords = coords.reshape((n_v, 3))

        # Geometric face-weighted vertex normals
        n_tris = len(mesh.loop_triangles)
        tri_verts = np.empty(n_tris * 3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices", tri_verts)
        tri_verts = tri_verts.reshape((n_tris, 3))

        v0 = coords[tri_verts[:, 0]]
        v1 = coords[tri_verts[:, 1]]
        v2 = coords[tri_verts[:, 2]]
        fn = np.cross(v1 - v0, v2 - v0)
        geom_vn = np.zeros((n_v, 3), dtype=np.float64)
        np.add.at(geom_vn, tri_verts[:, 0], fn)
        np.add.at(geom_vn, tri_verts[:, 1], fn)
        np.add.at(geom_vn, tri_verts[:, 2], fn)
        gn_norm = np.linalg.norm(geom_vn, axis=1, keepdims=True)
        geom_vn = np.divide(geom_vn, np.maximum(gn_norm, 1e-15))

        # Evaluated loop corner normals averaged to vertices (captures custom split normals!)
        n_loops = len(mesh.loops)
        loop_v = np.empty(n_loops, dtype=np.int32)
        loop_n = np.empty(n_loops * 3, dtype=np.float32)
        mesh.loops.foreach_get("vertex_index", loop_v)
        mesh.loops.foreach_get("normal", loop_n)
        loop_n = loop_n.reshape((n_loops, 3)).astype(np.float64)

        shading_vn = np.zeros((n_v, 3), dtype=np.float64)
        np.add.at(shading_vn, loop_v, loop_n)
        sn_norm = np.linalg.norm(shading_vn, axis=1, keepdims=True)
        shading_vn = np.divide(shading_vn, np.maximum(sn_norm, 1e-15))

        dots = np.clip(np.einsum("ij,ij->i", geom_vn, shading_vn), -1.0, 1.0)
        normal_div_deg = np.degrees(np.arccos(dots))

        # Fast umbrella Laplacian norm for local geometric sharpness/dent proxy
        nbr_sum = np.zeros((n_v, 3), dtype=np.float64)
        nbr_cnt = np.zeros(n_v, dtype=np.float64)
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ia, ib = tri_verts[:, a], tri_verts[:, b]
            np.add.at(nbr_sum, ia, coords[ib])
            np.add.at(nbr_sum, ib, coords[ia])
            np.add.at(nbr_cnt, ia, 1.0)
            np.add.at(nbr_cnt, ib, 1.0)
        mean_pos = nbr_sum / np.maximum(nbr_cnt[:, None], 1.0)
        lap_vec = mean_pos - coords
        lap_norm = np.linalg.norm(lap_vec, axis=1)

        return {
            "normal_div_deg": normal_div_deg,
            "lap_norm": lap_norm,
            "n_vertices": n_v,
        }
    finally:
        eval_obj.to_mesh_clear()


def _ensure_clay_lights(bpy, scene, cam_matrix_4x4: np.ndarray):
    from mathutils import Vector  # type: ignore

    created = []
    cam_pos = cam_matrix_4x4[:3, 3]
    cam_right = cam_matrix_4x4[:3, 0]
    cam_up = cam_matrix_4x4[:3, 1]
    cam_fwd = -cam_matrix_4x4[:3, 2]
    target = cam_pos + cam_fwd * 0.25

    # Strong grazing key light from upper-right to maximize geometric relief
    for name, offset, energy in (
        ("_CAD_KeyLight", cam_right * 0.45 + cam_up * 0.35 - cam_fwd * 0.15, 2.2),
        ("_CAD_FillLight", -cam_right * 0.45 - cam_up * 0.15 - cam_fwd * 0.3, 0.7),
    ):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        lobj = bpy.data.objects.new(name, ldata)
        scene.collection.objects.link(lobj)
        pos = target + offset
        direction = target - pos
        lobj.location = (float(pos[0]), float(pos[1]), float(pos[2]))
        vec = Vector((float(direction[0]), float(direction[1]), float(direction[2])))
        lobj.rotation_euler = vec.to_track_quat("-Z", "Y").to_euler()
        created.append(lobj)
    return created


def render_quad_diagnostic(
    obj,
    world_camera: Sequence[Sequence[float]],
    ortho_scale: float,
    out_quad_png: Path,
    tmp_dir: Path,
    panel_size: int = 720,
    stripe_freq: float = 22.0,
    roi_box_full: Optional[Tuple[int, int, int, int]] = None,
    full_res: int = 1440,
) -> Dict[str, Any]:
    """Render 2x2 decoupled CAD quad diagnostic image and compute pixel statistics."""
    bpy, Matrix = _ensure_bpy()
    scene = bpy.context.scene
    _select_render_engine(bpy, scene)
    cam_np = np.asarray(world_camera, dtype=np.float64)

    orig_cam = scene.camera
    cam_obj = _setup_ortho_camera(bpy, Matrix, scene, world_camera, ortho_scale)

    # Save original material assignments
    mesh = obj.data
    orig_mats = list(mesh.materials)
    orig_poly_mats = [p.material_index for p in mesh.polygons]

    # Save light visibility
    orig_lights = [(o, o.hide_render) for o in scene.objects if o.type == "LIGHT"]

    panels: Dict[str, np.ndarray] = {}
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_png = tmp_dir / "_panel_tmp.png"
    created_mats = []

    try:
        # 1. Native Appearance
        if len(orig_lights) == 0:
            # Ensure scene has light if none exists
            fallback_lights = _ensure_clay_lights(bpy, scene, cam_np)
        else:
            fallback_lights = []
        panels["native"] = _render_to_rgba(bpy, scene, panel_size, panel_size, tmp_png)
        for lo in fallback_lights:
            bpy.data.objects.remove(lo, do_unlink=True)

        # Hide original lights for Clay; use controlled grazing rig
        for o, _ in orig_lights:
            o.hide_render = True
        clay_lights = _ensure_clay_lights(bpy, scene, cam_np)

        # 2. Neutral Clay
        clay_mat = _build_clay_material(bpy)
        created_mats.append(clay_mat)
        mesh.materials.clear()
        mesh.materials.append(clay_mat)
        for p in mesh.polygons:
            p.material_index = 0
        panels["clay"] = _render_to_rgba(bpy, scene, panel_size, panel_size, tmp_png)

        for lo in clay_lights:
            bpy.data.objects.remove(lo, do_unlink=True)

        # 3. CAD Zebra Stripes (Emission-based, light-independent)
        zebra_mat = _build_zebra_material(bpy, cam_np, stripe_freq=stripe_freq)
        created_mats.append(zebra_mat)
        mesh.materials.clear()
        mesh.materials.append(zebra_mat)
        panels["zebra"] = _render_to_rgba(bpy, scene, panel_size, panel_size, tmp_png)

        # 4. Normal Divergence + Curvature Heatmap
        diag = compute_mesh_diagnostic_scalars(obj)
        div_deg = diag["normal_div_deg"]
        lap_norm = diag["lap_norm"]
        # Normalize normal divergence (0..15 deg -> 0..1) and combine with normalized laplacian
        lap_scale = max(float(np.percentile(lap_norm, 95)), 1e-6)
        heat_val = np.maximum(np.clip(div_deg / 12.0, 0.0, 1.0), 0.7 * np.clip(lap_norm / lap_scale, 0.0, 1.0))
        rgba_attr = _jet_rgb(heat_val)

        attr_name = "_cad_diag_heat"
        if attr_name in mesh.color_attributes:
            mesh.color_attributes.remove(mesh.color_attributes[attr_name])
        ca = mesh.color_attributes.new(attr_name, "FLOAT_COLOR", "POINT")
        ca.data.foreach_set("color", rgba_attr.ravel())

        heat_mat = _build_heatmap_material(bpy, attr_name)
        created_mats.append(heat_mat)
        mesh.materials.clear()
        mesh.materials.append(heat_mat)
        panels["heatmap"] = _render_to_rgba(bpy, scene, panel_size, panel_size, tmp_png)

        # Assemble 2x2 Quad Image: [native | clay ; zebra | heatmap]
        top = np.concatenate([panels["native"], panels["clay"]], axis=1)
        bot = np.concatenate([panels["zebra"], panels["heatmap"]], axis=1)
        quad = np.concatenate([top, bot], axis=0)
        out_quad_png.parent.mkdir(parents=True, exist_ok=True)
        save_rgba_png(quad, out_quad_png)

        # Compute ROI signal std/contrast stats for quantitative comparison
        stats: Dict[str, Any] = {
            "normal_div_max_deg": float(div_deg.max()),
            "normal_div_p99_deg": float(np.percentile(div_deg, 99)),
            "normal_div_gt_3deg_vertices": int(np.count_nonzero(div_deg > 3.0)),
            "lap_norm_p99": float(np.percentile(lap_norm, 99)),
            "panel_arrays": {k: (panels[k][:, :, :3] * 255.0) for k in ("native", "clay", "zebra")},
        }
        if roi_box_full is not None:
            scale_factor = panel_size / float(full_res)
            x0, y0, x1, y1 = [int(round(v * scale_factor)) for v in roi_box_full]
            x0, x1 = max(0, x0), min(panel_size, x1)
            y0, y1 = max(0, y0), min(panel_size, y1)
            stats["roi_pixel_box_panel"] = [x0, y0, x1, y1]
        return stats
    finally:
        # Restore mesh materials, lights, and camera cleanly
        mesh.materials.clear()
        for m in orig_mats:
            mesh.materials.append(m)
        for p, mid in zip(mesh.polygons, orig_poly_mats):
            p.material_index = mid
        for m in created_mats:
            bpy.data.materials.remove(m, do_unlink=True)
        if "_cad_diag_heat" in mesh.color_attributes:
            mesh.color_attributes.remove(mesh.color_attributes["_cad_diag_heat"])
        for o, was_hidden in orig_lights:
            o.hide_render = was_hidden
        scene.camera = orig_cam
        bpy.data.objects.remove(cam_obj, do_unlink=True)
        if tmp_png.exists():
            tmp_png.unlink()


def compare_optical_amplification(
    before_panels: Dict[str, np.ndarray],
    after_panels: Dict[str, np.ndarray],
    roi_box_panel: Tuple[int, int, int, int],
) -> Dict[str, Any]:
    """Quantify pixel-space difference amplification across Native / Clay / Zebra."""
    x0, y0, x1, y1 = roi_box_panel
    metrics: Dict[str, Any] = {}
    for mode in ("native", "clay", "zebra"):
        a = before_panels[mode][y0:y1, x0:x1, :3]
        b = after_panels[mode][y0:y1, x0:x1, :3]
        diff = np.abs(b - a)
        max_per_px = np.max(diff, axis=2)
        metrics[mode] = {
            "max_diff_255": float(max_per_px.max()),
            "mean_diff_255": float(diff.mean()),
            "p95_diff_255": float(np.percentile(max_per_px, 95)),
            "pixels_ge_4_of_255": int(np.count_nonzero(max_per_px >= 4.0)),
            "pixels_ge_16_of_255": int(np.count_nonzero(max_per_px >= 16.0)),
        }
    native_mean = max(metrics["native"]["mean_diff_255"], 1e-6)
    metrics["clay_vs_native_mean_gain"] = metrics["clay"]["mean_diff_255"] / native_mean
    metrics["zebra_vs_native_mean_gain"] = metrics["zebra"]["mean_diff_255"] / native_mean
    return metrics
