"""Auditable directional read-only qualification over the actual 015 App Server host."""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit_direction import remove_direction, verify_focused
from audit_primitives import (ROOT, alpha_digest, body, check_inputs, checked, independent_surface, insist_png_window,
                              instance, native_clock, native_observation_base, normalise_session, observed_call,
                              outline_at, pin, read, rgba, signed_relation, write_new)
from audit_pixels import visible_region

CALL = "find_reference_contour"
CASES = ("p01", "p02", "p03", "p04", "normal", "occlusion")
REVERSED = ("p03", "p04")
RECESS = "single_front_view_does_not_support_recess_reconstruction"
EXPECTED = (("image_left", "image_left", "image_right", "outward"),
            ("image_right", "image_right", "image_left", "outward"),
            ("image_right", "image_left", "image_right", "inward"),
            ("image_left", "image_right", "image_left", "inward"))


def load_render(job, available, image_sha=None):
    h = [pin(path) for path in available]
    matches = h if image_sha is None else [img for img in h if img["sha256"] == image_sha]
    assert matches, [job.as_posix(), image_sha, h]
    same_source = [img for img in matches if read(Path(img["path"]).with_name("LOCAL_STATE.json")) ==
                   read(job.with_name("LOCAL_STATE.json"))]
    assert same_source, [job.as_posix(), len(matches)]
    return same_source[-1]


