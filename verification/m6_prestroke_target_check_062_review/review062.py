"""Recompute the 062 native limits, link live requests to model inputs and isolate the first refusal."""
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "m6_yanyite_patch_060_review"), str(HERE.parent / "m6_readonly_model_review_054_review")]
from review060 import brush, digest, first_hit, interval, inventory, read
from review054 import app

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062")
FORMAL = ROOT / "formal/formal_001"
PRODUCTS = {"A": "1e0ecce5604be8af1b61c3426a8c66f1be8a370a", "B": "26d6e40a1f137a97cce7e219420fba1b9787201a"}
SOURCE = {"A": "29757569e15d910fae4ce1b6af8ac92e124349b620c4a0bdcfd8008a9dd6fdac",
          "B": "02e97901dd06ac9d20a7180014da21b0217fac6aa622742cdfe4adfac17d7489"}


def same(a, b, fields=None):
    if fields is None:
        assert set(a.files) == set(b.files)
        fields = a.files
    for name in fields:
        x, y = a[name], b[name]
        assert x.shape == y.shape and x.dtype == y.dtype and x.tobytes() == y.tobytes(), name


def ordinary(folder, filename):
    record = read(folder / filename)
    requests = [json.loads(line) for line in (folder / "ordinary/TX.jsonl").read_bytes().splitlines()]
    replies = {v["id"]: v for v in (json.loads(line) for line in (folder / "ordinary/RX.jsonl").read_bytes().splitlines())}
    selected = [q for q in requests if q.get("method") == "tools/call" and q["params"]["name"] == record["tool"]
                and q["params"]["arguments"] == record["arguments"]]
    assert selected and any(json.loads(replies[q["id"]]["result"]["content"][0]["text"]) == record["body"] for q in selected)
    return record["body"]


