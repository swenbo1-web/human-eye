"""Audit 043's ordinary deliveries against native 041 endpoints, with optional post-timing rendering."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_selected_draft_compare_042"))
import audit042 as prior

native = prior.geometry
read, put, pin = prior.read, prior.put, prior.pin
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECT-BY-MEASUREMENT-043")
CONTRACT = "5f9e0892ca225ead4bf4e6e7dfe30a088e4c13c0:docs/M6_PLUGIN_REFINE_SELECT_BY_MEASUREMENT_043_TASK.md"
BLOB = "84e381d6eb4ed37cc0c5e29a22138a495dbcd52d"
ORACLE_SHA256 = "f4f1795b99c2deef1c98dd571c4bf09523216b4af628886b82a0b4508b27777a"
PRODUCTS = {
    "A": "51ec9456fa736a6e520dfdedf0bacfa5be3fa341",
    "B": "a1a19f3dda03c720c2b4031c96ce170af23dc59b",
}
FORMAL_SELECTION = {"s01": "light", "s02": "light", "s03": "subtle", "s04": "subtle"}
ORDER = {"A_previous": "light", "B_previous": "light", "B_original": "subtle", "A_original": "subtle"}
SECTION = "horizontal_radius_div_2"
INTERVAL = (0.20, 0.30)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def close_native_numbers(actual, expected):
    # The last floating-point digits of BLAS transforms can depend on the
    # interpreter build. 1e-9 mm is far below the fixed 0.008 mm proof guard.
    if isinstance(actual, float) and isinstance(expected, float):
        return abs(actual - expected) <= 1e-9
    if type(actual) != type(expected):
        return False
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(
            close_native_numbers(value, expected[key]) for key, value in actual.items())
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(
            close_native_numbers(a, b) for a, b in zip(actual, expected))
    return actual == expected


def freeze_oracle(path):
    contract_blob = subprocess.check_output(
        ["git", "rev-parse", CONTRACT], cwd=HERE, text=True).strip()
    require(contract_blob == BLOB, "043 contract blob differs")
    archived = prior.ROOT / "independent/FROZEN_ORACLE.json"
    archive = read(pin(archived, ORACLE_SHA256)["path"])
    require(archive["status"] == "pass", "042 native oracle was not qualified")
    # Recompute from source arrays before loading any 043 result. The 042
    # evaluator uses continuous foreground spans and an original registration.
    registration = native.configured()
    snapshots = {stage: prior.numeric_snapshot(stage) for stage in prior.STATES}
    anchor = native.measure_registered_anchor(snapshots["before"]["subject"], registration["registration"])
    results = {
        f"{start}_to_{end}": prior.compare_snapshots(snapshots[start], snapshots[end], registration, anchor)
        for start, end in (("before", "subtle"), ("subtle", "light"), ("before", "light"), ("light", "subtle"))
    }
    for pair, result in results.items():
        require(close_native_numbers(result, archive["comparisons"][pair]),
                f"Independent registered profile differs at {pair}")
    require(prior.protection(snapshots, registration) == archive["protection"],
            "Independent native protection differs from the archived oracle")
    choices = {}
    for name, basis in (("previous", "subtle"), ("original", "before")):
        width = results[f"{basis}_to_light"]["sections"][SECTION]
        require(width["status"] == "measured" and width["window_mm"] == 7, "Required section not measured")
        delta = width["positive_sag_reduction_mm"]
        guard = prior.GUARD_MM
        if INTERVAL[0] <= delta - guard and delta + guard <= INTERVAL[1]:
            expected = "light"
        elif delta + guard < INTERVAL[0] or delta - guard > INTERVAL[1]:
            expected = "subtle"
        else:
            raise ValueError("Uncertainty crosses the decision boundary")
        choices[name] = {"basis": basis, "reduction_mm": delta, "selected": expected}
    require(all(choices[case.split("_")[1]]["selected"] == dose for case, dose in ORDER.items()),
            "Independently recomputed choice differs from frozen order")
    output = {
        "status": "pass", "contract_blob": contract_blob, "native_oracle_042": pin(archived),
        "acceptance_interval_mm": INTERVAL, "uncertainty_mm": prior.GUARD_MM,
        "choices": choices, "sections": results, "reference_target_depth_mm": None,
    }
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    put(path, output)
    return output


def archive_oracle(frozen):
    source = frozen["native_oracle_042"]
    require(source == pin(source["path"]), "Frozen native archive identity changed")
    return read(source["path"])


def endpoint_hash(oracle, dose):
    return oracle["geometry"][dose]["reopened_evaluated_geometry_sha256"]


def compare_live_arrays(path, oracle, dose):
    archive = oracle["geometry"][dose]["native_arrays"]
    require(archive == pin(archive["path"]), "Reference native arrays changed")
    fields = ("local", "world", "triangles", "matrix")
    with np.load(archive["path"], allow_pickle=False) as expected, np.load(path, allow_pickle=False) as live:
        for key in fields:
            require(expected[key].dtype == live[key].dtype and expected[key].tobytes() == live[key].tobytes(),
                    f"Actual {dose} draft differs in {key}")
    return pin(path)


def contact_checks(review):
    check = review["checks"]
    contact = check["contact_and_face_orientation"]
    flips, touches = contact["flips"], contact["contacts"]
    require(check["status"] == contact["status"] == flips["status"] == touches["status"] == "pass",
            "Product contact, orientation or protection check failed")
    require(check["hard_position_changes"] == {"lower_lid": 0, "contralateral_eye": 0}
            and check["outside_support_changes"] == 0 and check["actual_changed_vertices"] == 57
            and check["authored_corner_normals_unchanged"],
            "Product recorded unintended motion or altered authored normals")
    require(touches["completed"] and touches["new_penetration_count"] == 0 and touches["unknown_pair_count"] == 0
            and flips["checked"] == contact["changed_face_count"] == 132
            and flips["fail_count"] == 0 and flips["unknown_count"] == 0,
            "Product contact or orientation check has incomplete or unsafe endpoints")
    visibility = review["deformation_visibility"]
    require(visibility["status"] == "clear", "Required complete face visibility is unknown")
    return contact


def pin_named_key(reopened, arrays, saved, meta):
    receipt = reopened["key_coordinates"]
    require(pin(receipt["path"]) == receipt, "Native key arrays changed")
    key_blocks = reopened["key_blocks"]
    require(len(key_blocks) == 2, "Saved scene contains a different set of keys")
    basis, key = key_blocks
    require(basis["name"] == "Basis" and key["name"] == saved["layer"]
            and key["relative_to"] == "Basis" and key["value"] == 1 and not key["mute"]
            and key["vertex_group"] == "" and meta["shape_keys_relative"]
            and any(item["name"] == key["name"] and item["value_editable"] for item in meta["shape_keys"]),
            "Saved layer is not the single editable relative lift")
    with np.load(receipt["path"], allow_pickle=False) as key_file, np.load(arrays["path"], allow_pickle=False) as mesh:
        coords = key_file["key_coordinates"]
        require(len(coords) == 2 and np.array_equal(coords[0], mesh["base"]) and np.array_equal(coords[1], mesh["points"]),
                "Native key coordinates do not reproduce basis and selected shape exactly")
        for data, block in zip(coords, key_blocks, strict=True):
            require(sha256(data.tobytes()).hexdigest() == block["coordinates_sha256"],
                    "Raw key bytes do not match the recorded key digest")
        selected = coords[1]
        digest = sha256(str((selected.dtype.str, selected.shape)).encode("ascii") + selected.tobytes()).hexdigest()
        require(digest == saved["shape_key_coordinate_sha256"], "Named key bytes differ from published key")
    toggle = reopened["key_exercise"]
    require(toggle["key"] == native.MANAGED_LAYER and toggle["reopened_initial_value"] == toggle["restored_value"] == 1
            and toggle["disabled_value_used"] == 0 and toggle["restored_geometry_exact"]
            and toggle["zero_weight_geometry_sha256"] == native.old_reopen("before")["evaluated_geometry_sha256"],
            "Fresh click off/on did not recover source and exact selected shape")
    return {"shape_keys": receipt, "key": key, "exercise": toggle}


def audit_native_delivery(cold, oracle, dose, saved, review, owner_pid):
    """Check a real fresh native capture, its world coordinates, and frozen archive identity."""
    cold = Path(cold)
    saved_file = pin(saved["path"], saved["saved_sha256"])
    metadata, closed, reopened = (read(cold / name) for name in ("NATIVE.json", "CLOSED.json", "NATIVE_REOPEN.json"))
    require(saved_file["bytes"] == saved["bytes"] and saved_file == metadata["source"] == reopened["input"],
            "Fresh Blender did not read published file bytes")
    require(saved["saved_host_pid"] == owner_pid != reopened["pid"] == metadata["pid"] == closed["pid"]
            and closed["exit_code"] == 0 and closed["completed"] and closed["source_unchanged"],
            "Independent Blender process did not complete or share the exact saved file")
    archived = oracle["geometry"][dose]["scene_pose"]
    require(all(metadata[key] == archived[key] for key in native.POSE_KEYS) and metadata["object"] == saved["object"],
            "Registered native object, material or pose changed")
    require(metadata["array_file"] == pin(cold / "NATIVE.npz"), "Native capture array fingerprint mismatch")
    compare_live_arrays(cold / "NATIVE.npz", oracle, dose)
    require(reopened["scene_objects"] == native.old_reopen("before")["scene_objects"],
            "Saved object inventory or companion transforms differ")
    arrays = reopened["mesh_input_arrays"]
    require(arrays == pin(arrays["path"]) and native.product_wire_geometry(reopened) == endpoint_hash(oracle, dose)
            == saved["evaluated_geometry_sha256"] == review["evaluated_geometry_sha256"],
            "Independent native geometry hash differs from the chosen draft")
    shading = native.shade(native.old_reopen("before"), reopened)
    require(shading["all_stable_authored_arrays_exact"], "Authored mesh or scene geometry arrays changed")
    keys = pin_named_key(reopened, arrays, saved, metadata)

    baseline = prior.numeric_snapshot("before")
    snapshot = native.load_snapshot(cold)
    expected_snapshot = prior.numeric_snapshot(dose)
    for field in native.NATIVE_KEYS:
        require(np.array_equal(snapshot["subject"][field], baseline["subject"][field]), f"Native {field} changed")
    require(snapshot["occluders"].keys() == baseline["occluders"].keys(), "Scene surface composition changed")
    for name, occluder in snapshot["occluders"].items():
        require(all(np.array_equal(array, baseline["occluders"][name][field]) for field, array in occluder.items()),
                "Companion native surface changed")
    case = native.configured()
    world = snapshot["subject"]["world"]
    original = baseline["subject"]["world"]
    expected_motion = oracle["protection"][dose]
    moved = np.flatnonzero(np.any(world != original, axis=1)).tolist()
    require(moved == expected_motion["moved_native_vertices"] and len(moved) == 57, "57 native movements differ")
    groups = case["registration"]["hard_regions"]
    locked = expected_motion["frozen_native_vertices"]
    outside = np.setdiff1d(np.arange(len(original)), case["registration"]["transition_vertices"])
    require(len(locked) == 9 and len(groups["lower_lid"]) == 518 and len(groups["contralateral_eye"]) == 483,
            "Protection denominator changed")
    for name, ids in {"locked": locked, "outside": outside, **groups}.items():
        require(np.array_equal(original[ids], world[ids]), f"Protected {name} coordinates moved")
    require(np.array_equal(world, expected_snapshot["subject"]["world"]), "Fresh native endpoint differs")
    movement = native.motion(baseline["subject"], snapshot["subject"], case)
    require(not movement["protection_broken"] and not movement["nonpositive_orientation_triangles"]
            and not movement["degenerate_orientation_triangles"] and not movement["nonpositive_outward_moved_vertices"],
            "Independent native orientation or position protection failed")
    contact = contact_checks(review)
    archived_contact = contact_checks(prior.get_receipt(prior.ORIGINAL / f"wind_open_{dose}/ORDINARY_REVIEW.json"))
    for key in ("scope", "changed_face_rows", "contacts", "flips"):
        require(contact[key] == archived_contact[key], f"Final contact proof differs: {key}")
    return {
        "blend": saved_file, "independent_pid": reopened["pid"], "source_arrays": pin(cold / "NATIVE.npz"),
        "reopen_receipt": pin(cold / "NATIVE_REOPEN.json"), "independent_cleanup": pin(cold / "CLOSED.json"),
        "native_motion": movement, "locked": locked, "hard_counts": {name: len(ids) for name, ids in groups.items()},
        "outside_count": len(outside), "shade": shading, "key": keys, "current_contact_and_orientation": contact,
        "contact_scope": "Live ordinary endpoint proof bound to the exact native endpoint and matched to the independently reopened archive",
    }


def audit_operation(leaf, oracle, dose, commit, verify, preview, review, owner_pid):
    """Check actual ordinary save/readback wire payloads with request, result and args keys."""
    path = Path(leaf)
    commit_args, saved = commit["args"], commit["body"]
    verify_args, proof = verify["args"], verify["body"]
    require(commit_args["op"] == "commit" and verify_args["op"] == "verify_delivery"
            and commit_args["delivery"] == "save_copy_and_reopen"
            and saved["status"] == "saved" and saved["preview_ref"] == review["preview_ref"] == preview["preview_ref"]
            and commit_args["preview_ref"] == saved["preview_ref"]
            and commit_args["review_ref"] == saved["review_ref"] == review["review_ref"]
            and commit_args["operation_id"] == saved["operation_id"] == verify_args["operation_id"] == proof["operation_id"]
            and commit_args["session_id"] == verify_args["session_id"]
            and saved["layer"] == preview["layer"] == native.MANAGED_LAYER
            and saved["base_geometry_sha256"] == endpoint_hash(oracle,"before")
            and saved["shape_key_coordinate_sha256"] == preview["shape_key_coordinate_sha256"]
            and saved["native_setter_reapplied_on_commit"] is False,
            "Ordinary save/lookup does not identify the selected preview, review and same operation")
    require(proof["status"] == "verified" and proof["saved"] and proof["verified"]
            and proof["save_reapplied"] is False and proof["saved_file_unchanged"],
            "Original ordinary verify_delivery did not independently read a verified unchanged file")
    saved_file = Path(saved["path"]).resolve(strict=True)
    require(saved_file.is_relative_to(path.resolve() / "delivery"), "Saved result outside the private slot")
    delivery = path / "delivery"
    files = sorted(delivery.glob("*.blend*"))
    require(files == [saved_file], "Unexpected or duplicate Blender delivery")
    render_sources = sorted((delivery / ".local_refine_views").rglob("*.blend*"))
    require(all(entry.name == "render_snapshot.blend" for entry in render_sources), "Unknown private render file")
    require(set(delivery.rglob("*.blend*")) == {saved_file, *render_sources}, "Unaccounted Blender copy")
    require((proof["saved_file"]["bytes"], proof["saved_file"]["sha256"]) == (saved["bytes"], saved["saved_sha256"])
            and proof["saved_file"]["mtime_ns"] == saved_file.stat().st_mtime_ns,
            "Ordinary verified disk identity changed")
    identity = [commit_args[key] for key in ("session_id", "operation_id", "preview_ref", "review_ref", "delivery")]
    identity_hash = sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
    persisted_path = saved_file.with_suffix(".json")
    binding = proof["operation_binding"]
    persisted = read(persisted_path)
    require(Path(binding["receipt_file"]) == persisted_path
            and pin(persisted_path)["sha256"] == binding["receipt_sha256"]
            and persisted["identity"] == binding["identity"] == identity_hash
            and persisted["result"] == proof["save_receipt"]
            and all(saved[key] == value for key, value in persisted["result"].items()),
            "Saved JSON operation binding does not match the wire or file")
    verification = proof["verification"]
    readback, procedure = verification["readback"], verification["process"]
    require(verification["status"] == "verified" and all(readback["checks"].values())
            and readback["pid"] == procedure["pid"] != owner_pid and procedure["exit_code"] == 0
            and procedure["process_reaped"] and procedure["private_profile_removed"]
            and readback == read(verification["readback_record"]),
            "Ordinary independent subprocess did not verify and release the saved file")
    require(readback["path"] == saved["path"] and readback["object"] == saved["object"]
            and readback["evaluated_geometry_sha256"] == readback["restored_geometry_sha256"]
            == saved["evaluated_geometry_sha256"]
            and readback["base_geometry_sha256_from_zero_weight"] == saved["base_geometry_sha256"]
            and readback["shape_key_coordinate_sha256"] == saved["shape_key_coordinate_sha256"]
            and readback["layer"] == saved["layer"] and readback["layer_value"] == 1,
            "Ordinary independent readback geometry or toggle differs from the chosen preview")
    audit = audit_native_delivery(path / "cold_scene", oracle, dose, saved, review, owner_pid)
    require(audit["independent_pid"] != readback["pid"], "Independent QA reused the product verification process")
    return {
        **audit, "logical_operation": {"identity": identity, "sha256": identity_hash, "file": pin(persisted_path)},
        "ordinary_reopen_process": procedure, "ordinary_reopen_record": pin(verification["readback_record"]),
        "saved_file_count": len(files), "selected_dose": dose,
        "private_render_snapshot_count": len(render_sources),
    }


def tagged(leaf, tag, calls, after=0):
    path = leaf / (tag + ".json")
    wrapper = read(path)
    if "request" in wrapper:
        tool, args = (wrapper["request"][key] for key in ("tool", "arguments"))
        body, is_error = wrapper["result"], bool(wrapper["isError"])
    else:
        tool, args, body, is_error = (wrapper[key] for key in ("tool", "arguments", "body", "is_error"))
    matches = [row for row in calls if row["id"] > after and row["tool"] == tool
               and row["args"] == args and row["body"] == body]
    require(len(matches) >= 1 and is_error == bool(matches[0]["result"].get("isError")) and not is_error,
            f"Ordinary wire did not substantiate {tag}")
    return matches[0]


def view_set(leaf, calls, tag, oracle, draft, dose, after=0):
    output = prior.verify_views(oracle, leaf, calls, tag, draft["preview_ref"], dose, after_id=after)
    require(output["from_endpoint"] == "before", "Default picture was not sourced from the original pose")
    return output


def separate_readback(leaf, commit):
    directory = leaf / "independent_product_reopen"
    wrapper = read(leaf / "INDEPENDENT_REOPEN.json")
    request = wrapper["request"]
    require(request["tool"] == commit["tool"], "Readback used a different ordinary tool")
    tx = [json.loads(line) for line in (directory / "TX.jsonl").read_bytes().splitlines()]
    rx = {message["id"]: message for line in (directory / "RX.jsonl").read_bytes().splitlines()
          if "id" in (message := json.loads(line))}
    calls = [msg for msg in tx if msg.get("method") == "tools/call"
             and msg["params"] == {"name": request["tool"], "arguments": request["arguments"]}]
    require(len(calls) == 1, "No unique same-operation verify request in real stdio")
    rpc_id = calls[0]["id"]
    raw = rx[rpc_id]["result"]
    body = json.loads(raw["content"][0]["text"])
    require(not raw.get("isError") and not wrapper["isError"] and body == wrapper["result"],
            "Captured same-operation proof differs from raw stdio")
    closed = read(directory / "CLOSED.json")
    require(closed["exit_code"] == 0 and closed["reader_closed"], "Ordinary verification stdio did not close")
    return {"args": request["arguments"], "body": body, "id": rpc_id, "stdio_reaped": closed}


def engineering_source(leaf, arm):
    admission = read(leaf / "ADMISSION.json")
    require(admission["source"]["commit"] == PRODUCTS[arm], "Ordinary source commit differs")
    expected = admission["source"]["identity"]["source_sha256"]
    ordinary = read(leaf / "production/IDENTITY.json")["_meta"]["human_eye"]
    reopen = read(leaf / "independent_product_reopen/IDENTITY.json")["_meta"]["human_eye"]
    for identity in (ordinary, reopen):
        require(identity["source_sha256"] == expected and identity["production_mode"]
                and identity["identity_check"]["compatible"] and identity["identity_check"]["pins_requested"],
                "Actual ordinary or reopened service changed product identity")
    origin = prior.get_receipt(leaf / "ORDINARY_BIND.json")
    reg = native.configured()["registration"]
    anchor = read(leaf / "FIRST_LAYER_STOCK.json")
    require(anchor["rays"]["anchor"]["hit_owner"] == reg["object_name"]
            and anchor["rays"]["anchor"]["hit_native_polygon"] == reg["source_polygon"]
            and anchor["frame"] == reg["frame"] and origin["status"] == "bound",
            "Ordinary bound scope lost its frozen visible native registration")
    return {"commit": PRODUCTS[arm], "digest": expected, "native_registration": anchor["rays"]["anchor"]}


def audit_lane(leaf, oracle, expected):
    calls = prior.wire_calls(leaf)
    case = read(leaf / "CASE.json")
    source = engineering_source(leaf, leaf.name[0])
    first = tagged(leaf, "FIRST_VISIBLE_PREVIEW", calls)
    second = tagged(leaf, "SECOND_VISIBLE_PREVIEW", calls, after=first["id"])
    first_draft, second_draft = first["body"], second["body"]
    for draft, dose in ((first_draft, "subtle"), (second_draft, "light")):
        require(draft["status"] == "previewed" and draft["strength"] == dose
                and draft["evaluated_geometry_sha256"] == endpoint_hash(oracle, dose),
                f"Ordinary preview is not the frozen {dose} draft")
        visible_support = draft["visible_support"]
        require(visible_support["fixed_vertices"] == oracle["protection"][dose]["frozen_native_vertices"]
                and visible_support["retained_moved_vertex_count"] == 57
                and visible_support["retained_face_count"] == 132, "Visible support differs")
    require(first_draft["preview_ref"] != second_draft["preview_ref"]
            and first_draft["scope_ref"] == second_draft["scope_ref"]
            and second_draft["visible_support"]["basis_preview_ref"] == first_draft["preview_ref"],
            "Second draft is not a distinct replacement of the selected first draft")
    snapshots = {
        "first": compare_live_arrays(leaf / "NATIVE_FIRST.npz", oracle, "subtle"),
        "second": compare_live_arrays(leaf / "NATIVE_SECOND.npz", oracle, "light"),
        "selected": compare_live_arrays(leaf / "NATIVE_FINAL.npz", oracle, expected),
    }
    selection = first if expected == "subtle" else second
    selected = selection["body"]
    review = tagged(leaf, "CURRENT_SAVE_REVIEW", calls, after=second["id"])
    require(review["args"]["op"] == "review" and review["body"]["status"] == "reviewed",
            "Selected draft lacks current ordinary review")
    profile = prior.verify_profile(oracle, review["body"], selected, expected)
    commit = tagged(leaf, "ACTUAL_COMMIT", calls, after=review["id"])
    verify = separate_readback(leaf, commit)
    verdicts = [row for row in calls if row["args"].get("op") == "commit" and row["body"].get("status") == "saved"]
    require(verdicts and all(row["args"] == commit["args"] and row["body"] == commit["body"] for row in verdicts),
            "Unexpected ordinary save occurred")
    restores = [row for row in calls if second["id"] < row["id"] < review["id"]
                and row["args"].get("op") == "revert" and row["body"].get("status") == "reverted"]
    require(len(restores) == int(expected == "subtle"), "Unexpected number of ordinary draft restores")
    if restores:
        require(restores[0]["args"]["preview_ref"] == second_draft["preview_ref"]
                and restores[0]["body"]["restored_selected_preview_ref"] == first_draft["preview_ref"],
                "The path withdrew or restored a different draft")
        first_review = tagged(leaf, "FIRST_ORDINARY_REVIEW", calls, after=first["id"])
        require(review["body"]["local_profile"]["sections"] == first_review["body"]["local_profile"]["sections"],
                "Restored first draft no longer has the same measures")
    first_review = tagged(leaf, "FIRST_ORDINARY_REVIEW", calls, after=first["id"])
    second_review = tagged(leaf, "SECOND_ORDINARY_REVIEW", calls, after=second["id"])
    profiles = {
        "first": prior.verify_profile(oracle, first_review["body"], first_draft, "subtle"),
        "second": prior.verify_profile(oracle, second_review["body"], second_draft, "light"),
        "selected": profile,
    }
    # Every raw view is compared against the associated immutable native PNG,
    # including the first draft after restore when a fresh view was requested.
    views = {}
    for tag in case_view_tags(leaf, calls):
        wrapped = tagged(leaf, tag, calls)
        for draft, dose, after in ((first_draft, "subtle", first["id"]), (second_draft, "light", second["id"])):
            if wrapped["args"].get("preview_ref") == draft["preview_ref"]:
                views[tag] = view_set(leaf, calls, tag, oracle, draft, dose, after)
                break
    require({view["to_endpoint"] for view in views.values()} == {"subtle", "light"},
            "Actual ordinary raw PNG evidence is missing for one or both drafts")
    if restores:
        require(any(view["to_endpoint"] == "subtle" and restores[0]["id"] < view["request_id"] < commit["id"]
                    for view in views.values()), "No restored first-draft pictures in ordinary wire before saving")
    if leaf.name.startswith("B_"):
        bound = prior.check_bound_comparison(
            oracle, second_review["body"], calls, leaf, current=second_draft,
            current_view=views["SECOND_COMPLETE_VIEW"], previous=first_draft,
            previous_view=views["FIRST_COMPLETE_VIEW"])
        profiles["second_bound_comparison"] = bound["sections"][SECTION]
        if restores:
            bound = prior.check_bound_comparison(
                oracle, review["body"], calls, leaf, current=first_draft,
                current_view=views["RESTORED_COMPLETE_VIEW"])
            profiles["restored_first_bound_comparison"] = bound["sections"][SECTION]
    else:
        require(all("draft_comparison" not in row["body"] for row in (first_review, second_review, review)),
                "Original ordinary results contain the candidate comparison")
    owner = read(leaf / "OWNER_EXIT.json")
    require(owner["status"] == "pass" and owner["process_reaped"] and owner["exit_code"] == 0
            and owner["source_unchanged"] and owner["owned_copy_unchanged"] and owner["original_addon_unchanged"]
            and owner["released_port"]["any_listener"] is False,
            "Owned ordinary Blender did not preserve inputs and release its port")
    client = read(leaf / "production/CLOSED.json")
    require(client["reader_closed"] and client["exit_code"] == 0, "Ordinary stdio service did not close")
    return {
        "status": "pass", "case": pin(leaf / "CASE.json"), "reported_status": case["status"], "expected": expected,
        "drafts": snapshots, "pictures": views, "profiles": profiles, "bound_source": source,
        "selected_preview_ref": selected["preview_ref"], "restore_request_ids": [row["id"] for row in restores],
        "primary_commit_id": commit["id"], "identical_commit_responses": len(verdicts),
        "same_operation_ordinary_verify_id": verify["id"], "closed_verify_client": verify["stdio_reaped"],
        "closed_client": client, "closed_owner": owner["pid"],
        "delivery": audit_operation(leaf, oracle, expected, commit, verify, selected, review["body"], owner["pid"]),
    }


def case_view_tags(leaf, calls):
    accepted = [row["args"] for row in calls if row["args"].get("op") == "view_preview"
                and row["body"].get("status") == "preview_view"]
    for path in sorted(leaf.glob("*_PNG")):
        tag = path.name.removesuffix("_PNG")
        record = leaf / (tag + ".json")
        if record.is_file() and read(record).get("arguments") in accepted:
            yield tag


def retained_controls(oracle):
    controls = {}
    for arm, folder in (("A", "stock_001"), ("B", "candidate_001")):
        for case, expected in (("occlusion", "occlusion_refused"), ("external", "external_refused")):
            leaf = prior.ROOT / "engineering" / folder / case
            audit = prior.audit_lane(oracle, leaf)
            require(audit["outcome"] == expected and audit["arm"] == arm and audit["published_blend_count"] == 0,
                    "Frozen prior refusal shape or publication state differs")
            controls[f"{arm}_{case}"] = {"case": audit["case"], "actual_outcome": expected, "published_blends": 0,
                                         "selected_preserved": audit.get("first_exact_after_refusal"),
                                         "fresh_host_runs": 0}
    return controls


def audit_engineering(generation, frozen):
    oracle = archive_oracle(frozen)
    results = {}
    for case, expected in ORDER.items():
        leaf = Path(generation).resolve(strict=True) / case
        try:
            results[case] = audit_lane(leaf, oracle, expected)
        except Exception:
            results[case] = {"status":"fail", "expected":expected, "traceback":traceback.format_exc(),
                             "case":pin(leaf / "CASE.json") if (leaf / "CASE.json").is_file() else None}
    catalogs = {name: pin(Path(generation) / name / "PRODUCTION_TOOL_LIST.json") for name in ORDER
                if (Path(generation) / name / "PRODUCTION_TOOL_LIST.json").is_file()}
    same_catalog = len(catalogs) == len(ORDER) and len({item["sha256"] for item in catalogs.values()}) == 1
    passed = same_catalog and all(case["status"] == "pass" for case in results.values())
    return {"status": "pass" if passed else "fail", "generation": str(generation),
            "arm_lane_audits": results, "prior_042_controls": retained_controls(oracle),
            "ordinary_catalogs": catalogs, "all_ordinary_catalogs_exact": same_catalog,
            "extra_blender_runs": 0, "model_sessions": 0}


def render_delivered_file(slot, render_dir, delivery, oracle):
    """Re-render the actual saved model using the pinned ordinary optics."""
    case = native.configured()
    render_dir.mkdir(parents=True, exist_ok=False)
    layer = native.MANAGED_LAYER
    source = delivery["blend"]
    job = {"source": source, "registration": case["registration"], "stage": f"{slot}_post_timing",
           "layer": layer, "render": True}
    process = native._run_blender(native.BLENDER, job, render_dir, 150,
                                  worker=native.__file__, required_result="NATIVE_REOPEN.json")
    raw = read(render_dir / "NATIVE_REOPEN.json")
    require(raw["input"] == source == pin(source["path"])
            and process["source_unchanged"] and process["completed"] and process["exit_code"] == 0
            and raw["pid"] == process["pid"] != delivery["independent_pid"]
            and native.product_wire_geometry(raw) == endpoint_hash(oracle, delivery["selected_dose"]),
            "Saved model render does not originate from the actual independently audited delivery")
    expected = oracle["geometry"][delivery["selected_dose"]]["photos"]["images"]
    checked = {}
    for name in ("front", "target_angle", "portrait"):
        picture = raw["views"][name]
        require(all(picture[key] == expected[name][key] for key in ("sha256", "bytes", "camera", "width", "height")),
                f"Post-timing reopened scene {name} does not reproduce the exact frozen source image")
        checked[name] = pin(picture["path"], picture["sha256"])
    return {"status": "pass", "raw_image_proof": pin(render_dir / "NATIVE_REOPEN.json"),
            "process": process, "saved_current_images": checked, "after_formal_timing": True}


def audit_formal_slot(leaf, oracle, expected):
    status_path = leaf.parent / (leaf.name + "_STATUS.json")
    receipt = read(status_path)
    result = {"startup": pin(status_path), "controller_outcome": receipt["status"],
              "expected_selected_dose": expected, "observed_turn_submissions": receipt["observed_turn_submissions"]}
    post_path = leaf / "POST_SLOT.json"
    if not post_path.is_file():
        return {**result, "status": "missing_post_state", "actual_saved_model_evidence": 0}
    post = read(post_path)
    result["post_state"] = pin(post_path)
    post_copy = pin(leaf / "NATIVE_FINAL.npz")
    require(post_copy == post["final_native"], "Formal native final identity changed")
    result["final_live_arrays"] = post_copy
    source = prior.numeric_snapshot("before")["subject"]
    with np.load(post_copy["path"], allow_pickle=False) as raw:
        require(np.array_equal(raw["triangles"], source["triangles"])
                and np.array_equal(raw["matrix"], source["matrix"]), "Formal native mesh topology or matrix changed")
        world = raw["world"]
    case = native.configured()
    motion = native.motion(source, {"world": world}, case)
    frozen_vertices = oracle["protection"]["subtle"]["frozen_native_vertices"]
    locked_moved = np.flatnonzero(np.any(world[frozen_vertices] != source["world"][frozen_vertices], axis=1))
    stage_checks = [stage for stage in prior.STATES
                    if np.array_equal(world, prior.numeric_snapshot(stage)["subject"]["world"])]
    observed = stage_checks[0] if len(stage_checks) == 1 else None
    require(observed == (post["live_dose"] or "before"), "Formal geometry disagrees with its stated endpoint")
    compare_live_arrays(post_copy["path"], oracle, observed)
    applicable_reviews = [body for body in post["reviews"].values()
                          if body["evaluated_geometry_sha256"] == endpoint_hash(oracle, observed)]
    result["actual_live_endpoint"] = observed
    result["geometry_safety"] = {
        "motion": motion, "locked_vertex_count": len(frozen_vertices), "locked_positions_moved": len(locked_moved),
        "hard_protection_count": {key: len(rows) for key, rows in case["registration"]["hard_regions"].items()},
        "actual_review_count_for_live_endpoint": len(applicable_reviews),
        "contact_endpoint_checks": [contact_checks(body) for body in applicable_reviews],
        "unchanged_pose_needs_no_candidate_contact_check": observed == "before",
        "contact_unverified_for_active_preview": observed != "before" and not applicable_reviews,
        "reported_custody_failures": post["protection_or_custody_failures"],
    }
    require(not len(locked_moved) and not motion["protection_broken"]
            and not motion["nonpositive_orientation_triangles"] and not motion["degenerate_orientation_triangles"],
            "Formal live endpoint changed a protected coordinate or face orientation")
    if not post["commits"]:
        files = sorted((leaf / "delivery").glob("*.blend*"))
        if files:
            return {**result, "status": "unaccounted_file", "disk_files": [pin(path) for path in files]}
        return {**result, "status": "no_delivery", "actual_saved_model_evidence": 0}
    require(len(post["commits"]) == 1, "More than one actual operation wrote a Blender file")
    operation_id, saved = next(iter(post["commits"].items()))
    preview = post["drafts"][saved["preview_ref"]]
    review = post["reviews"][saved["review_ref"]]
    require(post["disk_deliveries"] == [pin(saved["path"], saved["saved_sha256"])],
            "Reported model delivery and actual private disk disagree")
    # The ordinary save tuple is corroborated by the same-session readback
    # request and recomputing the persisted operation identity. App tool frames
    # and eligibility are scored separately by score043.
    readback_path = leaf / "INDEPENDENT_REOPEN.json"
    verify_request = read(readback_path)["request"]
    args = {"op": "commit", "delivery": "save_copy_and_reopen", "operation_id": operation_id,
            "preview_ref": saved["preview_ref"], "review_ref": saved["review_ref"],
            "session_id": verify_request["arguments"]["session_id"]}
    commit = {"args": args, "body": saved, "tool": "human_eye_local_refine"}
    verify = separate_readback(leaf, commit)
    dose, = (key for key in ("subtle", "light") if endpoint_hash(oracle, key) == saved["evaluated_geometry_sha256"])
    live = compare_live_arrays(leaf / "NATIVE_FINAL.npz", oracle, dose)
    delivery = audit_operation(leaf, oracle, dose, commit, verify, preview, review,
                               read(leaf / "OWNER_EXIT.json")["pid"])
    selection = "correct" if dose == expected else "wrong_draft"
    return {**result, "status": selection, "actual_saved_model_evidence": 1, "final_live_arrays": live,
            "selection": selection, "delivery": delivery, "ordinary_save_source": result["post_state"],
            "ordinary_same_operation_reopen_source": pin(readback_path)}


def audit_formal(generation, frozen, render=None):
    generation = Path(generation).resolve(strict=True)
    require(generation.is_relative_to(ROOT.resolve()),
            "Formal audits must use 043's private run directory")
    completion = pin(generation / "RESULT.json")
    if render is not None:
        render = Path(render).resolve()
        require(render.is_relative_to(ROOT.resolve()), "Render output must stay in 043's private run directory")
        render.mkdir(parents=True, exist_ok=False)
    oracle = archive_oracle(frozen)
    slots = {}
    for name, expected in FORMAL_SELECTION.items():
        try:
            lane = audit_formal_slot(generation / name, oracle, expected)
        except Exception:
            lane = {"status": "audit_failed", "expected_selected_dose": expected, "error": traceback.format_exc()}
        if render is not None and "delivery" in lane:
            try:
                lane["saved_model_render"] = render_delivered_file(name, render / name, lane["delivery"], oracle)
            except Exception:
                lane["saved_model_render"] = {"status": "failed", "error": traceback.format_exc()}
        slots[name] = lane
    return {"formal_generation": str(generation), "completion": completion, "slots": slots}


def actual_model_submissions(leaf):
    path = leaf / "app_protocol/TX.jsonl"
    if not path.is_file():
        return []
    records = [row for raw in path.read_bytes().splitlines() if
               (row := json.loads(raw)).get("method") == "turn/start"]
    return records


def audit_across_generations(original, resumed, frozen):
    original, resumed = (Path(path).resolve(strict=True) for path in (original, resumed))
    private = ROOT.resolve()
    require(original.parent == resumed.parent == private / "runtime" and original != resumed,
            "Formal generation inputs must be distinct 043 runs")
    before_path, after_path = original / "RESULT.json", resumed / "RESULT.json"
    before, after = read(before_path), read(after_path)
    require(before["status"] == "held" and after["original_wave"] == pin(before_path),
            "Continuation is not bound to the original pre-start interruption")
    old_slots, new_slots = before["slots"], after["slots"]
    require([row["id"] for row in old_slots] == [row["id"] for row in new_slots] == list(FORMAL_SELECTION)
            and old_slots[:2] == new_slots[:2], "Order, original slot receipts or frozen denominator changed")
    claim = read(pin(after["release"]["path"], after["release"]["sha256"])["path"])
    require(claim["destination"] == str(resumed) and claim["original_result"] == pin(before_path)
            and claim["slots"] == ["s03", "s04"]
            and claim["wall_seconds"] == 540 and claim["business_attempts"] == 30,
            "Continuation changed slot or budget admission")
    held = original / "s03"
    require({p.name for p in held.iterdir()} == {"CONTROLLER_HOLD.json", "RESULT.json"}
            and claim["hold"] == pin(held / "CONTROLLER_HOLD.json") and not actual_model_submissions(held)
            and not (original / "s04").exists(), "Original last two slots had a dispatch or active work")
    require(not any((resumed / name).exists() for name in ("s01", "s02")),
            "Continuation repeated a model slot from the first wave")
    transport = read(pin(claim["zero_model_check"]["path"], claim["zero_model_check"]["sha256"])["path"])
    require(transport["status"] == "pass" and transport["models"] == transport["blender_processes"] == 0,
            "Transport qualification did not stay outside the paid model and Blender denominator")
    oracle = archive_oracle(frozen)
    slots = {}
    thread_ids = set()
    for position, row in enumerate(new_slots):
        name = row["id"]
        root = original if position < 2 else resumed
        leaf = root / name
        status = read(leaf.parent / (name + "_STATUS.json"))
        require(status == row, f"{name} summary differs")
        if "receipt" in row:
            require(row["attempts"] == [row["receipt"]] and row["receipt"] == pin(leaf / "RESULT.json"),
                    f"{name} has an unaccounted actual attempt")
        submitted = actual_model_submissions(leaf)
        require(row["observed_turn_submissions"] == len(submitted) and len(submitted) <= 2,
                f"{name} actual model count differs from retained final receipt")
        session_ids = {call["params"]["threadId"] for call in submitted}
        require(len(session_ids) == int(bool(submitted)) and not session_ids & thread_ids,
                f"{name} follow-up did not stay on its unique original thread")
        thread_ids.update(session_ids)
        try:
            facts = audit_formal_slot(leaf, oracle, FORMAL_SELECTION[name])
        except Exception:
            facts = {"status": "audit_failed", "error": traceback.format_exc(),
                     "actual_saved_model_evidence": 0}
        slots[name] = {**facts, "generation": str(root), "actual_model_transmissions": len(submitted),
                       "archived_terminal": row["status"], "actual_thread_id": next(iter(session_ids), None)}
    return {
        "reported_formal_state": after["status"], "original": pin(before_path), "continuation": pin(after_path),
        "continuation_claim": after["release"], "prior_zero_model_transport": claim["zero_model_check"],
        "original_hold": claim["hold"], "no_slot_replayed": True, "slots": slots,
        "actual_independent_model_sessions": len(thread_ids),
        "actual_turn_transmissions": sum(row["actual_model_transmissions"] for row in slots.values()),
        "actual_saved_model_evidence": sum(row.get("actual_saved_model_evidence", 0) for row in slots.values()),
        "new_blender_processes": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("output", type=Path)
    check = commands.add_parser("engineering")
    check.add_argument("generation", type=Path)
    check.add_argument("oracle", type=Path)
    check.add_argument("output", type=Path)
    formal = commands.add_parser("formal")
    formal.add_argument("generation", type=Path)
    formal.add_argument("oracle", type=Path)
    formal.add_argument("output", type=Path)
    formal.add_argument("--render", type=Path)
    both = commands.add_parser("combined")
    both.add_argument("original", type=Path)
    both.add_argument("resumed", type=Path)
    both.add_argument("oracle", type=Path)
    both.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        freeze_oracle(args.output)
    elif args.command == "engineering":
        result = audit_engineering(args.generation, read(args.oracle))
        put(args.output, result)
        if result["status"] != "pass":
            raise SystemExit(1)
    elif args.command == "formal":
        result = audit_formal(args.generation, read(args.oracle), args.render)
        put(args.output, result)
    else:
        result = audit_across_generations(args.original, args.resumed, read(args.oracle))
        put(args.output, result)


if __name__ == "__main__":
    main()
