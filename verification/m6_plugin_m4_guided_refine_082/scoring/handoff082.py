"""Reproject actual native M4 picks and compare them to independently observed M6 points."""
import numpy as np

from nomination082 import ScreenMesh


REPROJECTION_TOLERANCE_MM = .008
M4_PINNED_SOURCE = "2f20a3f9f5f440cc6e784ed28c64700015b3c397b58a1000e214538d9c6ff1c6"


def pixel_xy(raw):
    if not isinstance(raw,dict) or not all(type(raw.get(k)) is int for k in ("row","column","width","height")):
        return None
    return [raw["column"]+.5,raw["row"]+.5]


def _screen(nomination,camera):
    w,h = camera["size_px"]
    projection = np.asarray(camera["projection_matrix"],dtype=float)
    view = np.asarray(camera["view_matrix"],dtype=float)
    if (camera.get("projection") != "orthographic" or w != h or not np.isfinite(view).all()
            or projection.shape != (4,4) or projection[0,0] <= 0
            or not np.allclose(projection[:2,:3], [[projection[0,0],0,0],[0,projection[0,0],0]],rtol=0,atol=1e-8)):
        return None
    known = nomination.current
    world = np.linalg.inv(view)
    world[:3,3] -= world[:3,:2] @ (projection[:2,3]/projection[0,0])
    frame = {"full_resolution":[w,h],"crop":None,"world_camera":world.tolist(),
             "scale":2./projection[0,0]}
    return ScreenMesh(known.world,known.triangles,frame)


def checked_native_pick(value,nomination):
    hit = value.get("hit") or {}
    camera = value.get("camera")
    pixel = pixel_xy(value.get("pixel"))
    if not {"source_triangle_index","point_world_m"} <= hit.keys() or not camera or pixel is None:
        return {"eligible":False,"reason":"no_actual_camera_pixel_and_native_pick"}
    screen = _screen(nomination,camera)
    if screen is None:
        return {"eligible":False,"reason":"camera_not_supported_by_independent_projection","camera":camera}
    actual,reason = screen.front_face(np.asarray(pixel))
    binding = value.get("binding") or {}
    data = {"frame":value.get("frame"),"request_raster_pixel_center":pixel,"receipt_hit":hit,
            "document":binding.get("document_epoch"),"native_mesh_binding":binding,
            "region_ref":value.get("region_ref"),"eligible":False}
    if actual is None:
        return {**data,"reason":reason}
    face,bary,world = actual
    raw = np.asarray(hit["point_world_m"])
    native = nomination.material_point(face,bary)
    target = nomination.current.screen("front").camera.project(world).tolist()
    distance = float(np.linalg.norm(raw-world)*1000.)
    return {**data,**native,"difference_independent_to_claimed_mm":distance,"m6_original_front_projection":target,
            "original_front_image_ref":nomination.current.data["views"]["front"]["image_ref"],
            "eligible":face==hit["source_triangle_index"] and distance<=REPROJECTION_TOLERANCE_MM and
                binding.get("runtime_source_sha256")==M4_PINNED_SOURCE and hit.get("object_name")==nomination.current.data["object_name"] and
                value.get("read_only") is True and value.get("execution_authority") is False}


def _equal_token(a,b):
    return isinstance(a,dict) and isinstance(b,dict) and all(a.get(key) and a.get(key)==b.get(key) for key in
              ("image_ref","image_sha256","frame_identity"))


def _first_visible_after(entry,events):
    if entry["execution_id"] is None:
        return None
    direct = [item["at_ns"] for item in events["model_text"] if item["execution_id"]==entry["execution_id"]]
    images = [event["at_ns"] for event in events["model_images"] if any(
          receipt["execution_id"]==entry["execution_id"] for receipt in event.get("match",[]))]
    return {"any_evidence":min([*direct,*images],default=None),"native_text":min(direct,default=None),"image":min(images,default=None)}


def native_receipts(calls,events,nomination):
    boxes = []
    for call in calls:
        if not call["m4"]:
            continue
        value = call["body"]
        first = events["execution_starts"].get(call["execution_id"],{}).get("at_ns")
        model_receipt = _first_visible_after(call,events) if call["execution_id"] else {}
        proof = {"id":call["execution_id"],"ordinal":call["provider_ordinal"],"operation":call["operation"],
                 "response_status":call["status"],"error":call["is_error"],"first_app_ns":first,
                 "first_real_model_evidence_ns":model_receipt.get("any_evidence"),
                 "first_native_material_evidence_in_model_ns":model_receipt.get("native_text"),"actual_request":call["arguments"],
                 "wire_returned_ns":call["wire_returned_ns"],"images":call["images"]}
        if isinstance(value.get("hit"),dict):
            proof["pick"] = checked_native_pick(value,nomination)
        if isinstance(value.get("oblique_observation"),dict):
            observation = value["oblique_observation"]
            proof["oblique"] = {k:observation[k] for k in ("status","reason","prior_frame","new_frame","prior_pixel","correspondences",
                                  "image_kind") if k in observation}
            if isinstance(observation.get("prior_pick"),dict):
                proof["parent_pick_from_oblique"] = checked_native_pick(observation["prior_pick"],nomination)
        boxes.append(proof)
    return boxes


def links(picks,selected):
    """A same-point claim requires actual ordered consumption, both native surfaces, and physical agreement."""
    paths = []
    for candidate in picks:
        m4 = candidate.get("pick") or candidate.get("parent_pick_from_oblique") or {}
        born = candidate["first_native_material_evidence_in_model_ns"]
        if not m4.get("eligible") or born is None:
            continue
        for item in selected:
            m6,t = item.get("physical"),item.get("at_ns")
            if not m6 or t is None or t < born or "independent_world_mm" not in m6:
                continue
            if int(m4["native_triangle"])!=m6.get("native_triangle") or m4["ordered_vertices"]!=m6.get("ordered_vertices"):
                continue
            separation = float(np.linalg.norm(np.asarray(m4["independent_world_mm"])-m6["independent_world_mm"]))
            if separation>REPROJECTION_TOLERANCE_MM:
                continue
            corroboration = [entry for entry in picks if entry.get("oblique",{}).get("status")=="observed_same_surface"
                             and _equal_token(entry["oblique"].get("prior_frame"),m4.get("frame"))]
            child = [entry for oblique in corroboration for entry in picks if entry.get("pick",{}).get("eligible")
                     and _equal_token(entry["pick"].get("frame"),oblique["oblique"].get("new_frame"))
                     and entry["pick"].get("native_triangle")==m4["native_triangle"]
                     and np.linalg.norm(np.asarray(entry["pick"]["independent_world_mm"])-m4["independent_world_mm"]) <= REPROJECTION_TOLERANCE_MM]
            paths.append({"m4_execution":candidate["id"],"m6_execution":item.get("execution_id"),
                          "point_error_mm":separation,"face":m4["native_triangle"],"ordered_vertices":m4["ordered_vertices"],
                          "m4_evidence_in_model_before_m6_request":born<=t,"m6_request_at_ns":t,
                          "m4_evidence_model_at_ns":born,"matching_oblique_executions":[entry["id"] for entry in corroboration],
                          "actual_matching_child_repick_executions":[entry["id"] for entry in child]})
    return paths
