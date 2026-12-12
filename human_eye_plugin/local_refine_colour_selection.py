"""Link complete texel footprints to the current material and two real photos."""

from collections import Counter
from hashlib import sha256
import json
from time import perf_counter_ns

import bpy
import numpy as np

from . import local_refine_appearance_surface as source
from . import local_refine_colour_footprint as footprint
from . import local_refine_colour_render as render
from . import local_refine_native as native
from . import local_refine_visual as visual


def verify_render_membership(scene, captured):
    layer = bpy.context.view_layer
    source.require(len(scene.view_layers) == 1 and bpy.context.scene == scene,
                   "photo_render_view_layer_unverified")
    stack = [(layer.layer_collection, False)]
    rendered = set()
    while stack:
        node, masked = stack.pop()
        if node.exclude or node.collection.hide_render:
            continue
        masked = masked or node.holdout or node.indirect_only
        for obj in node.collection.objects:
            if obj.hide_render:
                continue
            source.require(obj.instance_type == "NONE", "photo_render_instances_unverified")
            if obj.type not in visual.NO_GEOMETRY:
                source.require(not masked, "photo_render_collection_visibility_unverified")
                rendered.add(obj)
        stack.extend((child, masked) for child in node.children)
    for obj in rendered:
        source.require(obj.type == "MESH" and obj.visible_get(view_layer=layer)
                       and ("object", obj.name_full) in captured["meshes"]
                       and not obj.is_holdout and not obj.is_shadow_catcher,
                       "photo_render_geometry_missing_from_visibility_evidence")
        for slot in obj.material_slots:
            material = slot.material
            if material and material.use_nodes and material.node_tree:
                unsupported = any(node.type == "OUTPUT_MATERIAL" and node.is_active_output
                                  and node.inputs["Displacement"].is_linked for node in material.node_tree.nodes)
                source.require(not unsupported, "photo_render_displacement_unsupported")


