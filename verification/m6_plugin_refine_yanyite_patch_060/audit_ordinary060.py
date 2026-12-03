"""Authenticate archived or current ordinary tool evidence without loading Blender."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from freeze_ordinary060 import INCIDENT, PRODUCT, ROOT, pin


HISTORY = ROOT.with_name("M6-PLUGIN-REFINE-TRANSITION-GUIDE-046") / "engineering" / "controlled_safety_001" / "RESULT.json"
LOCAL = "human_eye_local_refine"
NATIVE_FIELDS = ("local", "world", "triangles", "matrix")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def checked(record):
    pathname = Path(record["path"])
    actual = pin(pathname)
    require(actual["sha256"] == record["sha256"] and actual["size"] == record.get("size", record.get("bytes")), f"Archive hash differs {pathname}")
    return pathname


def frames(path):
    offset = 0
    for raw in path.read_bytes().splitlines(keepends=True):
        row = {"path": str(path), "offset": offset, "bytes": len(raw), "sha256": sha256(raw).hexdigest()}
        offset += len(raw)
        if raw.strip():
            yield row, json.loads(raw)


def rpc(leaf):
    directory = leaf / "ordinary"
    sent = list(frames(directory / "TX.jsonl"))
    incoming = list(frames(directory / "RX.jsonl"))
    by_id = {}
    for stamp, value in incoming:
        if "id" in value:
            require(value["id"] not in by_id, "production replies reused a request ID")
            by_id[value["id"]] = (stamp, value)
    records = []
    for stamp, value in sent:
        if "id" not in value:
            continue
        receive = by_id.get(value["id"])
        event = {"id": value["id"], "method": value["method"], "request": value.get("params"), "sent": stamp,
                 "received": receive[0] if receive else None}
        clock = directory / f"{value['id']:03}_CLOCK.json"
        if clock.is_file():
            time = read(clock)
            require(time["tx_bytes"] in {stamp["bytes"], stamp["bytes"]-1}
                    and (receive is None or time["rx_bytes"] in {receive[0]["bytes"], receive[0]["bytes"]-1})
                    and time["start_ns"] <= time["received_ns"], "native stdio clock and counted raw bytes differ")
            event.update(time=time, clock_pin=pin(clock))
        if receive:
            reply = receive[1].get("result", {})
            event["is_error"] = reply.get("isError", "error" in receive[1])
            if value["method"] == "tools/list":
                event["tools"] = [tool["name"] for tool in reply["tools"]]
            if value["method"] == "tools/call" and reply.get("content"):
                content = reply["content"]
                event["body"] = json.loads(content[0]["text"])
                event["image_blocks"] = len([item for item in content if item.get("type") == "image"])
        records.append(event)
    return records


def operation(rows, name, request=None):
    observed = [row for row in rows if row["method"] == "tools/call" and row["request"]["name"] == LOCAL
                and row["request"]["arguments"].get("op") == name and (request is None or row["request"]["arguments"] == request)]
    require(len(observed) == 1 and observed[0].get("body") is not None, f"Expected one real ordinary request and reply for {name}")
    return observed[0]


def equal_native(before, after, keys=NATIVE_FIELDS):
    with np.load(before, allow_pickle=False) as left, np.load(after, allow_pickle=False) as right:
        require(all(name in left.files and name in right.files for name in keys), "Native state array is missing a required field")
        return all(left[key].dtype == right[key].dtype and left[key].shape == right[key].shape
                   and left[key].tobytes() == right[key].tobytes() for key in keys)


def actual_motion(before, after, *, metres, allowed, lid, opposite, main_source_faces, outward, strength_cap_mm):
    """Compare visible editable current states, without opening the healthy file."""
    with np.load(before, allow_pickle=False) as old, np.load(after, allow_pickle=False) as new:
        expected = ("base_local", "triangles", "triangle_loops", "polygons", "edges", "material_slots", "matrix")
        require(all(old[key].dtype == new[key].dtype and old[key].shape == new[key].shape
                    and old[key].tobytes() == new[key].tobytes() for key in expected),
                "Actual stage changed original native topology, matrix, base or material identity")
        native = old["local"]
        local = new["local"]
        require(native.dtype == local.dtype == np.dtype("float32") and native.shape == local.shape,
                "Unknown or unequal native mesh point layout")
        changed = np.flatnonzero(np.any(native.view(np.uint32) != local.view(np.uint32), axis=1))
        moved = np.zeros(len(native), dtype=bool)
        moved[changed] = True
        faces = old["triangles"]
        affected = np.flatnonzero(np.any(moved[faces], axis=1))
        original, actual = old["world"], new["world"]
        require(np.isfinite(original).all() and np.isfinite(actual).all() and metres > 0,
                "Nonfinite ordinary coordinates or units")
        delta = (actual - original) * (1000 * metres)
        length = np.linalg.norm(delta, axis=1)
        edges = np.unique(np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
        gradient = np.linalg.norm(delta[edges[:, 1]] - delta[edges[:, 0]], axis=1) / np.maximum(
            (1000 * metres) * np.linalg.norm(original[edges[:, 1]]-original[edges[:, 0]], axis=1), 1.e-9)
        old_triangle, new_triangle = original[faces[affected]], actual[faces[affected]]
        n0 = np.cross(old_triangle[:, 1]-old_triangle[:, 0], old_triangle[:, 2]-old_triangle[:, 0])
        n1 = np.cross(new_triangle[:, 1]-new_triangle[:, 0], new_triangle[:, 2]-new_triangle[:, 0])
        lengths = np.linalg.norm(n0, axis=1) * np.linalg.norm(n1, axis=1)
        orientations = np.einsum("ij,ij->i", n0, n1)
        cosine_available = lengths > 0
        angle = np.rad2deg(np.arccos(np.clip(orientations[cosine_available] / lengths[cosine_available], -1., 1.)))
        out = np.asarray(outward, dtype=float)
        require(out.shape == (3,) and np.isclose(np.linalg.norm(out), 1.), "Independent public direction was not a registered normalized axis")
        active = length.max(initial=0.)
        outside = np.setdiff1d(changed, allowed)
        lid_hits = np.intersect1d(changed, lid)
        opposite_hits = np.intersect1d(changed, opposite)
        other = np.setdiff1d(affected, main_source_faces)
        reverse = affected[orientations < 0.]
        unknown = affected[~cosine_available | (orientations == 0.)]
        return {"scope_and_original_limits_pass": bool(len(changed) and len(changed) <= 256 and
                    not any(len(group) for group in (outside, lid_hits, opposite_hits, other, reverse, unknown))
                    and active <= strength_cap_mm and float(gradient.max(initial=0.)) <= .55
                    and float((delta @ out).min(initial=0.)) >= -.002),
                "native_movement": changed.tolist(), "affected_native_triangles": affected.tolist(),
                "outside_authority": outside.tolist(), "lower_lid": lid_hits.tolist(), "opposite_eye": opposite_hits.tolist(),
                "affected_outside_registered_layer": other.tolist(), "reversed_native_triangles": reverse.tolist(),
                "uncertain_orientation": unknown.tolist(), "maximum_orientation_change_deg": float(angle.max(initial=0.)),
                "peak_mm": float(active), "total_mm": float(length.sum()), "maximum_original_edge_gradient": float(gradient.max(initial=0.))}


def actual_two_arm_motion(before, selected_a, selected_b, guide_vertices, marker_corners):
    with np.load(before, allow_pickle=False) as old, np.load(selected_a, allow_pickle=False) as a, np.load(selected_b, allow_pickle=False) as b:
        marker, guide = (np.asarray(group, dtype=np.intp) for group in (marker_corners, guide_vertices))
        return {"three_source_marker_corners_identical_across_arms": a["local"][marker].tobytes() == b["local"][marker].tobytes(),
                "B_fixed_semantic_guide": old["local"][guide].tobytes() == b["local"][guide].tobytes(),
                "A_moved_guide_corner_ids": guide[np.any(old["local"][guide] != a["local"][guide], axis=1)].tolist()}


def capture_summary(leaf, result, rows):
    closer = read(leaf / "ordinary" / "CLOSED.json")
    native = result.get("gui_close", {})
    require(result["model_sessions"] == 0 and closer["exit_code"] == 0 and closer["reader_closed"] and not closer["forced"]
            and native["process_reaped"] and native["exit_code"] == 0 and not native["released_port"]["any_listener"],
            "Ordinary model-free request process, host or port did not truly close")
    return {"real_requests": len(rows), "business_requests": len([row for row in rows if row["method"] == "tools/call"]),
            "business_s": sum(row["time"]["received_ns"] - row["time"]["start_ns"] for row in rows if row["method"] == "tools/call")/1.e9,
            "wire_sent": sum(row["sent"]["bytes"] for row in rows), "wire_returned": sum(row["received"]["bytes"] for row in rows if row["received"]),
            "whole_s": result["wall_ns"]/1.e9, "product_commit": result["product"]["commit"], "product_source_sha256": result["product"]["identity"]["source_sha256"],
            "provider_exit": pin(leaf / "ordinary" / "CLOSED.json"), "ordinary_owner_pid": native["pid"], "ordinary_owner_port": native["released_port"],
            "own_source_file_unchanged": native["owned_copy_unchanged"], "original_source_file_unchanged": native["source_unchanged"]}


def historical(outfile):
    plan = read(HISTORY)
    require(plan["status"] == "pass" and plan["models"] == 0, "046 archive lacks authenticated historical controls")
    controls = {}
    for name, archived in plan["results"].items():
        index = read(checked(archived["result"]))
        stage = read(checked(index["stage"]))
        outcome = checked(index["record"])
        leaf = outcome.parent
        result = read(outcome)
        rows = rpc(leaf)
        preview = operation(rows, "preview")
        copied = read(leaf / "PREVIEW.json")
        require(preview["request"]["arguments"] == copied["arguments"] and preview["body"] == copied["body"] == stage["draft"]
                and preview["is_error"] is copied["is_error"] and not any((leaf / "delivery").glob("*.blend*")),
                "Archived controller summary differs from physical preview or caused delivery")
        moment = "NATIVE_TRIAL.npz"
        if name == "ordinary_revert":
            revert = operation(rows, "revert")
            require(not preview["is_error"] and preview["body"]["status"] == "previewed" and revert["body"]["status"] == "reverted"
                    and not equal_native(leaf / "NATIVE_BEFORE.npz", leaf / moment), "Historical revert did not start from an actual altered trial")
            moment = "NATIVE_REVERTED.npz"
        else:
            reason = index["expected_reason"]
            message = " ".join(preview["body"].get(k, "") or "" for k in ("error", "reason"))
            require(reason in message and preview["body"].get("status") != "previewed", "Actual original operation missed expected control")
        before, end = leaf / "NATIVE_BEFORE.npz", leaf / moment
        require(equal_native(before, end), "Historical refusal/revert changed captured native coordinates, triangles or transform")
        controls[name] = {"actual_preview_request": preview["sent"], "actual_preview_reply": preview["received"],
                          "refusal_reason_or_status": preview["body"].get("reason") or preview["body"].get("error") or "reverted",
                          "native_before": pin(before), "native_after_control": pin(end), "physical_qa": index["physical_setup"],
                          "scope": "046 Face historical; verify 060 current Yanyite separately", "ordinary_cost_and_custody": capture_summary(leaf, result, rows)}
    with outfile.open("x", encoding="utf-8") as out:
        json.dump({"status": "pass", "history": pin(HISTORY), "controls": controls}, out, ensure_ascii=False, indent=2)
        out.write("\n")


def current_anchor(intake, outfile):
    leaf = intake / "ordinary_anchor_001"
    cold = intake / "public_open_001" / "current"
    claimed = read(leaf / "RESULT.json")
    setup = read(leaf / "native" / "READY.json")
    cold_case = read(cold / "RESULT.json")
    record = checked(claimed["exact_cold_read"])
    require(record == checked(cold_case["metadata"]) and cold_case["child_exited"] and cold_case["exit_code"] == 0
            and cold_case["original_unchanged"], "Fresh authorized current cold-open identity rejected")
    current = read(record)
    proof = read(INCIDENT)
    anchor = proof["principal_anchor"]["reference"]
    foreground = current["first_anchor_actual"]
    actual, = foreground["native"]
    units = current["unit_scale_metres"]
    require(current["pid"] != setup["pid"] and current["pid"] == cold_case["pid"] and not setup["background"]
            and current["frame"] == [setup["frame"], setup["subframe"]] and setup["scale_length"] == units
            and current["object"] == foreground["object"] == proof["subject_name"] and foreground["status"] == "measured"
            and actual["native_triangle"] == anchor["source_triangle"] and actual["vertices"] == anchor["source_vertices"]
            and actual["polygon"] == anchor["source_polygon"] and not current["modifiers"] and not current["editable_object_data"]["linked"],
            "Current ordinary and independent native skin authority could not be matched")
    snapshots = (cold / "NATIVE.npz", checked(claimed["exact_actual_gui_array"]))
    require(equal_native(*snapshots) and pin(snapshots[0])["sha256"] == current["arrays"]["sha256"],
            "Independent working-copy source and ordinary native scope coordinates were not the same")
    with np.load(snapshots[0], allow_pickle=False) as arrays:
        face = actual["native_triangle"]
        require(arrays["triangle_loops"][face].tolist() == anchor["source_corner_loops"]
                and int(arrays["material_slots"][face]) == actual["material_slot"], "Original native material or loop identity changed")
        location = np.asarray(actual["barycentric"]) @ arrays["world"][arrays["triangles"][face]]
        residual_mm = float(np.linalg.norm(location - foreground["point"])*units*1000)
        require(residual_mm <= .002, "Actual foremost face and rebuilt same-corner barycentric point differ")
    rows = rpc(leaf)
    requests = [row for row in rows if row["method"] == "tools/call"]
    live, = requests
    body = live["body"]
    copied = read(checked(claimed["ordinary_anchor"]))
    require(claimed["status"] == "pass" and claimed["scene_writes"] == claimed["models"] == 0
            and claimed["source"]["commit"] == PRODUCT and not live["is_error"] and live["request"]["name"] == "human_eye_scene_observe"
            and body == copied["body"] and live["request"]["arguments"] == copied["arguments"]
            and not live["image_blocks"] and body["read_only"] and not body["execution_authority"]
            and body["region_ref"] == claimed["region_reference"] and body["region_ref"]["source_triangle_indices"] == [face]
            and body["source_mapping"]["triangles_source_vertices"] == [actual["vertices"]], "True production observe did not identify the authorized current anchor")
    config = read(checked(claimed["real_readonly_config"]))
    require("local_refine" not in config and not any((leaf / "delivery").glob("*.blend*")), "Read-only anchor intake gained experiment write authority")
    native_close = read(checked(claimed["owner_exit"]))
    costs = capture_summary(leaf, {"model_sessions": claimed["models"], "gui_close": native_close,
                                  "wall_ns": claimed["wall_ns"], "product": claimed["source"]}, rows)
    with outfile.open("x", encoding="utf-8") as out:
        json.dump({"status": "pass_current_read_only_anchor", "ordinary_protocol": live["sent"], "ordinary_receipt": live["received"],
                   "observer": costs, "native_identity": pin(record), "match_npz_four_fields": [pin(item) for item in snapshots],
                   "same_native_triangle": actual, "current_open_barycentric_residual_mm": residual_mm,
                   "actual_only_visible_mesh": [name for name, vis in current["visible_objects"].items() if vis["type"] == "MESH" and vis["viewport_visible"]],
                   "scope_limit": "Anchor validated, no write scope or candidate before complete public licensing and independent eligibility. Same material slot is not proof that two Yanyite triangles are on the same skin sheet."},
                  out, ensure_ascii=False, indent=2)
        out.write("\n")


def first_surface(world, faces, origin, direction):
    a, b, c = world[faces].transpose(1, 0, 2)
    ab, ac = b-a, c-a
    cross = np.cross(direction, ac)
    determinant = np.einsum("ij,ij->i", ab, cross)
    div = np.where(np.abs(determinant) > 1.e-15, determinant, np.inf)
    from_a = origin-a
    u = np.einsum("ij,ij->i", from_a, cross) / div
    perpendicular = np.cross(from_a, ab)
    v = perpendicular @ direction / div
    distance = np.einsum("ij,ij->i", perpendicular, ac) / div
    ok = np.flatnonzero((distance > 0) & (u > -1.e-8) & (v > -1.e-8) & (u+v < 1.+1.e-8))
    if not len(ok):
        return None
    winner = int(ok[np.argmin(distance[ok])])
    return winner, float(distance[winner])


def camera_pixel_matrix(world, camera):
    pose = np.asarray(camera["matrix_world"], dtype=float)
    image = np.asarray(camera["resolution"], dtype=float)
    native = (world-pose[:3, 3]) @ np.linalg.inv(pose[:3, :3]).T
    return image/2. + native[:, :2] * image / camera["ortho_scale"] * [1., -1.]


def support_diagnostic(frozen_file, outfile):
    frozen = read(frozen_file)
    folder = frozen_file.parent
    inputs = read(checked(frozen["inputs"]))
    require(checked(inputs["registration"]) == folder / "REGISTRATION.json"
            and checked(inputs["transition_guide"]) == folder / "TRANSITION_GUIDE.json"
            and frozen["write_qualification"] == "read_only_diagnostic_no_trial", "Audit received unfrozen or trial-authorized inputs")
    registration = read(folder / "REGISTRATION.json")
    guide = read(folder / "TRANSITION_GUIDE.json")
    note = read(checked(frozen["author_intent"]))
    current = checked(frozen["current_coordinate_source"])
    source = read(current.with_name("NATIVE.json"))
    require(current.parent.name == "current" and source["stage"] == "current" and not frozen["saw_private_health_coordinates"],
            "Only public currently visible geometry is eligible for authority audit")
    with np.load(current, allow_pickle=False) as saved:
        world, faces = saved["world"], saved["triangles"]
        allowed = np.asarray(registration["transition_vertices"], dtype=np.intp)
        hard = set(sum(registration["hard_regions"].values(), []))
        nodes = np.full(len(world), -1, dtype=np.intp)
        nodes[allowed] = np.arange(len(allowed))
        require(not (set(allowed) & hard), "Declared authority intersects hard protection")
        edges = np.unique(np.sort(faces[:, ((0, 1), (1, 2), (2, 0))].reshape(-1, 2), axis=1), axis=0)
        edge_map = nodes[edges]
        boundary = np.unique(edge_map[(edge_map >= 0).sum(axis=1) == 1])
        boundary = boundary[boundary >= 0]
        inside = edge_map[(edge_map >= 0).all(axis=1)]
        costs = np.full((len(allowed), len(allowed)), np.inf)
        costs[inside[:, 0], inside[:, 1]] = np.linalg.norm(world[allowed[inside[:, 0]]] - world[allowed[inside[:, 1]]], axis=1)*registration["units_m"]
        costs = np.minimum(costs, costs.T)
        np.fill_diagonal(costs, 0.)
        for intermediate in range(len(allowed)):
            costs = np.minimum(costs, costs[:, intermediate, None] + costs[intermediate, None, :])
        origin = np.asarray(registration["point_world"])
        seed = np.asarray(registration["source_vertices"], dtype=np.intp)
        min_dist = (costs[nodes[seed]] + np.linalg.norm(world[seed]-origin, axis=1)[:, None]*registration["units_m"]).min(axis=0)
        limit = registration["max_radius_m"]
        boundary_dist = costs[boundary].min(axis=0) if len(boundary) else np.full(len(allowed), np.inf)
        support = allowed[(min_dist < limit) & (boundary_dist > 0.)]
        # Reconstruct all three public marks from current native corners and
        # two exact orthographic ray directions independently of annotation code.
        marks = []
        marker_vertices = set()
        for note_mark in frozen["marks"]:
            row = note_mark["triangle"]
            verts = faces[row]
            marker_vertices.update(map(int, verts))
            require(verts.tolist() == note_mark["vertices"] and saved["triangle_loops"][row].tolist() == note_mark["corner_loops"]
                    and int(saved["polygons"][row]) == note_mark["polygon"], "Current marker native corners/loops changed")
            native_point = np.asarray(note_mark["barycentric"]) @ world[verts]
            directions = {}
            for role, description in source["cameras"].items():
                camera = np.asarray(description["matrix_world"], dtype=float)
                view = -camera[:3, 2]
                view /= np.linalg.norm(view)
                ray_origin = native_point - view * ((native_point-camera[:3, 3]) @ view)
                result = first_surface(world, faces, ray_origin, view)
                require(result is not None and result[0] == row, "Independent native ray did not recover the same public marker")
                directions[role] = {"first_native_triangle": result[0], "endpoint_error_mm": float(np.linalg.norm(
                    ray_origin + result[1]*view - native_point)*registration["units_m"]*1000)}
            marks.append({"native_triangle": row, "vertex_ids": verts.tolist(), "native_ray_first_hits": directions})
        missing = marker_vertices.difference(map(int, support))
        edge_to_hard = {(int(v), int(h)) for v, h in np.concatenate((saved["edges"], saved["edges"][:, ::-1]))
                        if v in marker_vertices and h in hard}
        require(set(support) == set(frozen["support"]) and missing == set(frozen["unsupported_marker_vertices"])
                and edge_to_hard == {tuple(row) for row in frozen["native_edges_to_hard_protection"]}
                and bool(missing) and not any(v in hard for v in marker_vertices), "Independent native support did not reproduce public obstruction")
        line = np.asarray(note["guide"]["screen_xy"])
        corridor = note["guide"]["corridor_px"]
        projected = camera_pixel_matrix(world[support], source["cameras"]["front"])
        left, right = line[:-1], line[1:]
        along = right-left
        ratio = np.sum((projected[:, None, :]-left[None, :, :]) * along[None, :, :], axis=2) / np.sum(along**2, axis=1)
        closest = left + np.clip(ratio, 0., 1.)[:, :, None]*along
        dist = np.linalg.norm(projected[:, None, :] - closest, axis=2).min(axis=1)
        inside_guide = set(map(int, support[(dist <= corridor)])).difference(marker_vertices)
        native_cover = [sorted(map(int, edge)) for edge in saved["edges"] if set(edge) <= inside_guide]
        require(not native_cover and not guide["vertices"] and not guide["faces"], "Public corridor contained unexpectedly legal guide")
        missing_reason = {int(v): {"anchor_path_mm": float(min_dist[nodes[v]]*1000) if np.isfinite(min_dist[nodes[v]]) else None,
                                   "zero_boundary_fade": bool(boundary_dist[nodes[v]] == 0.)} for v in sorted(missing)}
    with outfile.open("x", encoding="utf-8") as out:
        json.dump({"status": "reproduced_public_no_trial_support", "public_freeze": pin(frozen_file), "current_native_capture_only": pin(current),
                   "public_markers_two_orthographic_rays": marks, "allowed_vertex_count": len(allowed), "native_boundary_vertex_count": len(boundary),
                   "nonzero_effective_native_support": support.tolist(), "marker_corners_with_zero_support": missing_reason,
                   "direct_mark_corner_to_hard_protection_edges": sorted(edge_to_hard), "legal_semantic_guide_candidate_vertices": sorted(inside_guide),
                   "actual_native_edges_within_supported_guide_corridor": native_cover,
                   "no_audit_scoring_truth_access_or_write_attempt": True},
                  out, ensure_ascii=False, indent=2)
        out.write("\n")


def read_qualification(leaf, outfile):
    batch = read(leaf / "RESULT.json")
    plan = read(leaf / "PLAN.json")
    checks = {}
    for arm in ("A", "B"):
        described = batch["cases"].get(arm)
        if described is None:
            checks[arm] = {"status": "not_run"}
            continue
        endpoint = checked(described["actual"])
        history = endpoint.parent
        result = read(endpoint)
        rows = rpc(history)
        require(result["arm"] == arm and result["product"]["commit"] == PRODUCT and result["model_sessions"] == 0,
                "Read-only qualification used the wrong unchanged product or arm")
        business = [row for row in rows if row["method"] == "tools/call"]
        require(all(row["request"]["name"] == "human_eye_scene_observe" or (
                    row["request"]["name"] == LOCAL and row["request"]["arguments"].get("op") in {"bind", "measure_sparse"}) for row in business)
                and not list((history / "delivery").glob("*.blend*")), "Read-only source qualification sent a write or delivered files")
        stage = read(checked(result["stage"]))
        cost = capture_summary(history, result, rows)
        bound, measured = None, None
        for row in business:
            args = row["request"]["arguments"]
            if args.get("op") == "bind":
                bound = row
            if args.get("op") == "measure_sparse":
                measured = row
        status = "not_run"
        if bound:
            status = bound["body"].get("status", "refused") if bound.get("body") else "no_return"
        record = {"original_lane": result["status"], "bound_state": status, "measure_status": "not_run", "product_or_transport_error": result.get("error"),
                  "actual_wire": [{k: row[k] for k in ("request", "sent", "received")} for row in business],
                  "cost_and_custody": cost}
        if measured is not None:
            body = measured["body"]
            copied = read(history / "MEASURE_BEFORE.json")
            require(copied["body"] == body == stage["sparse_before"] and copied["arguments"] == measured["request"]["arguments"]
                    and body["scope_ref"] == bound["body"]["scope_ref"]
                    and equal_native(history / "NATIVE_BEFORE.npz", checked(stage["after"])) and stage["native_state_unchanged"],
                    "Qualified measure did not use its own successful bind or preserve actual native state")
            evidence = body.get("target_evidence", {})
            record.update(measure_status=body.get("status"), qualification=evidence.get("status"), measurement_reason=evidence.get("reason"),
                          public_marked_target_count=len(body.get("marked_target_measurement", [])),
                          native_before=pin(history / "NATIVE_BEFORE.npz"), native_after=pin(checked(stage["after"])))
        physical = history / "ACTUAL_FOREGROUND.json"
        if physical.is_file():
            point = read(physical)
            front = point["first_before"]
            closer = point["first_after"]
            actual = bound["body"]
            copy = read(history / "ORDINARY_BIND.json")
            setup = read(history / "PUBLIC_FOREGROUND.json")
            depth_axis = np.asarray(point["source_ray"]["direction_world"], dtype=float)
            shift = np.asarray(front["position"]) - closer["position"]
            advance = float(shift @ depth_axis)*1000
            clean_actual = leaf.parent / "diagnostic_001" / arm / "NATIVE_BEFORE.npz"
            require(measured is None and point["status"] == "pass" and point["foreg_only_on_disposable_scene"]
                    and front["hit"] and closer["hit"] and front["object"] == point["object"] and front["polygon"] == point["source_polygon"]
                    and closer["object"] != front["object"] and closer["object"] == point["temporary_mesh_name"]
                    and abs(advance-point["offset_toward_camera_mm"]) <= .002 and setup["origin"] == "actual_unmodified_addon_TCP_queue"
                    and point["source_positions_or_keys_written"] == 0 and not point["saved_scene"]
                    and bound["is_error"] and "local_refine_principal_surface_occluded_unresolved_or_wrong_orientation" in actual["error"]
                    and copy["body"] == actual == stage["scope"] and not actual["host_mutation_started"]
                    and stage["native_state_unchanged"] and equal_native(clean_actual, history / "NATIVE_BEFORE.npz")
                    and equal_native(history / "NATIVE_BEFORE.npz", checked(stage["after"])),
                    "Physical control does not establish current source occlusion and exact no-write ordinary refusal")
            for name in ("tx", "rx"):
                checked(setup[name])
            record.update(actual_foreground=pin(physical), actual_native_setup_rpc=pin(history / "PUBLIC_FOREGROUND.json"),
                          measured_foreground_advance_mm=advance, refusal=actual["error"], no_write=True,
                          native_before=pin(history / "NATIVE_BEFORE.npz"), native_after=pin(checked(stage["after"])))
        checks[arm] = record
    require(not plan["actual_write_allowed"] and batch["preview_or_write_requests"] == batch["models"] == 0
            and not batch.get("actual_correction_or_save_authorized", False),
            "Read-only source preflight consent mismatch")
    with outfile.open("x", encoding="utf-8") as out:
        json.dump({"status": "verified_read_only_qualification", "ordinary_source_status": batch["status"],
                   "actual_preflight": pin(leaf / "RESULT.json"), "observations": checks}, out, ensure_ascii=False, indent=2)
        out.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", nargs="?", choices=("history", "anchor", "support", "qualify"), default="history")
    parser.add_argument("--historical-out", "--out", type=Path, required=True)
    parser.add_argument("--intake", type=Path, default=ROOT / "intake")
    parser.add_argument("--leaf", type=Path)
    options = parser.parse_args()
    if options.phase == "history":
        historical(options.historical_out)
    elif options.phase == "anchor":
        current_anchor(options.intake, options.historical_out)
    elif options.phase == "support":
        support_diagnostic(options.leaf, options.historical_out)
    else:
        read_qualification(options.leaf, options.historical_out)
