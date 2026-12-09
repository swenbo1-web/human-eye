"""Link complete texel footprints to the current material and two real photos."""

from collections import Counter

import bpy
import numpy as np

from . import local_refine_appearance_surface as source
from . import local_refine_colour_footprint as footprint
from . import local_refine_native as native


def select(spec, scene, obj, current, cameras, main, low, high, before, reference):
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

    def guard():
        native.guard_deadline(spec)

    scan = footprint.selection(current, changed, using, config["writable_polygons"], cameras, main, low, high, guard)
    if not scan["complete"]:
        return selected, [], {**info, "coverage_complete": False, "reason": scan["reason"],
                              "unknown_texels": int(changed.sum())}
    pieces = scan["qualified"]
    info.update(associated_texels=scan["associated"], unassigned_texels=scan["unassigned"],
                considered_material_faces=scan["using_faces"], photo_border_guard_px=scan["photo_border_guard_px"],
                uv_guard_normalized=scan["uv_guard_normalized"],
                candidate_cell_face_tests=scan["candidate_cell_face_tests"])
    rejected, visible = dict(scan["rejected"]), {}
    if pieces:
        tolerance = native.POSITION_TOLERANCE_M / config["units_m"]
        subject = ("object", obj.name_full)
        visibility = native.capture_contact()
        data = visibility.get("meshes", {}).get(subject)
        source.require(data is not None and np.array_equal(data["triangles"], current["faces"])
                       and np.array_equal(data["loops"], current["loops"]), "texture_footprint_native_mapping_changed")
        visible = footprint.check_visibility(visibility, subject, pieces, cameras, tolerance, guard)
        if not visible["complete"]:
            return selected, [], {**info, "coverage_complete": False, "reason": visible["reason"],
                                  "unknown_texels": len(pieces)}
        rejected.update(visible["rejected"])
        graph = bpy.context.evaluated_depsgraph_get()
        for y, x in sorted(visible["clear"]):
            for piece in pieces[y, x]:
                if (failure := _point_receipt(scene, graph, obj, current, cameras, piece, x, y,
                                             width, height, tolerance, slot, guard)) is not None:
                    rejected[y, x] = failure
                    break
            else:
                selected[y, x] = True
    accepted = []
    faces = set()
    for y, x in sorted(pieces):
        if selected[y, x]:
            used = sorted({int(piece["face"]) for piece in pieces[y, x]})
            faces.update(used)
            accepted.append({"texel_top_left": [x, height - 1 - y], "native_faces": used})
    counts = Counter(row["reason"] for row in rejected.values())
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
    for view, cam in cameras.items():
        guard()
        hit = source.at_pixel(scene, graph, cam, piece["pixels"][view], obj, current, slot)
        same = (hit["status"] == "registered_skin" and hit["source_polygon"] == piece["face"]
                and np.linalg.norm(np.asarray(hit["position_world"]) - piece["ray_world"]) <= tolerance
                and np.floor(np.asarray(hit["uv"]) * (width, height)).tolist() == [x, y])
        if not same:
            return {"reason": "first_layer_texel_reidentification_unverified", "view": view,
                    "face": int(piece["face"]), "ray_status": hit["status"]}
    return None