def select(spec, scene, obj, current, cameras, main, low, high, before, reference, *, supports=None):
    begin = perf_counter_ns()
    changed = np.any(before != reference, axis=2)
    selected = np.zeros(changed.shape, dtype=bool)
    height, width = changed.shape
    config = spec["skin_appearance"]
    info = {"atlas_differing_texels": int(changed.sum()), "associated_texels": 0, "proposed_texels": 0,
            "unchanged_atlas_difference_texels": int(changed.sum()), "unknown_texels": 0}
    if not changed.any():
        return selected, [], {**info, "coverage_complete": True, "reasons": {}}
    slot = config["material_slot"]
    using = np.flatnonzero(current["materials"] == slot)
    scan_ns = perf_counter_ns() - begin

    def guard():
        native.guard_deadline(spec)

    scan = footprint.selection(current, changed, using, config["writable_polygons"], cameras, main, low, high, guard,
                               photo_guard=render.photo_guard(scene))
    if not scan["complete"]:
        return selected, [], {**info, "coverage_complete": False, "reason": scan["reason"],
                              "unknown_texels": int(changed.sum())}
    pieces = scan["qualified"]
    if "dense_scan" in scan:
        info["dense_scan"] = dict(scan["dense_scan"], atlas_and_users_ns=scan_ns)
    info.update(associated_texels=scan["associated"], unassigned_texels=scan["unassigned"],
                considered_material_faces=scan["using_faces"], photo_border_guard_px=scan["photo_border_guard_px"],
                uv_guard_normalized=scan["uv_guard_normalized"],
                candidate_cell_face_tests=scan["candidate_cell_face_tests"])
    linear = current["texel_interpolation"] == "Linear"
    if linear:
        pairs = scan["owner_rows"]
        checks = {"filter": "Linear", "half_width_texels": 1, "owners": sum(map(len, pairs.values())),
                  "native_faces": len({f for faces in pairs.values() for f in faces}),
                  "ray_hits": 0, "example": None}
        digest = sha256()
        info["linear_sampling"] = checks
    rejected, visible = dict(scan["rejected"]), {}
    clip_start = perf_counter_ns()
    if pieces:
        tolerance = native.POSITION_TOLERANCE_M / config["units_m"]
        clips = render.cameras(scene, {view: photo["camera"] for view, photo in config["photos"].items()})
        for key, fragments in list(pieces.items()):
            for view, cam in cameras.items():
                depths = np.concatenate([(cam.position - np.asarray(part["world_exact"], dtype=np.float64)) @ cam.back
                                         for part in fragments])
                lens = clips[view].data
                if not np.all((depths > lens.clip_start + tolerance) & (depths < lens.clip_end - tolerance)):
                    rejected[key] = {"reason": "footprint_outside_native_camera_clip", "view": view}
                    del pieces[key]
                    break
    if pieces:
        subject = ("object", obj.name_full)
        visibility = native.capture_contact()
        verify_render_membership(scene, visibility)
        data = visibility.get("meshes", {}).get(subject)
        source.require(data is not None and np.array_equal(data["triangles"], current["faces"])
                       and np.array_equal(data["loops"], current["loops"]), "texture_footprint_native_mapping_changed")
        visible = footprint.check_visibility(visibility, subject, pieces, cameras, tolerance, guard)
        if not visible["complete"]:
            return selected, [], {**info, "coverage_complete": False, "reason": visible["reason"],
                                  "unknown_texels": len(pieces)}
        rejected.update(visible["rejected"])
        graph = bpy.context.evaluated_depsgraph_get()
        ray_start = perf_counter_ns()
        for y, x in sorted(visible["clear"]):
            for piece in pieces[y, x]:
                if (failure := _point_receipt(scene, graph, obj, current, cameras, piece, x, y,
                                             width, height, tolerance, slot, guard)) is not None:
                    rejected[y, x] = failure
                    break
                if linear:
                    witness = {"texel_top_left": [x, height-1-y], "face": piece["face"],
                               "rays": piece["tap_rays"]}
                    digest.update(json.dumps(witness, sort_keys=True, allow_nan=False).encode())
                    checks["ray_hits"] += len(piece["tap_rays"])
                    if checks["example"] is None:
                        checks["example"] = witness
            else:
                selected[y, x] = True
        if "dense_scan" in info:
            info["dense_scan"].update(native_visibility_ns=ray_start - clip_start,
                                      address_check_ns=perf_counter_ns() - ray_start)
    accepted = []
    faces = set()
    if supports is not None:
        projections = {name: footprint._Camera(cam) for name, cam in cameras.items()}
    for y, x in sorted(pieces):
        if selected[y, x]:
            used = sorted({int(piece["face"]) for piece in pieces[y, x]})
            faces.update(used)
            accepted.append({"texel_top_left": [x, height - 1 - y], "native_faces": used})
            if supports is not None:
                guard()
                # Enclose every use, including the expanded Linear support.
                # A disjoint box cannot rule out indirect illumination.
                bounds = supports[x, height - 1 - y] = {}
                for view, camera in projections.items():
                    xy = [camera.pixels(p) for part in pieces[y, x] for p in part["world_exact"]]
                    bounds[view] = tuple((min(axis), max(axis)) for axis in zip(*xy, strict=True))
    counts = Counter(row["reason"] for row in rejected.values())
    if linear:
        checks["paired_rays_sha256"] = digest.hexdigest()
    unresolved = {key for key, row in rejected.items() if any(
        fragment in row["reason"] for fragment in ("ambig", "unverified", "visibility", "first_layer", "occlud"))}
    extra = [{"texel_top_left": [x, height - 1 - y], **value} for (y, x), value in sorted(rejected.items())
             if (y, x) in scan["associated_keys"] or len(rejected) <= 256]
    return selected, sorted(faces), {**info, "coverage_complete": True, "proposed_texels": len(accepted),
                                      "unchanged_atlas_difference_texels": int(changed.sum()) - len(accepted),
                                      "unknown_texels": len(unresolved), "reasons": dict(counts),
                                      "visible_whole_footprints": visible.get("views", {}),
                                      "proposed": accepted, "retained": extra}


def _point_receipt(scene, graph, obj, current, cameras, piece, x, y, width, height, tolerance, slot, guard):
    linear = current["texel_interpolation"] == "Linear"
    if linear:
        piece["tap_rays"] = {}
        intended = np.asarray(piece["ray_barycentric"], dtype=float) @ current["uv"][current["loops"][piece["face"]]]
    for view, cam in cameras.items():
        guard()
        hit = source.at_pixel(scene, graph, cam, piece["pixels"][view], obj, current, slot)
        same = (hit["status"] == "registered_skin" and hit["source_polygon"] == piece["face"]
                and np.linalg.norm(np.asarray(hit["position_world"]) - piece["ray_world"]) <= tolerance)
        if same and linear:
            taps = footprint.linear_taps(hit["uv"], width, height)
            drift = float(np.max(np.abs(intended - hit["uv"])))
            same = (y, x) in taps and drift <= float(footprint._UV_GUARD)
            piece["tap_rays"][view] = {"barycentric": hit["barycentric"], "uv": hit["uv"],
                                       "uv_error": drift, "weight": taps.get((y, x), 0.)}
        elif same:
            same = np.floor(np.asarray(hit["uv"]) * (width, height)).tolist() == [x, y]
        if not same:
            issue = {"reason": "first_layer_texel_reidentification_unverified", "view": view,
                     "face": int(piece["face"]), "ray_status": hit["status"]}
            if linear and view in piece["tap_rays"]:
                issue["actual"] = piece["tap_rays"][view]
            elif not linear and max(width, height) > 2048 and hit["status"] == "registered_skin":
                u, v = np.floor(np.asarray(hit["uv"]) * (width, height)).astype(int)
                issue.update(hit_face=int(hit["source_polygon"]), hit_texel_top_left=[int(u), height - 1 - int(v)])
            return issue
    return None