def engineering(name):
    f = ROOT / "ordinary" / name / "A"
    cfg = read(f / "LIVE_PRESTROKE_062.json")["local_refine"]
    reg = cfg["registration"]
    proof = ordinary(f, "EXPLICIT_PRESTROKE.json")
    diag, rows = proof["prestroke_check"], proof["target_evidence"]["points"]
    assert not proof["wrote_shape_key"] and diag["healthy_ideal_depth"]["status"] == "unknown"
    assert diag["trial_attempts_remaining"] == 1 and diag["strength"] == "moderate"
    state = lambda name: read(f / name)["response"]["result"]["result"]
    assert state("NATIVE_ORIGINAL.json") == state("AFTER_QUALIFIED_READS.json")
    blocked = "occluded" in name
    fg = read(f / "PHYSICAL_FOREGROUND.json") if blocked else None
    actual = {}
    with np.load(f / "NATIVE_BEFORE.npz") as before, np.load(f / "NATIVE_AFTER_QUALIFIED_READS.npz") as after:
        same(before, after)
        faces, w = before["triangles"], before["world"]
        _, movable = brush(w * 1000, faces, reg)
        axis = np.array(reg["view_direction_outward"])
        axis /= np.linalg.norm(axis)
        assert reg["units_m"] == 1
        cap = ordinary(f, "ORDINARY_BIND.json")["strength_caps_mm"]["moderate"]
        budget = cap * sum(movable.values())
        np.testing.assert_allclose(budget, diag["total_displacement_cap_mm"], atol=1e-10, rtol=0)
        cameras = {role: {"camera_readback": c} for role, c in proof["target_evidence"]["cameras"].items()}
        for target, row, mark in zip(cfg["sparse_targets"]["guides"][0]["points"], rows, diag["marks"], strict=True):
            idx = target["triangle"]
            assert row["triangle"] == mark["triangle"] == idx
            verts = faces[idx]
            np.testing.assert_array_equal(verts, mark["vertices"])
            bary = np.array(target["barycentric"])
            bary /= bary.sum()
            bary[2] = 1 - sum(bary[:2])
            xyz = bary @ w[verts]
            bounds = interval(xyz, axis, target, cameras)
            for role, view in row["views"].items():
                matrix = cameras[role]["camera_readback"]["world_camera"]
                assert first_hit(w, faces, xyz, {"matrix_world": matrix}) == idx
                if fg:
                    start, end = (fg[k][str(idx)][role] for k in ("first_hit_before", "first_hit_with_foreground"))
                    if idx == 37849 and role == "front":
                        assert start["object"] == reg["object_name"] and end["object"] == fg["disposable_test_object"]
                        lead = (np.array(start["point"]) - end["point"]) @ start["direction"] * 1000
                        assert lead > 2.99 and view["native_source_ray"] == "unknown" and "current_crop_xy" not in view
                        continue
                    assert start == end
                assert view["native_source_ray"] == "same_open_triangle"
            if blocked and idx == 37849:
                assert mark["visibility"]["status"] == "unknown" and "interval_mm" not in row
                assert not {"relaxed_reach", "authored_outward_interval_mm", "actual_outward_since_bind_mm"}.intersection(mark)
                actual[idx] = {"front_unknown": True, "measured_foreground_lead_mm": float(lead)}
                continue
            np.testing.assert_allclose(bounds, mark["authored_outward_interval_mm"], atol=2e-6, rtol=0)
            eligible = sorted((b for b, v in zip(bary, verts) if v in movable), reverse=True)
            loose = sum(b * min(cap, max(0., budget - i * cap)) for i, b in enumerate(eligible))
            reach = mark["relaxed_reach"]
            np.testing.assert_allclose([loose, loose + .002], [reach["optimistic_raw_upper_mm"],
                                       reach["conservative_upper_mm"]], atol=1e-10, rtol=0)
            assert reach["any_target_within_tolerance"] == ("ruled_out" if loose + .002 < bounds[0] - .105 else "not_ruled_out")
            assert mark["actual_outward_since_bind_mm"] == 0
            actual[idx] = {"authored_range_mm": bounds, "raw_upper_mm": float(loose), "widened_upper_mm": float(loose + .002),
                           "any_within_tolerance": reach["any_target_within_tolerance"]}
        if fg:
            assert fg["first_hit_before"]["binding_ray"] == fg["first_hit_with_foreground"]["binding_ray"]
        if "yunhex" in name:
            legacy = read(ROOT / "geometry/HISTORICAL_YUNHEX_001.json")["historical_cold_native"]
            assert digest(Path(legacy["path"])) == legacy["sha256"]
            with np.load(f / "NATIVE_ACTUAL_QUALIFIED_PREVIEW.npz") as hot, np.load(legacy["path"]) as cold:
                same(hot, cold, before.files)
                delta = (hot["world"] - w) * 1000
            with np.load(f / "NATIVE_AFTER_EXACT_REVERT.npz") as reverted:
                same(before, reverted)
            moving = set(np.flatnonzero(np.any(delta != 0, axis=1)))
            assert len(moving) == 10 and moving <= set(movable)
            assert all(not moving.intersection(v) for v in reg["hard_regions"].values())
            forecast, = proof["strength_feasibility"]["options"]
            for target, pred in zip(diag["marks"], forecast["markers"], strict=True):
                i = target["triangle"]
                lift = target["barycentric"] @ delta[faces[i]] @ axis
                remaining = np.array(actual[i]["authored_range_mm"]) - lift
                np.testing.assert_allclose(lift, pred["axial_change_mm"], atol=1e-10)
                assert remaining[0] < .105 < remaining[1]
                actual[i].update(actual_lift_mm=float(lift), distance_to_lower_and_upper_mm=remaining.tolist())
    owner = read(f / "native/TERMINAL_OWNERSHIP.json")
    assert owner["process_reaped"] and owner["exit_code"] == 0 and not owner["released_port"]["any_listener"]
    return {"decision": diag["decision"], "marks": actual, "trial_budget_mm": budget,
            "actual_trial_and_rollback": "yunhex" in name}


