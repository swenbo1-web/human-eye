"""Resolve material matches from bound native sources and actual paired rays."""

from pathlib import Path
import json
from time import perf_counter_ns

import bpy
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_guided_reference_native as guided
from . import local_refine_native as native
from .local_refine_guided_reference import checked_bytes
from .local_refine_material_correspondence import CONTINUITY, MATCH_EPSILON_MM, MaterialIndex


INDEX_CACHE = "_human_eye_material_continuity"
ARCHIVE_CACHE = "_human_eye_material_archive"


def authorized(config, sources):
    authority = config.get("same_side_history")
    if not authority or authority.get("material_continuity") != CONTINUITY:
        return False
    current, old = sources["current"], sources["historical"]
    if (authority["historical_blend_sha256"] != old["source"]["sha256"] or
            current["object_name"] != old["object_name"] or current["frame"] != old["frame"] or
            current["units_m"] != old["units_m"] or not current["skin_material_slots"] or
            not old["skin_material_slots"]):
        return False
    axes = [np.asarray(source["views"]["front"]["world_camera"])[:3,:3] for source in (current,old)]
    return np.allclose(*axes, atol=1e-5, rtol=0)


def history(spec, source):
    cache = bpy.app.driver_namespace
    key = (spec["session_id"], source["source"]["sha256"], source["native"]["sha256"])
    native.require(native.file_hash(Path(source["source"]["path"])) == key[1],
                   "guided_reference_historical_blend_changed")
    pinned = checked_bytes(source["native"], 32*1024**2)
    existing = cache.get(ARCHIVE_CACHE)
    if existing is not None and existing[0] == key:
        return existing[1]
    loaded = guided._history(source, pinned=pinned)
    native.guard_deadline(spec)
    cache[ARCHIVE_CACHE] = key, loaded
    return loaded


def match_index(spec, sources, mesh, materials, archive):
    started = perf_counter_ns()
    key = (spec["session_id"], sources["current"]["source"]["sha256"], mesh.geometry(),
           sources["historical"]["source"]["sha256"], sources["historical"]["native"]["sha256"],
           native.fingerprint(materials.tolist()))
    cache = bpy.app.driver_namespace
    entry = cache.get(INDEX_CACHE)
    reused = entry is not None and entry[0] == key
    if reused:
        index = entry[1]
    else:
        index = MaterialIndex(mesh.world, mesh.faces, materials, archive[2], archive[1], archive[4],
                              sources["current"]["units_m"]*1000., lambda: native.guard_deadline(spec))
        cache[INDEX_CACHE] = key, index
    return index, {**index.cost, "index_reused": reused, "index_access_wall_ns": perf_counter_ns()-started}


def _evidence(sources, source, role, pixel, hit):
    view = sources[source]["views"][role]
    return {**guided._witness(source, view["image_ref"], list(pixel), hit, None),
            "pose_frame": sources[source]["frame"], "source_sha256": sources[source]["source"]["sha256"],
            "view_role": role, "units_m": sources[source]["units_m"]}


def resolve(spec, index, sources, alias, role, pixel, hit, read, outward):
    mate_alias = "historical" if alias == "current" else "current"
    known = _evidence(sources, alias, role, pixel, hit)
    unknown = {"status": "unknown", alias: known}
    started = perf_counter_ns()
    if alias == "current":
        patch = index.patch(hit[0])
        if patch is None:
            return {**unknown, "reason": "material_face_boundary_not_retained_or_ambiguous"}
        expected = np.asarray(hit[2]) @ patch[0]
        expected_faces = patch[1]
    else:
        registered = index.old_to_current(hit[0], hit[3], lambda: native.guard_deadline(spec))
        if registered is None:
            return {**unknown, "reason": "historical_material_parent_unverified"}
        face, expected = registered
        expected_faces = frozenset((face,))
    camera = coarse.Camera(sources[mate_alias]["views"][role])
    mate_pixel = camera.pixels(expected).tolist()
    paired, reason = read(mate_alias, role, mate_pixel)
    if paired is None:
        return {**unknown, "reason": "mate_"+reason}
    error = float(np.linalg.norm(paired[3]-expected)*index.factor)
    if paired[0] not in expected_faces or paired[4] != hit[4] or error > MATCH_EPSILON_MM:
        return {**unknown, "reason": "mate_first_layer_is_not_the_proven_material_point",
                "native_endpoint_error_mm": error}
    endpoint = _evidence(sources, mate_alias, role, mate_pixel, paired)
    current, old = (hit, paired) if alias == "current" else (paired, hit)
    delta = (current[3]-old[3])*index.factor
    signed = float(delta @ outward)
    native.guard_deadline(spec)
    return {"status": "matched", alias: known, mate_alias: endpoint, "native_endpoint_error_mm": error,
            "signed_outward_mm": signed, "tangential_mm": float(np.linalg.norm(delta-signed*outward)),
            "distance_mm": float(np.linalg.norm(delta)), "current_minus_historical_world_mm": delta.tolist(),
            "material_parent_native_triangles": len(expected_faces) if alias == "current"
                else len(index.patch(paired[0])[1]),
            "paired_visibility": "two_registered_first_layers_each", "wall_ns": perf_counter_ns()-started}


def trial_support(spec, config, obj, live, old_reference, region, front, angle, factor):
    """Give the existing solver only vertices visible on proven donor faces."""
    cfg = spec["guided_reference"]
    sources = json.loads(checked_bytes(cfg["manifest"],128*1024))["cases"][cfg["case"]]["sources"]
    native.require(authorized(config,sources), "same_side_material_continuity_not_registered")
    source = sources["historical"]
    archive = history(spec,source)
    raw = old_reference["points_mm"]
    native.require(np.array_equal(old_reference["triangles"],archive[1]) and raw.shape == archive[2].shape
                   and np.allclose(raw,archive[2]*factor,rtol=0,atol=1e-7),
                   "same_side_solver_historical_native_source_mismatch")
    graph = bpy.context.evaluated_depsgraph_get()
    slots = native.coordinates(obj.evaluated_get(graph).data.polygons,"material_index",1,np.int32)
    index, cost = match_index(spec,sources,live,slots[live.polygons],archive)
    points = live.world*factor
    known = index.corners >= 0
    points[known] = archive[2][index.corners[known]]*factor
    visible = np.zeros(len(points), dtype=bool)
    eps = MATCH_EPSILON_MM/factor
    checked = 0
    for row in np.flatnonzero(region[live.faces].any(axis=1)):
        native.guard_deadline(spec)
        patch = index.patch(int(row))
        if patch is None:
            continue
        corners = live.faces[row]
        centroid = patch[0].mean(axis=0)
        for i in np.flatnonzero(region[corners] & ~visible[corners]):
            point = .985*patch[0][i]+.015*centroid
            observed, _ = guided._historic(archive,source["skin_material_slots"],front,angle,front.pixels(point),eps)
            checked += 1
            if (observed is not None and observed[0] in patch[1] and observed[4]==slots[live.polygons[row]]
                    and np.linalg.norm(observed[3]-point) <= eps):
                visible[corners[i]] = True
    return points, visible, {**cost,"actual_archived_vertex_visibility_checks":checked}
