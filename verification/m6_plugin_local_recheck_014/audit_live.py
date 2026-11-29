"""Recompute 014 qualification from app/broker wires, source frames and reopened Blender files."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_originals import OUT, body, checked, instance, pin, read, select, wire, write_new
from audit_pixels import SIDES, exact_crops, rgba, surface_from_reopen, visible_region


def raw(stage, owner):
    base = Path(stage["owned_call"]).resolve(strict=True)
    assert base.parent == owner / "business" and int(base.name) == stage["index"]
    request = read(base / "MCP_REQUEST.json")
    result, packet = wire(owner, request)
    public = body(result)
    meta = read(checked(stage["reply"]))
    assert meta["result"] == public and meta["request_id"] == request["id"] and meta["is_error"] == result["isError"]
    app = read(checked(stage["app"]))
    assert app["arguments"] == request["params"]["arguments"] and app["name"] == request["params"]["name"]
    assert app["business_index"] == stage["index"] and app["reply"] == result
    assert app["begin_ns"] <= packet["native_received_ns"] <= packet["native_reply_ns"] <= app["end_ns"]
    return public, result["content"], request


def named(result, label):
    return select(result["stages"], lambda row: row["label"] == label)


def frozen_target(result, case):
    target = case["broker_request"]
    frozen = result["input"]
    checkmeta = frozen["historical"][-1]["request"]
    assert checked(checkmeta) == checked(target)
    idx = len(frozen["historical"])
    stage = select(result["stages"], lambda row: row["label"] == "archived_prefix" and row["index"] == idx)
    return stage


def no_side_effects(owner, edited):
    proposals = list(owner.glob("business/*/contour/PROPOSAL.json"))
    commits = list(owner.glob("business/*/edit/result.blend"))
    stages = list(owner.glob("business/*/local_recheck/BLENDER_RESULT.json"))
    assert len(proposals) == int(edited) and len(commits) == int(edited)
    if edited:
        commit = read(owner / "COMMITTED.json")
        assert checked(commit["saved"]) == commits[0]
    return {"proposal_jobs": len(proposals), "edit_write_jobs": len(commits),
            "live_recheck_jobs": len(stages), "normal_trace_count": len(list(owner.glob("business/*/contour/LOCAL_NORMAL.json")))}


def source_frames(item):
    return {key: rgba(checked(value)) for key, value in item.items()}


def require_full_delivery(result, owner, live_pid, frozen, edited):
    stage = named(result, "independent_delivery")
    public, content, request = raw(stage, owner)
    assert request["params"]["name"] == "blender_deliver" and request["params"]["arguments"] == {}
    archive = read(checked(result["delivery"]))
    assert public == archive["public"] and public["status"] == "delivery_complete"
    assert public["edited"] is edited and public["images_in_order"] == ["before", "after"] and public["independently_reopened"]
    assert public["saved_sha256"] == archive["saved"]["sha256"] == archive["readback"]["input"]["sha256"]
    assert checked(archive["saved"]) == checked(archive["readback"]["input"])
    after, process = surface_from_reopen(archive["readback"], live_pid)
    assert after.digest == public["geometry_sha256"] == frozen["geometry_digest"]
    with np.load(checked(frozen["geometry"]), allow_pickle=False) as old:
        assert all(np.array_equal(array, old[key]) for key, array in after.arrays.items())
    encoded = [b64decode(block["data"], validate=True) for block in content if block["type"] == "image"]
    assert len(encoded) == 2
    from io import BytesIO
    for image, archived in zip(encoded, archive["images"], strict=True):
        assert np.array_equal(rgba(BytesIO(image)), rgba(checked(archived)))
    assert archive["images"][1] == archive["readback"]["front"]
    return archive, after, process


def check_stamp(facts, initial, camera):
    assert facts["camera"] == camera and facts["scene"] == initial.scene
    assert facts["epoch"] and facts["revision"] >= 0
    editable = select(facts["objects"], lambda row: row[0] == initial.body)
    assert editable[2] is True and editable[3:] == [False, False]
    return editable[1]


def pixel_checks_normal(owner, result, stage, first, initial, archive):
    response, content, request = raw(stage, owner)
    assert request["params"]["arguments"] == {"evidence_ref": first["evidence_ref"], "include_images": True}
    assert response["status"] == "no_change" and response["evidence_ref"] == first["evidence_ref"]
    assert response["evidence_context"] == "snapshot_at_the_recorded_version"
    assert response["version"]["scope"] == "initial_scene_snapshot" and not response["focus"]
    assert response["version"]["reference_sha256"] == result["input"]["reference"]["sha256"]
    assert response["version"]["input_blend_sha256"] == result["owned_input"]["sha256"]
    repeat_body, repeat_content, _ = raw(named(result, "repeat_same_ref"), owner)
    assert response == repeat_body and content == repeat_content
    contour_source, = list(owner.glob("business/*/contour/BLENDER_RESULT.json"))
    trace_path = contour_source.with_name("LOCAL_NORMAL.json")
    native = read(trace_path)
    assert native["source_sha256"] == initial.digest and native["extra_source_expansions"] == 0
    assert native["extra_scene_rays"] == 0 and native["extra_witness_bvh_builds"] == 1
    contour = read(contour_source)
    assert contour["source_sha256"] == initial.digest and contour["mesh"] == initial.body
    assert contour["source_uid"] == check_stamp(read(contour_source.with_name("LOCAL_STATE.json")), initial, initial.camera)
    assert contour["owned_blender_pid"] == result["owned"]["actual"]["pid"]
    render_sources = [pin(path) for path in owner.glob("business/*/*/CURRENT.png")]
    wanted = {crop["source_image_sha256"] for crop in response["crops"] if crop["role"] == "current"}
    assert len(wanted) == 1
    matches = [item for item in render_sources if item["sha256"] in wanted]
    assert matches and all(render["bytes"] == matches[0]["bytes"] for render in matches)
    initial_render = matches[-1]
    rendered = read(Path(initial_render["path"]).with_name("LOCAL_STATE.json"))
    initial_stamp = read(contour_source.with_name("LOCAL_STATE.json"))
    assert rendered == initial_stamp
    frames = {"reference": result["input"]["reference"], "current": initial_render}
    planes = source_frames(frames)
    assert [region["summary"]["side"] for region in response["local_regions"]] == list(SIDES)
    verified = []
    for region in response["local_regions"]:
        side = region["summary"]["side"]
        assert region["requested_row_indices"] == native["sides"][side]["requested_rows"]
        assert len(region["requested_row_indices"]) == first["visibility"][side]["attempted_rows"]
        verified.append(visible_region(region, native["sides"][side]["rows"], planes, initial))
    return {"regions": verified, "crops": exact_crops(content, response, frames), "native_trace": pin(trace_path),
            "same_minted_ref_full_replay": True, "initial_summary_retained": True}


def bound_version(response, result, seed, commit, current, after, native):
    version = response["version"]
    assert version["scope"] == "confirmed_live_local_and_independent_saved_copy"
    assert version["before_evidence_ref"] == seed["evidence_ref"]
    assert response["evidence_ref"] != seed["evidence_ref"]
    assert version["reference_sha256"] == result["input"]["reference"]["sha256"]
    assert version["live_scene"]["input_blend_sha256"] == result["owned_input"]["sha256"]
    assert version["live_scene"]["source_sha256"] == current["source_sha256"] == after.digest
    assert version["saved_copy"]["source_sha256"] == after.digest
    assert version["saved_copy"]["blend_sha256"] == commit["saved"]["sha256"]
    assert version["saved_copy"]["front_sha256"] == commit["readback"]["front"]["sha256"]
    assert commit["public"]["before_sha256"] == seed["source"]["source_sha256"]
    assert commit["readback"]["exact_digest"] == commit["public"]["after_sha256"] == after.digest
    assert result["owned_input"]["sha256"] != version["saved_copy"]["blend_sha256"]
    assert version["live_scene"]["source_uid"] == check_stamp(current["stamp"], after, after.camera)
    post_state = Path(commit["job"]) / "LOCAL_STATE.json"
    assert current["stamp"] == read(post_state)
    assert native["frames"]["after"] == commit["readback"]["front"]
    return version


def pixel_checks_post(owner, result, stage, seed, initial, after, archive, case):
    response, packet, request = raw(stage, owner)
    assert request["params"]["name"] == "find_reference_contour" and request["params"]["arguments"] == {}
    assert response["status"] == "current_recheck" and not response.get("proposal")
    assert [block["type"] for block in packet] == ["text"]
    directory = Path(stage["owned_call"])
    source_path = directory / "local_recheck/BLENDER_RESULT.json"
    proof_path = directory / "LOCAL_RECHECK.json"
    current, native = read(source_path), read(proof_path)
    assert current["owned_blender_pid"] == result["owned"]["actual"]["pid"] and native["brief"] == response
    assert native["extra_render"] is False and native["live_extra_source_expansions"] == 1
    assert native["decoded_frames"] == 3 and current["status"] == "observed"
    commit = read(checked(result["commit"]))
    assert commit["saved"] == archive["saved"] and commit["readback"] == archive["readback"]
    version = bound_version(response, result, seed, commit, current, after, native)
    details = named(result, "latest_local_reference")
    observed, content, request = raw(details, owner)
    assert request["params"]["arguments"] == {"evidence_ref": response["evidence_ref"], "include_images": True}
    assert observed["status"] == "local_recheck_evidence" and not observed.get("proposal")
    assert observed["recheck"] == response["recheck"] and observed["version"] == version
    assert observed["evidence_context"] == "snapshot_at_the_recorded_version"
    assert observed["camera"] == current["view"] == native["camera"]
    region, = observed["local_regions"]
    assert region == native["region"] and region["summary"]["window"] == seed["focus"]["window"]
    assert region["summary"]["side"] == seed["focus"]["side"]
    assert region["requested_row_indices"] == list(range(region["summary"]["window"][1], region["summary"]["window"][3]))
    frames = {"reference": result["input"]["reference"], "before": native["frames"]["before"],
              "after": commit["readback"]["front"]}
    assert frames["reference"]["sha256"] == native["frames"]["reference"]["sha256"]
    assert checked(native["frames"]["reference"]) == owner / "images/reference.png"
    checked(frames["before"])
    before_path = Path(frames["before"]["path"]).resolve(strict=True)
    assert before_path.is_relative_to(owner / "business") and before_path.name == "CURRENT.png"
    before_stamp = read(before_path.with_name("LOCAL_STATE.json"))
    assert check_stamp(before_stamp, initial, initial.camera) == seed["source"]["source_uid"]
    initial_contour, = list(owner.glob("business/*/contour/LOCAL_STATE.json"))
    assert before_stamp == read(initial_contour)
    shift = None
    old_stage = named(result, "initial_ref_after_confirmed_edit")
    old, old_content, request = raw(old_stage, owner)
    assert request["params"]["arguments"]["evidence_ref"] == seed["evidence_ref"]
    if not old_stage["error"]:
        assert old["version"]["scope"] == "initial_scene_snapshot" and old["evidence_context"] == "snapshot_at_the_recorded_version"
        assert old["source"]["source_sha256"] == initial.digest and old["evidence_ref"] == seed["evidence_ref"]
    if result.get("live_camera_shift_control"):
        unknown, blocked, request = raw(named(result, "shifted_camera_unqualified_current"), owner)
        assert request["params"]["arguments"] == {} and unknown["status"] == "unknown"
        assert not unknown.get("evidence_ref") and not unknown.get("proposal") and len(blocked) == 1
        verify_state = Path(named(result, "shifted_camera_unqualified_current")["owned_call"]) / "local_state/BLENDER_RESULT.json"
        changed = read(verify_state)
        assert changed["stamp"]["camera"]["matrix_world"] != after.camera["matrix_world"]
        assert changed["stamp"]["camera"]["resolution"] == after.camera["resolution"]
        assert changed["owned_blender_pid"] == current["owned_blender_pid"]
        references = []
        for label, baseline, original in (("edited", observed, content), ("initial", old, old_content)):
            historical, archived_content, _ = raw(named(result, "shifted_camera_explicit_"+label), owner)
            assert historical == baseline and archived_content == original
            assert historical["evidence_context"] == "snapshot_at_the_recorded_version"
            references.append(label)
        shift = {"control": "actual owned live camera position changed", "rechecked_current": unknown,
                 "closed_over_same_evidence_references": references, "changed_native_stamp": pin(verify_state)}
    planes = source_frames(frames)
    region_check = visible_region(region, current["rows"], planes, after)
    return {"regions": [region_check], "crops": exact_crops(content, observed, frames),
            "same_before_window": True, "version": version, "camera_change_control": shift,
            "live_source_witness_archive": pin(source_path), "registered_pixels_archive": pin(proof_path),
            "explicit_initial_ref_preserved": True}


def independently_verify(case, a_ref, b_ref):
    controls = [read(checked(ref)) for ref in (a_ref, b_ref)]
    a, b = controls
    assert all(row["status"] == "pass" and row["model_submissions"] == 0 for row in controls)
    assert read(checked(a["catalog"])) == read(checked(b["catalog"]))
    assert a["input"]["fixture_id"] == b["input"]["fixture_id"] == case["fixture"]
    assert a["input"]["asset"]["sha256"] == b["input"]["asset"]["sha256"]
    historical_attempt = read(checked(case["attempt"]))
    assert b["input"]["asset"]["sha256"] == historical_attempt["owned_input"]["sha256"]
    assert b["input"]["reference"]["sha256"] == historical_attempt["reference"]["sha256"]
    assert b["input"]["camera"] == a["input"]["camera"]
    for row in controls:
        assert row["gui_close"]["process_reaped"] and not row["gui_close"]["released_port"]["any_listener"]
        assert row["gui_close"]["source_unchanged"] and row["gui_close"]["owned_copy_unchanged"]
        assert row["app_close"]["exit_code"] == 0 and not row["app_close"]["pids"] and row["app_close"]["readers_joined"]
    old = case["independently_reopened_initial_fixture"]
    initial, initial_proc = surface_from_reopen(read(checked(old["NATIVE_RESULT.json"])), b["owned"]["actual"]["pid"])
    assert initial.camera == a["input"]["camera"]
    frozen = case["independently_reopened_result"]
    edited = case["stage"] == "post_apply_empty_query"
    owners = [instance(checked(ref).parent / "server") for ref in (a_ref, b_ref)]
    initial_replies = []
    historical_actual, _, request = raw(frozen_target(a, case), owners[0])
    assert historical_actual == case["prior_behavior"]
    historical_args = request["params"]["arguments"]
    if edited:
        assert historical_args == {}
    else:
        assert set(historical_args) == {"evidence_ref", "include_images"} and historical_args["include_images"] is True
    deliveries, reopened, process = [], [], []
    for row, owner in zip(controls, owners, strict=True):
        stage = select((s for s in row["stages"] if s["label"] == "archived_prefix"),
                       lambda s: s["status"] in ("local_deviation", "no_change") and
                       read(Path(s["owned_call"]) / "MCP_REQUEST.json")["params"]["arguments"] == {})
        first, _, request = raw(stage, owner)
        assert request["params"]["name"] == "find_reference_contour" and first == row["initial"]
        initial_replies.append(first)
        assert first["source"]["source_sha256"] == initial.digest
        assert first["source"]["mesh"] == initial.body
        delivery, after, worker = require_full_delivery(row, owner, row["owned"]["actual"]["pid"], frozen, edited)
        deliveries.append(delivery)
        reopened.append(after)
        process.append(worker)
    first_a, first_b = initial_replies
    equal = ["status", "reason", "focus", "contact", "visibility", "ranked_candidate_regions", "candidate_count"]
    assert all(first_a.get(key) == first_b.get(key) for key in equal)
    assert all(after.camera == initial.camera for after in reopened)
    differences = np.flatnonzero(np.any(reopened[1].arrays["local"] != initial.arrays["local"], axis=1)).tolist()
    topology = ("triangles", "polygon_ids", "loops", "polys", "edges")
    assert all(np.array_equal(initial.arrays[key], reopened[1].arrays[key]) for key in topology)
    if edited:
        proposals = [read(next(owner.glob("business/*/contour/PROPOSAL.json"))) for owner in owners]
        expected = select((read(path) for path in Path(case["initial_observation"]["path"]).parent.glob("PROPOSAL.json")),
                          lambda obj: obj["source_sha256"] == initial.digest)
        assert all(p["ids"] == differences == expected["ids"] for p in proposals)
        assert all(p["positions_local"] == expected["positions_local"] for p in proposals)
        assert all(p["source_sha256"] == initial.digest for p in proposals)
        assert first_b["contact"]["chosen_new_contacts"] == 0 and first_b["contact"]["full_new_contacts"] == 0
        for owner in owners:
            commit = read(owner / "COMMITTED.json")
            assert commit["public"]["native_vertices_changed"] == len(differences)
            assert not commit["public"]["retessellated_triangles"]
        verified = pixel_checks_post(owners[1], b, frozen_target(b, case), first_b, initial, reopened[1], deliveries[1], case)
    else:
        assert not differences and first_b["status"] == "no_change"
        verified = pixel_checks_normal(owners[1], b, frozen_target(b, case), first_b, initial, deliveries[1])
    return {"status": "pass", "slot": case["slot"], "fixture": case["fixture"], "A": a_ref, "B": b_ref,
            "A_original_error": historical_actual, "initial_native_sha256": initial.digest,
            "reopened_native_sha256": reopened[1].digest, "source_topology_unchanged": True,
            "unchanged_non_proposal_vertex_rows": len(initial.world)-len(differences),
            "same_proposal_as_original": edited, "changed_vertex_ids": differences,
            "initial_readback_worker": initial_proc, "A_reopen_worker": process[0], "B_reopen_worker": process[1],
            "A_common_delivery_passed": True, "B_common_delivery_passed": True,
            "B_native_work_counts": no_side_effects(owners[1], edited), **verified}


def audit_occlusion(receipt):
    result = read(checked(receipt))
    owner = instance(checked(receipt).parent / "server")
    stage = named(result, "actual_occlusion")
    response, payload, request = raw(stage, owner)
    assert result["status"] == "pass" and request["params"]["arguments"] == {}
    assert response["status"] == "unknown" and "occluded" in response["reason"]
    assert not response.get("proposal") and len(payload) == 1
    proof, = list(owner.glob("business/*/contour/BLENDER_RESULT.json"))
    native = read(proof)
    assert native["owned_blender_pid"] == result["owned"]["actual"]["pid"]
    assert native["status"] == "unknown" and native["reason"] == response["reason"]
    unavailable = {side: native["metrics"][side]["other_or_missing_rows"] for side in SIDES}
    assert any(unavailable.values()) and not (owner / "COMMITTED.json").exists()
    return {"status": "pass", "receipt": receipt, "native": pin(proof),
            "unavailable_native_rows": unavailable, "unknown_result": response["reason"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals", type=Path, default=OUT)
    parser.add_argument("--readiness", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter_ns()
    readiness = read(args.readiness)
    cases = read(args.originals)
    assert cases["status"] == "pass" and len(cases["cases"]) == 4 and readiness["model_submissions"] == 0
    outcomes = []
    for case in cases["cases"]:
        receipt = readiness["recipes"].get(case["slot"])
        if not receipt or set(receipt) != {"A", "B"}:
            outcomes.append({"status": "not_run", "slot": case["slot"], "reason": "both_receipts_are_required"})
            continue
        try:
            row = independently_verify(case, receipt["A"], receipt["B"])
        except Exception:
            row = {"status": "fail", "slot": case["slot"], "receipts": receipt, "error": traceback.format_exc()}
        outcomes.append(row)
        print(row["slot"], row["status"], row.get("error", ""), flush=True)
    occlusion = readiness["recipes"].get("occlusion", {}).get("B")
    try:
        blocked = audit_occlusion(occlusion) if occlusion else {"status": "not_run"}
    except Exception:
        blocked = {"status": "fail", "receipt": occlusion, "error": traceback.format_exc()}
    passed = sum(row["status"] == "pass" for row in outcomes)
    crop_results = [crop for row in outcomes for crop in row.get("crops", ())]
    camera_controls = [row["camera_change_control"] for row in outcomes if row.get("camera_change_control")]
    status = ("pass" if readiness["status"] == "pass" and passed == 4 and blocked["status"] == "pass"
              and len(camera_controls) == 1 and len(crop_results) == 14 else "fail")
    write_new(args.output, {"status": status, "source": pin(__file__), "pixel_source": pin(Path(__file__).with_name("audit_pixels.py")),
                           "preflight": pin(args.readiness), "originals": pin(args.originals), "rows": outcomes,
                           "occlusion": blocked, "counts": {"passed": passed, "required": 4, "crops": len(crop_results),
                               "camera_controls": len(camera_controls),
                               "rgba_values": sum(crop["rgba_values_compared"] for crop in crop_results)},
                           "wall_ns": perf_counter_ns()-started})
    print(pin(args.output))


if __name__ == "__main__":
    main()