def ledgers(leaf, thread, turn):
    ledger = {q["sha256"]: q for q in read(leaf / "BUDGET.json")["requests"]}
    calls = []
    for p in (leaf / "service_wire").glob("*/IN.jsonl"):
        replies = {r["id"]: r for r in (json.loads(s) for s in p.with_name("OUT.jsonl").read_bytes().splitlines()) if "id" in r}
        for line in p.read_bytes().splitlines(keepends=True):
            q = json.loads(line)
            if q.get("method") != "tools/call":
                continue
            receipt = ledger[hashlib.sha256(line).hexdigest()]
            params, result = q["params"], replies[q["id"]]["result"]
            meta = params["_meta"]
            assert str(receipt["wrapper_pid"]) == p.parent.name and str(q["id"]) == receipt["request_id"]
            assert meta["threadId"] == thread and meta["x-codex-turn-metadata"]["turn_id"] == turn
            calls.append((receipt["sequence"], meta["itemId"], params["arguments"], json.loads(result["content"][0]["text"]),
                          result.get("isError", False), receipt))
    assert len(calls) == len(ledger) == 4
    return sorted(calls)


def objects(item):
    if isinstance(item, str):
        try:
            yield from objects(json.loads(item))
        except ValueError:
            return
    elif isinstance(item, list):
        for part in item:
            yield from objects(part)
    elif isinstance(item, dict):
        yield item
        for key in ("text", "content", "output"):
            if key in item:
                yield from objects(item[key])


def natural(slot, arm):
    leaf = FORMAL / slot
    tx, frames = app(leaf)
    question, = [q["params"] for q in tx if q.get("method") == "turn/start"]
    turn = read(leaf / "turn_1/TURN.json")
    thread, turn_id, posted = question["threadId"], turn["turn_id"], turn["posted_ns"]
    calls = ledgers(leaf, thread, turn_id)
    failed, ok = calls[2:]
    assert failed[4] and "local_refine_operation_arguments_invalid" in str(failed[3]) and not ok[4]
    assert failed[2]["op"] == ok[2]["op"] == "measure_sparse" and failed[2]["measurement_detail"] == "points"
    assert failed[2]["scope_ref"] == ok[2]["scope_ref"] == calls[1][3]["scope_ref"]
    assert ok[3]["scope_ref"] == ok[2]["scope_ref"] and not ok[3]["wrote_shape_key"]
    result = read(leaf / "RESULT.json")
    cfg = read(leaf / "LIVE_PRESTROKE_062.json")
    assert cfg["expected_identity"]["source_sha256"] == SOURCE[arm] and result["observed_turn_submissions"] == 1
    close = result["app_close"]
    assert close["exit_code"] == 0 and close["readers_joined"] and not close["pids"]
    assert not read(leaf / "OWNER_EXIT.json")["released_port"]["any_listener"]
    with np.load(leaf / "NATIVE_BEFORE.npz") as a, np.load(leaf / "NATIVE_AFTER_ACTUAL_APP.npz") as b:
        same(a, b)
    assert not list((leaf / "delivery").glob("*.blend*"))
    ids, inputs, messages, progress = {}, {}, defaultdict(str), []
    final = (leaf / "turn_1/FINAL.txt").read_text("utf-8").strip()
    for at, event in frames:
        p, op = event.get("params", {}), event.get("method")
        if p.get("threadId") != thread or p.get("turnId") != turn_id:
            continue
        it = p.get("item", {})
        if op == "rawResponseItem/completed" and it.get("type") == "custom_tool_call":
            ids[it["id"]] = it["call_id"]
        if op == "rawResponseItem/completed" and it.get("type") == "custom_tool_call_output":
            inputs[it["call_id"]] = (at, it["output"])
        if op == "item/agentMessage/delta":
            messages[p["itemId"]] += p["delta"]
            progress.append((at, p["itemId"], messages[p["itemId"]]))
        if op == "item/completed" and it.get("phase") == "final_answer":
            assert messages[it["id"]] == it["text"] == final
            final_at = at
        if op == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    err_at, error_input = inputs[ids[failed[1]]]
    assert "local_refine_operation_arguments_invalid" in str(error_input)
    in_at, content = inputs[ids[ok[1]]]
    section = "prestroke_check" if arm == "B" else "target_evidence"
    assert any(d == ok[3][section] or d.get(section) == ok[3][section] for d in objects(content))
    enough = slot != "s01"
    if arm == "B":
        assert ok[3]["prestroke_check"]["decision"] == ("unsupported_by_original_stroke" if slot == "s02" else "original_native_forecast_calculable")
    elif slot == "s04":
        assert any(d.get("strength_feasibility") == ok[3]["strength_feasibility"] for d in objects(content))
        assert ok[3]["strength_feasibility"]["options"][0]["status"] == "calculable"
    else:
        assert ok[3]["target_evidence"]["points"] == [] and "当前不值得试笔" in final
    annotated = read(ROOT / "audit" / (slot.upper() + "_ASSOCIATED_001.json"))
    claims = read(Path(annotated["anonymous_visible_quotes"]["path"]))["independent_claims"]
    complete = None
    if enough:
        times = [next(at for at, i, text in progress if i == v["item"] and v["whole_phrase_first_seen"] in text)
                 for v in claims.values() if v["appears"]]
        complete = max(times)
        assert in_at <= complete <= final_at
        assert abs((complete - posted) / 1e6 - annotated["first_complete_grounded_visible_ms"]) < .1
    seconds = lambda ns: round(ns / 1e9, 6)
    return {"arm": arm, "question_sha256": hashlib.sha256(question["input"][0]["text"].encode()).hexdigest(),
            "adequate_answer": enough, "calls": len(calls), "first_mark_request_extra_field": failed[2]["measurement_detail"],
            "error_reached_model_to_corrected_request_s": seconds(ok[5]["wire_sent_ns"] - err_at),
            "first_response_to_second_request_s": seconds(calls[1][5]["wire_sent_ns"] - calls[0][5]["wire_returned_ns"]),
            "first_sufficient_input_s": seconds(in_at - posted) if enough else None,
            "first_complete_answer_s": seconds(complete - posted) if enough else None,
            "final_s": seconds(final_at - posted), "tokens": usage}


