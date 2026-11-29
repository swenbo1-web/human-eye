"""Reuse 011 acquisition/witnesses and replace its local deformation only."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "m6_plugin_reference_contour_011"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(PREVIOUS))

from contour_blender import (FrontView, choose_primary, clock, image_alpha, real_visibility, source_arrays,
                             triangle_witnesses)
from contour_math import deviations, reference_rows, shoulder_rows, silhouette_box
from contour_optimized import native_rows_vectorized
from edge_geometry import solve


def analyze(reference, work, rows_method=native_rows_vectorized):
    timings = {}
    begin = clock()
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    view = FrontView(scene, depsgraph)
    mask = image_alpha(reference, view)
    rb = silhouette_box(mask)
    visible = [obj for obj in bpy.context.view_layer.objects if obj.type == "MESH"
               and obj.visible_get() and not obj.hide_render]
    if len(visible) > 256:
        raise ValueError("current_scene_object_envelope_exceeds_budget")
    obj, scores = choose_primary(view, visible, depsgraph, rb)
    metrics = {"view": view.describe(), "selection_box_iou": scores, "reference_bbox": rb.tolist(),
               "scene_objects": len(scene.objects), "visible_meshes_boxed": len(visible),
               "scene_bbox_corners": 8 * len(visible), "expanded_objects": 0,
               "expanded_vertices": 0, "expanded_triangles": 0, "scene_rays": 0,
               "capture_mode": "current_Blend_evaluated_geometry", "full_scene_renders": 0}
    timings["reference_decode_and_census_ns"] = clock() - begin
    if obj is None:
        return {"status": "unknown", "reason": "primary_reference_subject_ambiguous",
                "metrics": metrics, "timings_ns": timings}, None
    opened = clock()
    source, world, faces, polygons, matrix, digest = source_arrays(obj, depsgraph)
    timings["source_expansion_ns"] = clock() - opened
    metrics.update(expanded_objects=1, expanded_vertices=len(world), expanded_triangles=len(faces))
    opened = clock()
    pixels = view.project(world)
    if not np.isfinite(pixels).all() or pixels[:, 2].min() * view.units_x < view.camera.data.clip_start:
        raise ValueError("current_mesh_crosses_camera_near_plane")
    current = rows_method(pixels, faces, view.height)
    reference_edges = reference_rows(mask)
    ranked, _ = deviations(reference_edges, current, rb)
    timings["project_and_compare_ns"] = clock() - opened
    result = {"status": "unknown", "reason": None, "metrics": metrics, "timings_ns": timings,
              "reference_alpha_sha256": sha256(mask.tobytes()).hexdigest(), "top_candidates": ranked,
              "mesh": obj.name, "source_uid": str(obj.session_uid), "source_sha256": digest}
    opened = clock()
    a, b = shoulder_rows(rb)
    canvas_rows = np.rint(np.linspace(a, b - 1, 24)).astype(int)
    region = ranked[0] if ranked else None
    if region:
        inside = np.rint(np.linspace(region["begin"], region["end"] - 1, 16)).astype(int)
    all_hits = {}
    for edge, side in enumerate(("image_left", "image_right")):
        indexes = np.unique(np.r_[canvas_rows, inside] if region and edge == region["edge"] else canvas_rows)
        hits, calls = real_visibility(scene, depsgraph, obj, view, current, indexes, edge)
        live_rows = {hit[0] for hit in hits}
        metrics["scene_rays"] += calls
        all_hits[edge] = hits
        metrics[side] = {"requested": len(indexes), "subject_hits": len(hits),
                         "other_or_missing_rows": [int(row) for row in indexes if row not in live_rows]}
    timings["visibility_rays_ns"] = clock() - opened
    if any(metrics[side]["subject_hits"] < .80 * metrics[side]["requested"]
           for side in ("image_left", "image_right")):
        result["reason"] = "current_shoulder_outline_occluded_or_unbound"
        return result, None
    if region is None:
        result.update(status="no_change", reason="no_supported_local_shoulder_deviation")
        return result, None

    opened = clock()
    hits = [hit for hit in all_hits[region["edge"]] if region["begin"] <= hit[0] < region["end"]]
    witnesses = triangle_witnesses(view, hits, world, faces, polygons)
    if len(witnesses) < max(4, .75 * len(np.unique(inside))):
        result["reason"] = "deviation_lacks_enough_current_source_triangles"
        timings["source_witness_index_ns"] = clock() - opened
        return result, None
    timings["source_witness_index_ns"] = clock() - opened
    opened = clock()
    shift, edge_report = solve(pixels, faces, current, reference_edges, region,
                               .035 / (view.units_x * view.unit_scale), work)
    result["edge_evidence"] = edge_report
    if shift is None:
        result["reason"] = edge_report["reason"]
        timings["proposal_ns"] = clock() - opened
        return result, None
    ids = np.flatnonzero(np.abs(shift) > 1e-9)
    if not len(ids):
        result["reason"] = "no_nonzero_public_supported_solution"
        timings["proposal_ns"] = clock() - opened
        return result, None
    world_right = np.asarray(view.world.to_3x3(), dtype=np.float64)[:, 0]
    delta = (shift[ids, None] * view.units_x) * world_right[None, :]
    local_delta = delta @ np.linalg.inv(matrix[:3, :3]).T
    values = np.asarray(source[ids] + local_delta, dtype=np.float32)
    effective = np.any(values != source[ids], axis=1)
    ids, values = ids[effective], values[effective]
    if not len(ids):
        result["reason"] = "public_supported_solution_below_native_precision"
        timings["proposal_ns"] = clock() - opened
        return result, None
    # Reproject the exact binary32 coordinates that the native writer will save.
    predicted = pixels.copy()
    predicted_world = values.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]
    predicted[ids] = view.project(predicted_world)
    predicted_rows = rows_method(predicted, faces, view.height)
    side = region["edge"]
    signs = np.array([-1., 1.])
    difference = np.zeros_like(predicted_rows)
    finite = np.isfinite(predicted_rows) & np.isfinite(current)
    np.subtract(predicted_rows, current, out=difference, where=finite)
    a, b = region["begin"], region["end"]
    segment = np.isfinite(reference_edges[a:b, side]) & np.isfinite(predicted_rows[a:b, side])
    predicted_gap = signs[side] * (predicted_rows[a:b, side][segment] - reference_edges[a:b, side][segment])
    edge_report["predicted_native_excess_over_band_l1_px"] = float(np.maximum(predicted_gap - 1, 0).sum())
    edge_report["predicted_native_inward_gap_over_band_l1_px"] = float(np.maximum(-predicted_gap - 1, 0).sum())
    edge_report["max_opposite_projection_delta_px"] = float(np.abs(difference[:, 1 - side]).max())
    edge_report["max_prediction_row_shift_px"] = float(np.abs(predicted[ids, 1] - pixels[ids, 1]).max())
    timings["proposal_ns"] = clock() - opened
    metrics.update(witness_triangles=len({w["source_triangle"] for w in witnesses}), editable_vertices=len(ids))
    result.update(status="local_deviation", reason="confirmed_front_contour_with_source_points",
                  focus={"side": "image_left" if region["edge"] == 0 else "image_right",
                         "direction": "toward_image_right" if region["correction_sign"] > 0 else "toward_image_left",
                         "window": region["window"], "peak_px": region["peak_px"],
                         "witnesses": witnesses, "editable_vertex_count": len(ids),
                         "source_region_world_min": world[ids].min(axis=0).tolist(),
                         "source_region_world_max": world[ids].max(axis=0).tolist()})
    return result, {"mesh": obj.name, "source_uid": str(obj.session_uid), "source_sha256": digest,
                    "ids": ids.tolist(), "positions_local": values.tolist()}

