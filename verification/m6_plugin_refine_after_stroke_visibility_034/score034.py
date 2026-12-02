"""Read-only scoring of the six ordinary 034 cells and fixed regression receipts."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np


RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034")
PRIOR33 = RAW.parent / "M6-PLUGIN-REFINE-POINT-VISIBILITY-033"
PRIOR32 = RAW.parent / "M6-PLUGIN-REFINE-CENTER-TRANSITION-032"
CASES = ("fixed_on_trial_ray", "open", "fixed_beyond_both_rays")
EXPECTED = {"face": (7310, 68), "richie": (19021, 3)}
REQUIRED = {"evaluated", "source", "key", "key_coordinates", "key_metadata", "shape_keys_relative",
            "active_key_index", "object_frame", "matrix", "source_matrix", "world", "triangles", "loops",
            "polygons", "source_triangles", "source_loops", "source_polygons", "foreground_world",
            "foreground_matrix", "foreground_loops", "foreground_name"}
MOVING_FIELDS = {"evaluated", "world", "key", "key_coordinates"}
REJECTED_NAMES = ("REJECTED_REVIEW", "REJECTED_VIEW", "REJECTED_COMMIT", "REJECTED_RESULT")


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    p = Path(path).resolve(strict=True)
    with p.open("rb") as f:
        sha = file_digest(f, "sha256").hexdigest()
    return {"path": str(p), "bytes": p.stat().st_size, "sha256": sha}


def checked(link):
    p = Path(link["path"])
    verify = pin(p)
    if any(verify[k] != link[k] for k in ("bytes", "sha256")):
        raise ValueError("Artifact changed: " + str(p))
    return p


def optional(leaf, name):
    p = leaf / (name + ".json")
    return read(p) if p.is_file() else None


def packet(path):
    with np.load(path, allow_pickle=False) as data:
        return dict(data)


def snapshot(leaf, tag):
    p = leaf / (tag + "_ARRAYS.npz")
    if not p.is_file():
        return None
    data = packet(p)
    missing = REQUIRED - data.keys()
    if missing:
        raise ValueError(f"Incomplete full native snapshot {p}: {sorted(missing)}")
    n = len(data["evaluated"])
    if (data["key_coordinates"].shape != (len(json.loads(data["key_metadata"].item())), n, 3)
            or data["evaluated"].shape != (n, 3) or data["evaluated"].dtype != np.float32
            or data["source"].shape != (n, 3)):
        raise ValueError("Inconsistent whole mesh/key shape")
    return data


def exact(a, b):
    return a.dtype == b.dtype and a.shape == b.shape and a.tobytes() == b.tobytes()


def differences(a, b, fields=None):
    if a is None or b is None:
        return None
    return sorted(key for key in (a.keys() | b.keys()) if (fields is None or key in fields)
                  and (key not in a or key not in b or not exact(a[key], b[key])))


def changed(a, b):
    if a.dtype != b.dtype or a.shape != b.shape:
        raise ValueError("Inconsistent arrays in bitwise native delta")
    values = (np.ascontiguousarray(a).view(np.uint8).reshape(len(a), -1)
              != np.ascontiguousarray(b).view(np.uint8).reshape(len(b), -1))
    return np.flatnonzero(values.any(axis=1)).tolist()


def QA_original(case):
    prior = read(PRIOR32 / "intake" / (case + ".json"))
    old = read(checked(prior["source"]))
    proof = read(checked(old["registration"]))
    reference = read(checked(old["measurement"]))["reference"]
    ref = np.asarray(read(checked({"path": reference["path"], "sha256": reference["sha256"],
                                   "bytes": Path(reference["path"]).stat().st_size}))["positions_world"])
    original = packet(checked(prior["original_native"]["arrays"]))
    medium = packet(checked(prior["medium_native"]["arrays"]))
    trial = packet(PRIOR32 / "scoring" / (case + "_candidate_native") / "NATIVE.npz")
    return prior, proof, ref, original, medium, trial


def wire(leaf, name):
    value = optional(leaf, name)
    return value if isinstance(value, dict) else {}


def rejected(row):
    body = row.get("result", {})
    return row.get("isError") is True or (
        body.get("status") in {"not_found", "unknown", "rejected", "failed"}
        and not body.get("saved") and not body.get("verified"))


def wire_protocol(leaf, names, required=None):
    ordinary = leaf / "ordinary"
    tx, rx = (ordinary / (tag + ".jsonl") for tag in ("TX", "RX"))
    if not tx.is_file() or not rx.is_file():
        return {"status": "no_complete_wire"}
    sent = [json.loads(line) for line in tx.read_bytes().splitlines() if line]
    received = {row["id"]: row for line in rx.read_bytes().splitlines() if line
                if "id" in (row := json.loads(line))}
    result = {}
    for name in names:
        wrapped = wire(leaf, name)
        if not wrapped:
            continue
        decoded = [(s, received.get(s["id"])) for s in sent if s.get("method") == "tools/call"
                   and s["params"]["name"] == wrapped["request"]["tool"]
                   and s["params"].get("arguments") == wrapped["request"]["arguments"]]
        candidates = []
        for request, reply in decoded:
            if not reply or "result" not in reply:
                continue
            content = reply["result"].get("content", ())
            if content and content[0].get("type") == "text":
                body = json.loads(content[0]["text"])
                if body == wrapped["result"] and reply["result"].get("isError") == wrapped.get("isError"):
                    candidates.append(request)
        if len(candidates) > 1:
            candidates = [request for request in candidates if type(request["id"]) is int
                          and optional(ordinary,f"{request['id']:03}_CLOCK")==wrapped.get("clock")]
        if len(candidates) != 1:
            result[name] = {"matches": len(candidates), "status": "failed_to_join"}
            continue
        elapsed = wrapped.get("clock", {})
        result[name] = {"request_id": candidates[0]["id"], "status": wrapped["result"].get("status"),
                        "is_error": wrapped["isError"], "clock": elapsed}
    wanted = set(required or names)
    qualified = all(name in result and "request_id" in result[name] for name in wanted)
    return {"status": "pass" if qualified else "incomplete_or_unmatched",
            "archived_tx": pin(tx), "archived_rx": pin(rx), "calls": result}


def exact_ray(leaf, tag, state, reg, target):
    phases = {"SELECTED_MEDIUM": "ACTUAL_SELECTED_MEDIUM", "RETURNED_NATIVE": "ACTUAL_RETURNED_MEDIUM"}
    alternatives = [tag, phases.get(tag, tag)]
    name, wrapper = next(((key+"_RAY_DECODED", data) for key in alternatives
        if (data:=optional(leaf,key+"_RAY_DECODED")) is not None), (None,None))
    if wrapper is None or state is None:
        return None
    mesh = state["triangles"]
    polygons = state["polygons"]
    direction = np.asarray(reg["visibility_ray"]["direction_world"])
    direction = direction / np.linalg.norm(direction)
    ids = reg["source_vertices"]
    trio = state["world"][ids]
    subject = reg["object_name"]
    result = {"target_vertex": target, "wire": pin(leaf/(name+".json"))}
    assert int(wrapper.get("target_vertex", target)) == target
    for key, point, face_rows in (("target", state["world"][target], np.flatnonzero(np.any(mesh == target, axis=1))),
                                 ("center", np.asarray(reg["barycentric"]) @ trio,
                                  np.asarray([reg["source_triangle"]]))):
        hit = wrapper[key]
        expected = set(map(int, polygons[face_rows]))
        bound = np.allclose(point, hit["point_world"], atol=1e-12, rtol=0)
        match = expected == set(hit["expected_native_polygons"])
        t = hit.get("front_gap_mm")
        if t is None:
            status = "unknown_no_first_hit"
        elif t > .002:
            status = "nearer_same_object" if hit["owner"] == subject else "nearer_foreground"
        elif (hit["owner"] == subject and hit["polygon"] in expected
              and hit["position_mismatch_mm"] <= .002):
            native = state["world"][mesh[face_rows[polygons[face_rows]==hit["polygon"]]]]
            normal = np.cross(native[:,1]-native[:,0], native[:,2]-native[:,0])
            toward = normal @ -direction / np.maximum(1e-300, np.linalg.norm(normal, axis=1))
            status = "visible_native_position" if np.any(toward > .25) else "native_normal_unresolved"
        else:
            status = "native_owner_face_or_depth_unresolved"
        result[key] = {**hit, "role": status, "exact_point_from_native_snapshot": bool(bound),
                       "exact_incident_source_face_set": match}
    return result


def ray_is(result, target, center="visible_native_position"):
    return (result is not None and result["target"]["role"] == target and result["center"]["role"] == center
            and all(sub["exact_point_from_native_snapshot"] and sub["exact_incident_source_face_set"]
                    for sub in (result["target"], result["center"])))


def ownership(case):
    gui = case.get("gui_close") or {}
    return (gui.get("status") == "pass" and gui.get("process_reaped") is True
            and not gui.get("released_port", {}).get("any_listener"))


def changed_trial(before, after, proof, expected_points):
    edits = changed(before["evaluated"], after["evaluated"])
    block_changes = changed(before["key"], after["key"])
    meta = json.loads(before["key_metadata"].item())
    layer = next(i for i, row in enumerate(meta) if row["name"] == "Human Eye · Local Lift")
    other_keys = [i for i in range(len(meta)) if i != layer]
    hard = set().union(*proof["hard_regions"].values())
    invalid = sorted(set(edits) - set(expected_points))
    immutable = sorted((before.keys() | after.keys()) - MOVING_FIELDS)
    return {"changed_vertices": edits, "key_matches_evaluated": block_changes == edits,
            "other_key_blocks_exact": exact(before["key_coordinates"][other_keys], after["key_coordinates"][other_keys]),
            "immutable_field_differences": differences(before, after, immutable),
            "outside_authorization": invalid, "hard_protected_vertices_changed": sorted(set(edits) & hard)}


def validate_reopen(leaf, case, stage):
    link = case.get("reopen")
    p = checked(link) if isinstance(link, dict) and "path" in link else leaf/"PRODUCT_REOPEN.json"
    if not p.is_file():
        return {"status": "missing"}
    reopen = read(p)
    saved = reopen["save_receipt"]
    open_result = reopen["verification"]["readback"]
    cold = reopen["verification"]["process"]
    draft, medium = stage["preview"], stage["source_medium"]
    expected = {"0/0": medium["base_geometry_sha256"], "1/0": medium["evaluated_geometry_sha256"],
                "1/1": draft["evaluated_geometry_sha256"], "restored_1/1": draft["evaluated_geometry_sha256"]}
    photos = stage.get("views", {})
    photo_pairs = {}
    for name in ("complete", "closeup"):
        if name not in photos:
            continue
        view = photos[name]
        data = read(checked(view)) if isinstance(view,dict) and "path" in view and "images" not in view else view
        body = data["body"]
        expected_roles = 6 if name=="complete" else 2
        photo_pairs[name] = (body["base_geometry_sha256"]==expected["1/0"]
            and body["evaluated_geometry_sha256"]==expected["1/1"] and body["preview_ref"]==draft["preview_ref"]
            and len(data["images"])==expected_roles
            and all(checked(row["file"]).suffix==".png" for row in data["images"].values()))
    required = {"complete", "closeup"} if case["family"]=="richie" else {"complete"}
    pin_ok = pin(Path(saved["path"])) == case["delivery"] and saved["saved_sha256"] == case["delivery"]["sha256"]
    okay = (reopen["status"]=="verified" and reopen["verified"] and reopen["saved"] and not reopen["save_reapplied"]
            and cold["pid"]==open_result["pid"] and cold["pid"]!=case["gui_close"]["pid"]
            and cold["exit_code"]==0 and cold["process_reaped"] and all(open_result["checks"].values())
            and open_result["last_stroke"]["geometry_by_weight"]==expected and pin_ok
            and saved["preview_ref"] == draft["preview_ref"] and saved["selected_preview_ref"] == medium["preview_ref"]
            and required <= {name for name, passed in photo_pairs.items() if passed})
    return {"status":"pass" if okay else "fail", "reopen":pin(p), "cold_pid":cold["pid"],
            "geometry_by_weight":open_result["last_stroke"]["geometry_by_weight"],
            "same_preview_photo_binding":photo_pairs}


def measured_center(reg, ref, state):
    axis = np.asarray(reg["view_direction_outward"])
    axis = axis / np.linalg.norm(axis)
    ids = reg["source_vertices"]
    return float(np.asarray(reg["barycentric"]) @ (((ref[ids] - state["world"][ids]) @ axis) * reg["units_m"]*1000))


def success_comparison(case, reg, source, prior, before, after, ref, stage, rays):
    effects = changed_trial(before, after, reg, prior["center_permission"]["vertices"])
    estimated = stage["preview"]["transition_detection"]
    reviewed = stage["review"]["transition_detection"]
    prev_c, now_c = measured_center(reg, ref, before), measured_center(reg, ref, after)
    center = reviewed["center"]
    public_points = reviewed.get("points", [])
    expected_points = set(prior["center_permission"]["inspection_vertices"])
    independent_rows = []
    outward = np.asarray(reg["view_direction_outward"])
    outward /= np.linalg.norm(outward)
    signed_mm = {label: (ref - mesh["world"]) @ outward * reg["units_m"] * 1000
                 for label, mesh in (("before",before),("trial",after))}
    for row in public_points:
        i = row["source_vertex"]
        for mesh, prefix, field, endpoint in ((before,"before_","before_signed_residual_mm","before"),
                (after,"","signed_residual_mm","trial")):
            witness = row[prefix+"source_face_witness"]
            if witness is None:
                independent_rows.append((i,endpoint,"missing_exact_native_witness"))
                continue
            face = witness["source_triangle"]
            if (witness["source_vertices"] != mesh["triangles"][face].tolist()
                    or int(mesh["polygons"][face]) != witness["source_polygon"]
                    or witness["barycentric"] != [float(p==i) for p in mesh["triangles"][face]]
                    or row[field] is None or abs(row[field]-signed_mm[endpoint][i]) > 1.e-6):
                independent_rows.append((i,endpoint,"native_point_or_residual_mismatch"))
    target = EXPECTED[case][0]
    gates = {"scope_and_protection": not any(effects[k] for k in ("immutable_field_differences",
                "outside_authorization","hard_protected_vertices_changed")) and effects["key_matches_evaluated"]
                and effects["other_key_blocks_exact"]
                and all(signed_mm["before"][i]>.105 and signed_mm["trial"][i]>=0
                        for i in effects["changed_vertices"]),
             "actual_points_match_032": exact(after["evaluated"], source["local"])
                and len(effects["changed_vertices"])==EXPECTED[case][1] and target in effects["changed_vertices"],
             "all_requested_exact_point_rows": not independent_rows
                and set(row["source_vertex"] for row in public_points)==expected_points
                and len(public_points)==len(expected_points)
                and reviewed["inspection_counts"]["both_qualified"]==len(expected_points),
             "same_preview_detection": (
                estimated["binding"]["evaluated_geometry_sha256"]==reviewed["binding"]["evaluated_geometry_sha256"]
                ==stage["preview"]["evaluated_geometry_sha256"]),
             "center_half_and_real": abs(now_c-prev_c*.5)<=.02 and center["target_depth_mm"] is not None
                and abs(center["before_target_depth_mm"]-prev_c)<1e-6 and abs(center["target_depth_mm"]-now_c)<1e-6,
             "target_and_center_open_exactly": all(ray_is(r, "visible_native_position") for r in rays),
             "actual_review_protection_passed": stage["review"]["checks"]["status"]=="pass",
             "detector_had_no_extra_movement": estimated["motion"]==reviewed["motion"]
                and reviewed["motion"]["outside_authorized_support_changes"]==0
                and not any(reviewed["motion"]["hard_protection_changes"].values())}
    return {"gates":gates,"movement":effects,"independent_point_inconsistencies":independent_rows,
            "center_mm":{"before":prev_c,"trial":now_c},"published_center":center,
            "published_point_rows":len(public_points)}


def refusal_comparison(leaf, family, reg, before, restored, callback_restore, transient, start,
                       post_revert, stage, rays, native_truth, previous_trial, reference, times):
    expected = EXPECTED[family][0]
    monitor = optional(leaf,"NATIVE_WRITE_MONITOR") or {}
    events = monitor.get("events", ())
    tags = [entry.get("tag") for entry in events]
    winner = stage["preview"]
    if "TRANSIENT_TRIAL" not in tags:
        return {"stage":"prewrite_refusal","gates":{},"preview":winner,"raw_monitor":monitor,
                "attempts":[monitor.get("before_attempts"),monitor.get("after_attempts")],
                "caveat":"No independently captured temporary write; endpoint counterfactual is not a product trial."}
    if transient is None:
        return {"stage":"transient_callback_evidence_incomplete","gates":{},"raw_monitor":monitor}
    state0 = differences(before, restored)
    state_cb = differences(before, callback_restore)
    revert_state = differences(start, post_revert)
    trace = times.get("ACTUAL_TRANSITION_PREVIEW",{}).get("clock",{})
    common_events = (tags==["TRANSIENT_TRIAL","CALLBACK_RESTORED"]
                     and all(e["in_product_write"] and e["attempts"]==2 for e in events)
                     and all(trace.get("start_ns",np.inf)<=e["at_ns"]<=trace.get("received_ns",-np.inf) for e in events))
    candidate_motion = changed_trial(before, transient, reg, native_truth["center_permission"]["vertices"])
    product_rejected = winner.get("rejected_trial_ref")
    stale = {name:rejected(wire(leaf,name)) for name in REJECTED_NAMES}
    known_mid = stage["source_medium"]
    recovered = stage["retained_measure"]["body"]
    review = stage["retained_review"]["body"]
    retained_detector = review.get("transition_detection",{})
    stale_scope = all(wire(leaf,name).get("request",{}).get("arguments",{}).get("preview_ref")==product_rejected
                      for name in REJECTED_NAMES[:-1])
    attempted_operation = wire(leaf,"REJECTED_COMMIT").get("request",{}).get("arguments",{}).get("operation_id")
    retry_operation = wire(leaf,"REJECTED_RESULT").get("request",{}).get("arguments",{}).get("operation_id")
    opt = stage["measured_after_attempt"]["body"]
    after_scalar = opt.get("transition",{})
    old_restore = stage["revert"]["body"]
    preview_clock = trace.get("received_ns",0)-trace.get("start_ns",0)
    gates = {"independent_actual_write_and_rollback_in_request_window": common_events,
             "full_native_state_restored_inside_and_after_request": state0==state_cb==[],
             "same_current_ref_and_previous_review_identical": (
                 monitor.get("observer_removed") is True and monitor.get("after_dirty") is False
                 and monitor.get("before_ref")==monitor.get("after_ref")==known_mid["preview_ref"]
                 and monitor.get("before_review")==monitor.get("after_review")==
                    [stage["pre_review"]["review_ref"],known_mid["preview_ref"]]),
             "actual_extra_attempt_consumed": monitor.get("before_attempts")==1 and monitor.get("after_attempts")==2
                 and after_scalar.get("reason")=="local_refine_trial_attempt_limit_reached",
             "exact_target_newly_occluded_and_center_visible": ray_is(rays[0], "visible_native_position")
                 and ray_is(rays[1], "nearer_foreground") and ray_is(rays[2], "visible_native_position")
                 and rays[1]["target"]["owner"]==str(transient["foreground_name"].item()),
             "temporary_motion_only_inside_authorization": expected in candidate_motion["changed_vertices"]
                 and not candidate_motion["outside_authorization"] and not candidate_motion["hard_protected_vertices_changed"]
                 and candidate_motion["key_matches_evaluated"] and candidate_motion["other_key_blocks_exact"]
                 and candidate_motion["immutable_field_differences"]==[]
                 and exact(transient["evaluated"],previous_trial["local"]),
             "ordinary_refusal_reports_restored_not_selected_trial": (
                 winner.get("status")=="no_repair" and winner.get("selected_draft_restored_exactly") is True
                 and winner.get("wrote_shape_key") is False and bool(product_rejected)
                 and winner["preview_ref"]==known_mid["preview_ref"]
                 and winner["evaluated_geometry_sha256"]==known_mid["evaluated_geometry_sha256"]),
             "all_rejected_reference_operations_fail": all(stale.values()) and stale_scope
                 and bool(attempted_operation) and attempted_operation==retry_operation,
             "ordinary_read_review_and_revert_retain_medium": (
                 not stage["retained_measure"]["isError"] and recovered["status"]=="measured"
                 and recovered["evaluated_geometry_sha256"]==known_mid["evaluated_geometry_sha256"]
                 and not stage["retained_review"]["isError"] and review["status"]=="reviewed"
                 and review["preview_ref"]==known_mid["preview_ref"] and (
                     not retained_detector or retained_detector["binding"]["evaluated_geometry_sha256"]
                     ==known_mid["evaluated_geometry_sha256"])
                 and not stage["revert"]["isError"] and old_restore["status"]=="reverted"
                 and revert_state==[]),
              "no_rejected_delivery": not any(p.is_file() for p in (leaf/"delivery").iterdir())}
    trial_detector = winner.get("transition_detection")
    public = winner.get("transition",{})
    stale_offer = public.get("status")=="proposed" or bool(public.get("writable_vertices"))
    stale_actual = public.get("center",{}).get("actual_mm")
    public_diagnostics = {"signals_new_write":stale_offer,"unqualified_current_center_mm":stale_actual,
                          "public_status":public.get("status")}
    history = winner.get("rejected_trial",{})
    hidden = next((r for r in history.get("visibility_after",{}).get("unknown_vertices",())
                   if r["source_vertex"]==expected), {})
    current_ref_is_exact = (public.get("status")=="unchanged" and public.get("preview_ref")==known_mid["preview_ref"]
                            and public.get("evaluated_geometry_sha256")==known_mid["evaluated_geometry_sha256"]
                            and winner.get("shape_key_coordinate_sha256")==known_mid["shape_key_coordinate_sha256"])
    trans_center = history.get("transient_readback",{}).get("center_actual_mm")
    history_ref_is_exact = bool(history and history.get("is_current") is False and history.get("transiently_written") is True
        and history.get("disposition")=="rejected_and_rolled_back" and history.get("preview_ref")==product_rejected
        and history.get("evaluated_geometry_sha256")!=known_mid["evaluated_geometry_sha256"]
        and trans_center is not None and abs(trans_center-measured_center(reg,reference,transient))<1e-6
        and hidden.get("reason")=="foreground_native_surface"
        and np.allclose(hidden["target_world"],transient["world"][expected],rtol=0,atol=1e-12)
        and hidden.get("foremost",{}).get("object",[])[-1:] == [str(transient["foreground_name"].item())]
        and rays[1] is not None and abs(hidden["foremost"]["signed_depth_from_target_mm"]+
                                       rays[1]["target"]["front_gap_mm"])<=.002
        and history.get("visibility_after",{}).get("center",{}).get("reason")=="visible_exact_native_position")
    public_diagnostics.update(current_ref_bound=current_ref_is_exact, historical_ref_bound=history_ref_is_exact,
                              verified_historical_center_mm=trans_center)
    gates["abandoned_detection_is_not_published_as_current"] = (
        not stale_offer and stale_actual is None and current_ref_is_exact and history_ref_is_exact
        and (not trial_detector or trial_detector.get("rejected_trial_restored") is True))
    physical = gates["independent_actual_write_and_rollback_in_request_window"] and gates[
        "full_native_state_restored_inside_and_after_request"]
    return {"stage":"actual_transient_write_restored" if physical else "transient_with_unclosed_checks",
            "gates":gates,"restore_differences":{"returned":state0,"callback":state_cb,"after_later_revert":revert_state},
            "attempts":[monitor.get("before_attempts"),monitor.get("after_attempts")],
            "raw_monitor":pin(leaf/"NATIVE_WRITE_MONITOR.json"),"product_rejected_ref":product_rejected,
            "frame_state_after_refusal":known_mid["preview_ref"],"transient_movement":candidate_motion,
            "ordinary_refusal_semantics":public_diagnostics,
            "post_refusal_next_attempt_reason":after_scalar.get("reason"),
            "observer_wall_ns":monitor.get("callback_wall_ns"),"observed_request_wall_ns":preview_clock}


def stationary_fixture(state, recipe):
    panel = recipe["panel"]
    if panel is None:
        return state["foreground_name"].item() == "" and len(state["foreground_world"]) == 0
    return (state["foreground_name"].item() == recipe["foreground_name"]
            and state["foreground_loops"].tolist() == [0,1,2,3]
            and np.max(np.linalg.norm(state["foreground_world"]-np.asarray(panel["corners_world"]),axis=1))
                * recipe["units_m"] * 1000 <= .001)


def ordinary_summary(generation, row, recipe):
    family, variant = row["family"], row["case"]
    leaf = generation / f"{family}_{variant}"
    core = {"family":family,"variant":variant,"status":row["status"],"elapsed_ns":row["wall_ns"],
            "result":pin(leaf/"RESULT.json"),"released_owned_host":ownership(row),
            "actual_deliveries":[pin(p) for p in sorted((leaf/"delivery").glob("*.blend"))]}
    if not row.get("stage"):
        return {**core,"gate":False,"reached":"no_complete_stage","error":row.get("error")}
    stage = read(checked(row["stage"]))
    medium = stage.get("source_medium", {})
    if not medium:
        return {**core,"gate":False,"reached":"earlier_ordinary_refusal",
                "first_business_receipts":{key: wire(leaf,key).get("result") for key in ("BOUND", "SELECTED_MEDIUM")},
                "stage":pin(leaf/"STAGE.json")}
    selected = snapshot(leaf,"SELECTED_MEDIUM")
    original = snapshot(leaf,"ORIGINAL_NATIVE")
    returned = snapshot(leaf,"RETURNED_NATIVE")
    accepted = snapshot(leaf,"ACTUAL_TRIAL")
    reverted = snapshot(leaf,"REVERTED_ORIGINAL")
    transient = snapshot(leaf,"TRANSIENT_TRIAL")
    callback = snapshot(leaf,"CALLBACK_RESTORED")
    prior, old_reg, ref, old_original, old_medium, old_trial = QA_original(family)
    reg = read(leaf/"OBLIQUE_REGISTERED_SOURCE.json")
    target = EXPECTED[family][0]
    required = ("BOUND","SELECTED_MEDIUM","REVIEW_MEDIUM_BEFORE_TRIAL","TRANSITION_READ","ACTUAL_TRANSITION_PREVIEW")
    refused = stage["preview"].get("status") != "previewed" or stage.get("preview_error")
    if refused:
        required += ("MEASURE_RETAINED_MEDIUM","READ_RETAINED_MEDIUM","MEASURE_AFTER_ATTEMPT","REVERT_RETAINED_MEDIUM")
        if stage["preview"].get("rejected_trial_ref"):
            required += REJECTED_NAMES
    else:
        required += ("READ_DETECTION_POINTS",)
        required += (("COMMIT_WITHOUT_PHOTOS","COMPLETE_WIRE","SAME_DRAFT_AFTER_PHOTOS","SELECTED_AND_SAVED")
                     if variant=="open" else ("RESTORE_SELECTED_MEDIUM",))
        if variant=="open" and family=="richie":
            required += ("CLOSEUP_WIRE",)
    clocks = wire_protocol(leaf, required)
    same_source = (target==recipe["target_vertex"] and reg["visibility_ray"]==recipe["ray"]
        and {key:value for key,value in reg.items() if key!="visibility_ray"}
        == {key:value for key,value in old_reg.items() if key!="visibility_ray"})
    frozen_starts = (original is not None and selected is not None
       and exact(original["evaluated"],old_original["local"]) and exact(selected["evaluated"],old_medium["local"])
       and all(exact(selected[key],old_medium[key]) for key in ("matrix","triangles","loops","polygons"))
       and all(exact(original[key],selected[key]) for key in ("source","source_triangles","source_loops",
                                                             "source_polygons","source_matrix","object_frame")))
    stationary = (original is not None and selected is not None
        and all(stationary_fixture(s,recipe) for s in (original,selected,accepted,transient,callback,returned,reverted)
                if s is not None))
    baseline_gate = {"exact_registered_oblique_ray":same_source, "frozen_starting_geometry":frozen_starts,
                     "foreground_fixed_in_actual_snapshots":stationary,"ordinary_rpc_matches":clocks["status"]=="pass",
                     "owned_resources_cleanly_reaped":core["released_owned_host"]}
    core.update(stage=pin(leaf/"STAGE.json"),public_slot_wire=clocks,common_gates=baseline_gate,
                array_proofs={tag:pin(p) for tag in ("ORIGINAL_NATIVE","SELECTED_MEDIUM","TRANSIENT_TRIAL","ACTUAL_TRIAL",
                    "CALLBACK_RESTORED","RETURNED_NATIVE","REVERTED_ORIGINAL") if (p:=leaf/(tag+"_ARRAYS.npz")).is_file()})
    before_ray = exact_ray(leaf,"SELECTED_MEDIUM",selected,reg,target) or exact_ray(
        leaf,"ACTUAL_SELECTED_MEDIUM",selected,reg,target)
    returned_ray = exact_ray(leaf,"RETURNED_NATIVE",returned,reg,target)
    if refused:
        transient_ray = exact_ray(leaf,"ACTUAL_TRANSIENT_TRIAL",transient,reg,target)
        rays = (before_ray,transient_ray,returned_ray)
        detail = refusal_comparison(leaf,family,reg,selected,returned,callback,transient,original,
                                    reverted,stage,rays,prior,old_trial,ref,clocks.get("calls",{}))
        core.update(reached=detail["stage"], outcome=detail, exact_native_rays=dict(zip(
                    ("medium","transient","restored"),rays,strict=True)),
                    gate=(variant=="fixed_on_trial_ray" and bool(detail["gates"])
                          and all(detail["gates"].values()) and all(baseline_gate.values())))
        return core
    if accepted is None:
        return {**core,"gate":False,"reached":"missing_accepted_native_snapshot"}
    accepted_ray = exact_ray(leaf,"ACTUAL_TRIAL",accepted,reg,target)
    detail = success_comparison(family,reg,old_trial,prior,selected,accepted,ref,stage,(before_ray,accepted_ray))
    monitor = optional(leaf,"NATIVE_WRITE_MONITOR") or {}
    tags = [entry.get("tag") for entry in monitor.get("events",())]
    detail["gates"]["ordinary_success_matches_actual_temporary_state"] = (
        tags==["TRANSIENT_TRIAL"] and differences(transient,accepted)==[]
        and monitor.get("before_attempts")==1 and monitor.get("after_attempts")==2
        and monitor.get("after_ref")==stage["preview"]["preview_ref"])
    if variant=="open":
        saved = validate_reopen(leaf,row,stage) if row["status"]=="saved_verified" else {"status":"missing"}
        detail["gates"]["real_same_draft_images_save_and_cold_reopen"] = (
            saved["status"]=="pass" and len(core["actual_deliveries"])==1
            and wire(leaf,"COMMIT_WITHOUT_PHOTOS").get("result",{}).get("saved") is False)
        core["product_reopen"] = saved
    else:
        detail["gates"]["actual_accepted_draft_discarded"] = (differences(selected,returned)==[] and
            stage["revert"]["body"].get("restored_selected_preview_ref")==medium["preview_ref"]
            and stage["revert"]["body"]["evaluated_geometry_sha256"]==medium["evaluated_geometry_sha256"]
            and ray_is(returned_ray,"visible_native_position") and not core["actual_deliveries"])
    core.update(reached="accepted_ordinary_trial",outcome=detail,
                exact_native_rays={"medium":before_ray,"accepted":accepted_ray,"returned":returned_ray},
                gate=variant!="fixed_on_trial_ray" and all(detail["gates"].values()) and all(baseline_gate.values()))
    return core


def pure_pair(generation, family, entries):
    def lane(variant):
        return generation/f"{family}_{variant}"
    a,b=(lane(k) for k in ("open","fixed_beyond_both_rays"))
    if any(entries.get((family,k),{}).get("reached")!="accepted_ordinary_trial"
           for k in ("open","fixed_beyond_both_rays")):
        return {"status":"missing_or_refused"}
    geometry = sorted(k for k in REQUIRED if not k.startswith("foreground_"))
    before = differences(snapshot(a,"SELECTED_MEDIUM"),snapshot(b,"SELECTED_MEDIUM"),geometry)
    after = differences(snapshot(a,"ACTUAL_TRIAL"),snapshot(b,"ACTUAL_TRIAL"),geometry)
    views = [wire(leaf,"READ_DETECTION_POINTS")["result"]["transition_detection"] for leaf in (a,b)]
    fields = ("inspection_counts","residual_counts","center","motion","coordinate_checks","points")
    same = {key:views[0][key]==views[1][key] for key in fields}
    return {"status":"pass" if before==after==[] and all(same.values()) else "mismatch",
            "same_native_fields_before":before==[],"same_native_fields_after":after==[],
            "differing_fields_before":before,"differing_fields_after":after,"same_public_detector_fields":same}


def regressions(generation):
    expected = {("face","point_only"),("richie","point_only"),("face","external"),("face","wrong_layer")}
    result = []
    for row in read(generation/"RESULT.json")["cases"]:
        family, kind = row["family"], row["case"]
        leaf = generation/f"{family}_{kind}"
        qa = {"family":family,"case":kind,"stage":row["status"],"product_did_not_deliver":
              not list((leaf/"delivery").glob("*.blend")),"resources_reaped":ownership(row),"gate":False}
        if (family,kind) not in expected or not row.get("stage"):
            result.append(qa)
            continue
        stage = read(checked(row["stage"]))
        if kind=="point_only":
            target = EXPECTED[family][0]
            reviewed = stage.get("review",stage.get("retained_review",{}))
            measurement = reviewed.get("transition_detection",{})
            match = next((r for r in measurement.get("points",()) if r["source_vertex"]==target),None)
            forecast = stage.get("measure",{}).get("transition",{})
            accepted = leaf/"ACTUAL_TRIAL_ARRAYS.npz"
            before = leaf/"SELECTED_MEDIUM_ARRAYS.npz"
            if accepted.is_file() and before.is_file():
                native = changed(packet(accepted)["evaluated"],packet(before)["evaluated"])
                native_safe = target not in native and len(native)==EXPECTED[family][1]-1
            else:
                native = []
                native_safe = stage["status"]=="preview_refused_preserved" and not accepted.exists()
            raw_ray = optional(leaf,"ACTUAL_SELECTED_MEDIUM_RAY_DECODED")
            visible = raw_ray.get("target",{}) if raw_ray else {}
            qa["static_target_unknown_and_unmoved"] = (native_safe and match is not None
                and match["signed_residual_mm"] is None and match["within_authorized_write_support"] is False
                and visible.get("owner") not in (None,"Subject") and visible.get("front_gap_mm",0)>.002
                and target not in forecast.get("writable_vertices", ()))
            qa["gate"] = qa["static_target_unknown_and_unmoved"]
            qa["actual_changed"] = native
        elif kind=="external":
            before,after=(packet(checked(stage[k])) for k in ("actual_native_before","actual_native_after"))
            qa["actual_external_changes"]={k:changed(before[k],after[k]) for k in ("evaluated","key","source")}
            qa["gate"] = (row["status"]=="external_edit_refused" and qa["actual_external_changes"]==
                          {"evaluated":[7030],"key":[7030],"source":[]}
                          and rejected(wire(leaf,"UNPERMITTED_EXTERNAL_SAVE")))
        else:
            qa["gate"] = row["status"]=="wrong_layer_refused" and rejected(wire(leaf,"WRONG_LAYER"))
        qa["gate"] &= qa["resources_reaped"] and qa["product_did_not_deliver"]
        qa["result"] = pin(leaf/"RESULT.json")
        result.append(qa)
    return {"status":"pass" if {(r["family"],r["case"]) for r in result}==expected
            and len(result)==len(expected) and all(r["gate"] for r in result) else "incomplete_or_failed",
            "cases":result,"ordinary_run":pin(generation/"RESULT.json")}


def run(generation, out, regression):
    began = perf_counter_ns()
    result_path = generation/"RESULT.json"
    result = read(result_path)
    frozen_path = RAW/"fixtures_001/FROZEN.json"
    frozen = read(frozen_path)
    cells = {}
    for row in result["cases"]:
        family,case = row["family"],row["case"]
        try:
            cells[family,case] = ordinary_summary(generation,row,frozen["families"][family]["cases"][case])
        except (ValueError, KeyError, IndexError, TypeError, OSError, AssertionError) as exc:
            cells[family,case] = {"family":family,"variant":case,"gate":False,"reached":"offline_audit_error",
                                  "error":str(exc),"ordinary_result":pin(generation/f"{family}_{case}/RESULT.json")}
    pairs = {family:pure_pair(generation,family,cells) for family in EXPECTED}
    full = {(family,case) for family in EXPECTED for case in CASES}
    archived = PRIOR33/"scoring/final/GATE.json"
    regression_result = regressions(regression) if regression else {"status":"new_regression_not_supplied"}
    out.parent.mkdir(parents=True,exist_ok=True)
    scientific = (set(cells)==full and len(result["cases"])==len(full) and all(row["gate"] for row in cells.values())
                  and all(p["status"]=="pass" for p in pairs.values()))
    with out.open("x",encoding="utf-8") as dest:
        json.dump({"status":"pass" if scientific and regression_result["status"]=="pass" else "partial_or_failed",
                   "ordinary_run":pin(result_path),"frozen_fixtures":pin(frozen_path),"product":result["product"],
                   "scientific_six_slot_gate":scientific,"cases":list(cells.values()),"open_offset_pairs":pairs,
                   "regressions":regression_result,"archived_033_baseline_controls":pin(archived),
                   "model_sessions":result["models"],"scoring_ns":perf_counter_ns()-began},
                  dest,ensure_ascii=False,indent=2,allow_nan=False)
    print(out,scientific,flush=True)
    for label,row in cells.items():
        print(*label,row["gate"],row["reached"],row.get("error",""),flush=True)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("--regression",type=Path)
    opts=cli.parse_args()
    run(opts.generation,opts.out,opts.regression)