def validate_arm(arm):
    folder = ROOT / "ordinary" / ("a_yanyite_001" if arm == "A" else "b_yanyite_001") / "A"
    source = Path(read(folder / "ordinary/SPAWN.json")["cwd"])
    product = read(folder / "RESULT.json")["product"]
    assert product["commit"] == PRODUCTS[arm] and product["identity"]["source_sha256"] == SOURCE[arm]
    files = {row["path"]: row["sha256"] for row in product["identity"]["source_files"]}
    files["pyproject.toml"] = digest(source / "pyproject.toml")
    assert len(files) == product["module_count"]
    git_files = subprocess.check_output(["git", "ls-tree", "-rz", product["commit"], "--", *files],
                                        cwd=HERE.parents[1])
    git_blobs = {}
    for entry in git_files.rstrip(b"\0").split(b"\0"):
        metadata, path = entry.split(b"\t", 1)
        git_blobs[path.decode()] = metadata.split()[-1].decode()
    for path, sha in files.items():
        data = (source / path).read_bytes()
        assert hashlib.sha256(data).hexdigest() == sha
        assert hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == git_blobs[path]
    sys.path.insert(0, str(source))
    from human_eye_plugin.local_refine import LocalRefinement
    slots = ("s01", "s04") if arm == "A" else ("s02", "s03")
    for s in slots:
        p = FORMAL / s
        path = p / "LIVE_PRESTROKE_062.json"
        cfg = read(path)["local_refine"]
        # Exercise the pinned parser only. No Blender or backend is invoked.
        local = LocalRefinement(SimpleNamespace(production_mode=True, config_path=path,
                                host=SimpleNamespace(enable_local_refine=lambda **kw: None)), cfg)
        rows = [json.loads(raw) for pth in (p / "service_wire").glob("*/IN.jsonl") for raw in pth.read_bytes().splitlines()]
        query, = [q["params"]["arguments"] for q in rows if q.get("method") == "tools/call"
                  and q["params"]["arguments"].get("measurement_detail") == "points"]
        try:
            local._request(query, cfg["session_id"])
        except ValueError as error:
            assert str(error) == "local_refine_operation_arguments_invalid"
        else:
            raise AssertionError("original historical request passed")
        normalized = local._request({k: v for k, v in query.items() if k != "measurement_detail"}, cfg["session_id"])
        assert normalized["scope_ref"] == query["scope_ref"] and normalized["op"] == "measure_sparse"
    print(json.dumps({"slots": slots, "git_source_files": len(files)}))