def delivery(body, images, ref_path, current):
    count = 0
    if body.get("crops"):
        for crop, raw in zip(body["crops"], images, strict=True):
            f = {"reference": ref_path, "current": current}[crop["role"]]
            assert crop["source_image_sha256"] == f["sha256"]
            count += insist_png_window(raw, rgba(checked(f)), crop["registered_pixel_window"])
        assert [crop["role"] for crop in body["crops"]] == ["reference", "current"] * (len(images)//2)
        assert [crop["side"] for crop in body["crops"]][::2] == (
            ["image_left", "image_right"] if body["status"] == "no_change" else [body["focus"]["side"]])
    else:
        assert not images
    return count


def qualify_control(case, initial, detail, native, clock, direction_file):
    assert not direction_file.exists() and not (initial.get("focus") or {}).get("horizontal_comparison")
    if case == "normal":
        assert initial["status"] == detail["status"] == "no_change" and not detail.get("focus")
        coverage = [row["summary"] for row in detail["local_regions"]]
        assert len(coverage) == 2 and all(s["max_abs_difference_px"] == 0 for s in coverage)
        assert all(s["requested_rows"] == s["matching_rows"] == 24 for s in coverage)
        return {"status": "unchanged_normal", "same_registered_rows": coverage}
    assert initial["status"] == "unknown" and "occluded" in initial["reason"]
    assert detail["status"] == "unknown" and detail["reason"] == initial["reason"]
    assert not initial.get("proposal") and not detail.get("crops")
    blocked = {name: native["metrics"][name]["other_or_missing_rows"] for name in ("image_left", "image_right")}
    assert any(blocked.values())
    assert clock["counts"].get("render", 0) + clock["counts"].get("local_render", 0) == 0
    return {"status": "unchanged_occlusion_unknown", "unbound_or_occluded_rows": blocked}


def closed_write_gate(receipt):
    result = read(checked(receipt))
    assert result["status"] == "pass" and result["returncode"] == 0 and result["denied_forced_names"] == ["blender_apply", "blender_deliver"]
    requests = [json.loads(line) for line in checked(result["actual_tx"]).read_bytes().splitlines()]
    replies = {item["id"]: item["result"] for item in (
        json.loads(line) for line in checked(result["actual_rx"]).read_bytes().splitlines())}
    calls = [request for request in requests if request["method"] == "tools/call"]
    assert [request["params"]["name"] for request in calls] == result["denied_forced_names"]
    for call in calls:
        reply = replies[call["id"]]
        assert reply["isError"] and body(reply) == {"status": "error", "reason": "read_only_blend_write_denied"}
    scope_folder = checked(result["scope"]).parent
    assert read(checked(result["scope"]))["mode"] == "read_only"
    assert not list(scope_folder.glob("business/*/*/CLOCK.json")) and not list(scope_folder.rglob("*.blend"))
    return {"receipt": receipt, "blocked_tool_names": result["denied_forced_names"], "exchange_wall_ns": result["elapsed_ns"]}


def verify_shared_numeric(qualification, stages, reference, current):
    _, reference_images, _ = stages["shared_reference"]
    _, current_images, _ = stages["shared_render"]
    measured, images, packet = stages["shared_rgba_numeric"]
    assert measured["status"] == "completed" and not measured["error"] and not images
    ref_png, = reference_images
    cur_png, = current_images
    inputs = {"reference": rgba(BytesIO(ref_png)), "current": rgba(BytesIO(cur_png))}
    assert np.array_equal(inputs["reference"], rgba(checked(reference)))
    assert np.array_equal(inputs["current"], rgba(checked(current)))
    stdout = json.loads(measured["stdout"])
    detail_path = checked(packet["result_meta"]).parent / "executor/COMPLETE_RESULT.json"
    packets = read(detail_path)["image_pixel_reads"]
    for role, raw in (("reference", ref_png), ("current", cur_png)):
        array = inputs[role]
        record = stdout["pixels"][role]
        assert record["rgb_agreement"] and record["rgb_read_only"] and record["rgba_read_only"]
        assert record["sums"] == array.sum(axis=(0, 1)).tolist()
        fingerprints = {item["mode"]: item["decoded_sha256"] for item in packets
                        if item["role"] == role and item["sha256"] == sha256(raw).hexdigest()}
        assert fingerprints == {"RGB": sha256(array[..., :3].tobytes()).hexdigest(),
                                "RGBA": sha256(array.tobytes()).hexdigest()}
    capture = checked(packet["result_meta"]).parent / "capture/MESH.npz"
    with np.load(capture, allow_pickle=False) as mesh:
        vs, fs, ids = (mesh[key] for key in ("vertices", "faces", "source_ids"))
        assert stdout["geometry"] == {"vertex_count": len(vs), "triangle_count": len(fs),
             "edge_rows": fs[[0, -1]].tolist(), "selected_vertices": vs[[0, -1]].tolist(),
             "source_ids": ids[[0, -1]].tolist()}
    return {"raw_capture": pin(capture), "executor_receipt": pin(detail_path),
            "read_only_source_values": stdout["geometry"], "unchanged_live_pixels": True,
            "existing_transport_check": qualification}


def qualify_arm(case, arm, leaf_pin, fixture, material, public_camera):
    leaf_path = checked(leaf_pin)
    leaf = read(leaf_path)
    assert leaf["status"] == "pass"
    owner = instance(leaf_path.parent / "server")
    surface, independent_pid = independent_surface(material, fixture["blend"], public_camera, material["current"])
    assert independent_pid != leaf["owner_pid"]
    shared_reference = check_inputs(leaf, owner, surface, fixture, public_camera)
    reference_frame = rgba(checked(shared_reference))
    model_independent = leaf["stages"] + leaf.get("numeric_control", {}).get("calls", [])
    stages = {stage["label"]: observed_call(owner, stage) for stage in model_independent}
    assert {"initial", "detail"}.issubset(stages)
    initial, i_images, i_raw = stages["initial"]
    detail, d_images, d_raw = stages["detail"]
    assert not i_images and i_raw["tool"] == d_raw["tool"] == CALL and i_raw["arguments"] == {}
    assert d_raw["arguments"] == {"evidence_ref": initial["evidence_ref"],
                                  "include_images": case not in ("occlusion", *REVERSED)}
    assert initial["source"]["source_sha256"] == surface.digest and initial["source"]["mesh"] == surface.body
    assert initial["source"]["reference_alpha_sha256"] == alpha_digest(reference_frame)
    assert not initial.get("proposal")
    if detail.get("version"):
        assert detail["version"]["scope"] == "initial_scene_snapshot"
        assert detail["evidence_context"] == "snapshot_at_the_recorded_version"
        assert detail["evidence_ref"] == initial["evidence_ref"]
        assert detail["version"]["reference_sha256"] == shared_reference["sha256"]
        assert detail["version"]["input_blend_sha256"] == leaf["owned"]["sha256"]
    clock = native_clock(owner, leaf["owner_pid"], shared_reference, surface)
    native_path, = list(owner.glob("business/*/contour/BLENDER_RESULT.json"))
    native = read(native_path)
    assert native["source_uid"] == initial["source"]["source_uid"]
    assert native["metrics"]["view"]["camera_world"] == public_camera["matrix_world"]
    direction_path = native_path.with_name("DIRECTION.json")
    image_sha = next((crop["source_image_sha256"] for crop in detail.get("crops", []) if crop["role"] == "current"), None)
    captured = None
    crop_values = 0
    if d_images:
        assert image_sha is not None
        captured = load_render(native_path, owner.glob("business/*/*/CURRENT.png"), image_sha)
        crop_values = delivery(detail, d_images, shared_reference, captured)
    if case in CASES[:4]:
        assert initial["status"] == detail["status"] and direction_path.is_file()
        measurement = read(direction_path)
        assert all(measurement[f"extra_{k}"] == 0 for k in ("scene_reads", "geometry_expansions", "renders"))
        direction = measurement["measurement"]
        if case in REVERSED:
            assert initial["status"] == "unknown" and initial["reason"] == detail["reason"] == native["reason"] == RECESS
            assert not captured and not d_images and not initial.get("focus") and not detail.get("focus")
            focus = measurement["verified_outer_edge"]
            ranked = [frame["ranked_candidate_regions"][0] for frame in (initial, detail)]
            if arm == "B":
                assert all(item["horizontal_comparison"] == direction and "correction_sign" not in item for item in ranked)
            else:
                assert all(item["correction_sign"] == native["top_candidates"][0]["correction_sign"]
                           and "horizontal_comparison" not in item for item in ranked)
            current_for_measurement = material["current"]
        else:
            assert initial["status"] == "local_deviation" and captured and len(d_images) == 2
            focus = native["focus"]
            assert focus == measurement["verified_outer_edge"]
            assert initial["focus"]["side"] == detail["focus"]["side"] == focus["side"]
            if arm == "B":
                assert initial["focus"]["horizontal_comparison"] == detail["focus"]["horizontal_comparison"] == direction
            else:
                assert initial["focus"]["direction"] == detail["focus"]["direction"] == focus["direction"]
                assert "horizontal_comparison" not in initial["focus"] and "horizontal_comparison" not in detail["focus"]
            current_for_measurement = captured
        signed = verify_focused(surface, {**native, "focus": focus}, direction,
                                rgba(checked(current_for_measurement)), reference_frame)
        assert signed["status"] == "observed" and len(signed["representative"]) == 1
        support = {"computation": signed, "direction_receipt": pin(direction_path),
                   "current_used_for_independent_measurement": current_for_measurement,
                   "native_direction_local_ns": measurement["prepare_ns"]}
    else:
        support = qualify_control(case, initial, detail, native, clock, direction_path)
        if case == "normal":
            measured = read(native_path.with_name("LOCAL_NORMAL.json"))
            assert measured["source_sha256"] == surface.digest
            frames = {"reference": reference_frame, "current": rgba(checked(captured))}
            support["independent_witness_rows"] = [
                visible_region(region, measured["sides"][region["summary"]["side"]]["rows"], frames, surface)
                for region in detail["local_regions"]]
            support["forced_write_denial"] = closed_write_gate(leaf["forced_write_denial"])
    if case == "p01":
        support["whole_scene_and_native_read_only"] = verify_shared_numeric(
            leaf["numeric_control"], stages, shared_reference, captured)
    format_paths = sorted(owner.glob("business/*/DIRECTION_FORMAT.json"))
    if arm == "A":
        assert not format_paths
    else:
        assert len(format_paths) == sum(rec["tool"] == CALL for _, _, rec in stages.values())
    readback = {
        "receipt": leaf_pin, "independent_input": material["current_reopen"],
        "native_observation": pin(native_path), "actual_live_frame": captured, "support": support,
        "terminal": {**{key: leaf["gui_close"][key] for key in ("status", "pid", "source_unchanged", "owned_copy_unchanged", "process_reaped")},
                     "read_only_exit_code": leaf["gui_close"]["exit_code"]},
        "calls": {name: record for name, (_, _, record) in stages.items()},
        "added_formatter_ns": sum(read(path)["format_ns"] for path in format_paths),
        "format_receipts": [pin(path) for path in format_paths], "native_accounting": clock,
        "crop_RGBA_values_verified": crop_values, "whole_preflight_wall_ns": leaf["end_ns"] - leaf["began_ns"],
    }
    return surface, native_observation_base(native), stages, readback


def adjusted_arguments(value, initial):
    return {key: (value[key] == initial["evidence_ref"] if key == "evidence_ref" else value[key]) for key in value}


def pair(case, bindings, fixture, private, camera):
    assessments = {arm: qualify_arm(case, arm, bindings[arm], fixture, private, camera) for arm in "AB"}
    sA, nA, callsA, reportA = assessments["A"]
    sB, nB, callsB, reportB = assessments["B"]
    assert sA.digest == sB.digest and set(callsA) == set(callsB)
    assert nA == nB, "native observation changed"
    leaf_a, leaf_b = [read(checked(bindings[arm])) for arm in "AB"]
    assert read(checked(leaf_a["catalog"])) == read(checked(leaf_b["catalog"]))
    assert set(read(checked(leaf_a["catalog"]))) == {"blender_scene", "blender_reference", "blender_compute", CALL}
    service_a = reportA["native_accounting"]
    service_b = reportB["native_accounting"]
    assert [item["action"] for item in service_a["operations"]] == [item["action"] for item in service_b["operations"]]
    png_a, png_b = reportA["actual_live_frame"], reportB["actual_live_frame"]
    assert bool(png_a) == bool(png_b)
    if png_a:
        assert np.array_equal(rgba(checked(png_a)), rgba(checked(png_b)))
    call_rows = {}
    for label, (prior, before_images, before) in callsA.items():
        candidate, after_images, after = callsB[label]
        assert before["tool"] == after["tool"] and before["error"] == after["error"]
        assert adjusted_arguments(before["arguments"], callsA["initial"][0]) == adjusted_arguments(after["arguments"], callsB["initial"][0])
        assert before_images == after_images
        if before["tool"] == CALL:
            candidate = remove_direction(prior, candidate)
        if prior.get("crops"):
            for old, new in zip(prior["crops"], candidate["crops"], strict=True):
                if old["role"] == new["role"] == "current":
                    assert old["source_image_sha256"] == png_a["sha256"] and new["source_image_sha256"] == png_b["sha256"]
                    new["source_image_sha256"] = old["source_image_sha256"]
        assert normalise_session(prior) == normalise_session(candidate), f"unrelated payload changed: {label}"
        call_rows[label] = {
            "tool": before["tool"], "same_every_non_direction_value": True, "same_encoded_images": True,
            "first_text_bytes": {"A": before["text_bytes"], "B": after["text_bytes"],
                                 "difference_B_minus_A": after["text_bytes"] - before["text_bytes"]},
            "MCP_full_reply_bytes": {"A": before["reply_frame"]["bytes"], "B": after["reply_frame"]["bytes"]},
            "app_end_to_end_ns": {"A": before["client_ns"], "B": after["client_ns"]},
        }
    if case in CASES[:4]:
        a, b = reportA["support"], reportB["support"]
        assert a["computation"] == b["computation"]
        direction = b["computation"]
        rep, = direction["representative"]
        observed = (direction["left_or_right_outer_edge"], rep["direction_of_current"],
                    rep["direction_to_goal"], rep["shape"])
        assert observed == EXPECTED[CASES.index(case)]
    return {"status": "pass", "case": case, "id": fixture["id"], "source_geometry_sha256": sB.digest,
            "same_solver_geometry": True, "same_non_direction_observations": True, "calls": call_rows,
            "independent_render_arrays_equal": True if png_a else None,
            "actual_front_PNG_encoding_sha256": [png_a["sha256"], png_b["sha256"]] if png_a else None,
            "additional_reads_geometry_and_renders": [0, 0, 0], "arms": {"A": reportA, "B": reportB}}


def reverse_swap(rows, fixtures, private, public_camera):
    results = []
    for fwd, rev, side in ((0, 3, "image_left"), (1, 2, "image_right")):
        forward, reverse = fixtures[fwd], fixtures[rev]
        front1, front2 = private[forward["id"]], private[reverse["id"]]
        camera1, _ = independent_surface(front1, forward["blend"], public_camera, front1["current"])
        camera2, _ = independent_surface(front2, reverse["blend"], public_camera, front2["current"])
        assert camera1.digest != camera2.digest
        surface1, surface2 = rgba(checked(front1["current"])), rgba(checked(front2["current"]))
        assert np.array_equal(surface1, rgba(checked(reverse["reference"])))
        assert np.array_equal(surface2, rgba(checked(forward["reference"])))
        direction1 = rows[fwd]["arms"]["B"]["support"]["computation"]
        direction2 = rows[rev]["arms"]["B"]["support"]["computation"]
        use = sorted({w["row"] for w in direction1["native_witness_rows"]}.intersection(
                     w["row"] for w in direction2["native_witness_rows"]))
        values = []
        for row in use:
            g_a, pixel_a, goal_a = outline_at(camera1, side, row, surface1, surface2)
            g_b, pixel_b, goal_b = outline_at(camera2, side, row, surface2, surface1)
            assert pixel_a == goal_b and pixel_b == goal_a
            if abs(pixel_a-pixel_b) < 3.0:
                continue
            assert signed_relation(g_a-g_b, side)[0] == signed_relation(pixel_a-pixel_b, side)[0]
            assert signed_relation(g_b-g_a, side)[0] != signed_relation(pixel_a-pixel_b, side)[0]
            values.append({"row": row, "forward_raster_current_minus_reference_px": pixel_a-pixel_b,
                           "reverse_raster_current_minus_reference_px": pixel_b-pixel_a,
                           "forward_geometry_current_minus_reference_px": g_a-g_b,
                           "reverse_geometry_current_minus_reference_px": g_b-g_a})
        assert values
        results.append({"side": side, "forward": rows[fwd]["case"], "reverse": rows[rev]["case"],
                        "shared_confirmed_native_rows": len(use), "signed_rows": values,
                        "source_roles_exactly_swapped_RGBA": True})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readiness", type=Path, required=True)
    parser.add_argument("--public", type=Path, default=ROOT / "fixtures/public/PUBLIC.json")
    parser.add_argument("--audit-input", type=Path, default=ROOT / "fixtures/private/AUDIT_INPUTS.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = perf_counter_ns()
    surface_set, public, gate = read(args.audit_input), read(args.public), read(args.readiness)
    assert len(public["slots"]) == 4 and len(public["controls"]) == 2
    assert public["camera"] == surface_set["camera"]
    cases = public["slots"] + public["controls"]
    results = []
    for case, fixture in zip(CASES, cases, strict=True):
        inputs = surface_set["slots"][fixture["id"]]
        binding = gate["cases"].get(case, {})
        if set(binding) != {"A", "B"}:
            row = {"status": "not_run", "case": case, "reason": "both_arms_required", "binding": binding}
        else:
            try:
                row = pair(case, binding, fixture, inputs, public["camera"])
            except Exception:
                row = {"status": "fail", "case": case, "error": traceback.format_exc(), "binding": binding}
        results.append(row)
        print(case, row["status"], row.get("error", ""), flush=True)
    succeeded = sum(row["status"] == "pass" for row in results)
    reversed_pairs, reverse_error = [], None
    if all(row["status"] == "pass" for row in results[:4]):
        try:
            reversed_pairs = reverse_swap(results, cases, surface_set["slots"], public["camera"])
        except Exception:
            reverse_error = traceback.format_exc()
    gate_pass = gate["status"] == "pass" and gate["model_submissions"] == 0 and succeeded == 6 and len(reversed_pairs) == 2
    write_new(args.output, {"status": "pass" if gate_pass else "fail", "raw_readiness": pin(args.readiness),
                           "frozen_public_inputs": pin(args.public), "independent_readbacks": pin(args.audit_input),
                           "source": [pin(HERE / name) for name in ("audit_primitives.py", "audit_direction.py", Path(__file__).name)],
                           "scored": succeeded, "required": 6, "reverse_controls": reversed_pairs,
                           "reverse_error": reverse_error, "cases": results, "wall_ns": perf_counter_ns()-started})
    print(pin(args.output))


if __name__ == "__main__":
    main()