def next_contrast(full):
    old = ROOT.parent / "M6-PLUGIN-PARTIAL-LIGHT-STROKE-029/engineering/live_002/holdout"
    old_cfg = read(old / "LIVE_PARTIAL_029.json")["local_refine"]
    new_cfg = read(ROOT / "ordinary/b_yunhex_001/A/LIVE_PRESTROKE_062.json")["local_refine"]
    assert all(old_cfg[k] == new_cfg[k] for k in ("input_sha256", "registration", "sparse_targets"))
    captured = read(old / "CURRENT_DRAFT_MEASURE.json")["body"]
    assert captured["preview_ref"] and not captured["wrote_shape_key"]
    rows = {}
    for mark in captured["marked_target_measurement"]:
        i = mark["triangle"]
        lo, hi = full["marks"][i]["authored_range_mm"]
        half, moderate = mark["axial_change_mm"], full["marks"][i]["actual_lift_mm"]
        np.testing.assert_allclose([lo - half, hi - half], mark["remaining_target_interval_mm"], atol=2e-6, rtol=0)
        rows[i] = {"half_actual_mm": half, "moderate_actual_mm": moderate,
                   "half_to_lower_endpoint_mm": lo - half, "moderate_to_lower_endpoint_mm": lo - moderate}
    assert [r["half_to_lower_endpoint_mm"] <= .105 for r in rows.values()] == [False, True]
    assert all(r["moderate_to_lower_endpoint_mm"] <= .105 for r in rows.values())
    return {"same_input_sha256": new_cfg["input_sha256"], "same_registration_and_authored_marks": True,
            "029_actual_read_receipt_sha256": digest(old / "CURRENT_DRAFT_MEASURE.json"), "native_rows": rows}


def main():
    files = inventory(ROOT, "61dcf95e8a0ae0d57ffeb7b7300c4c2666470e54ed55276a0bb0618913170b89")
    cases = {n: engineering(n) for n in ("b_yanyite_001", "b_yanyite_occluded_001", "b_yunhex_001")}
    outcomes = {f"s0{i}": natural(f"s0{i}", a) for i, a in enumerate(("A", "B", "B", "A"), start=1)}
    assert len({v["question_sha256"] for v in outcomes.values()}) == 1
    validated = {arm: json.loads(subprocess.check_output([sys.executable, "-B", str(Path(__file__).resolve()), arm]))
                 for arm in PRODUCTS}
    report = {"delivery": "c8360ffbda127f499b93a72f1a675ab8ceb41c65", "inventory": files, "products": PRODUCTS,
              "native_cases": cases, "model_sessions": outcomes, "single_field_validation_replay": validated,
              "existing_two_draft_contrast_for_next_study": next_contrast(cases["b_yunhex_001"]),
              "proven_scope": "062 ordinary measured cases and four independent read-only turns; no formal model editing"}
    (HERE / "RESULTS.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8", newline="\n")
    for s, v in outcomes.items():
        print(s, v["adequate_answer"], v["error_reached_model_to_corrected_request_s"], v["first_complete_answer_s"])


if __name__ == "__main__":
    if len(sys.argv) == 2:
        validate_arm(sys.argv[1])
    else:
        main()
