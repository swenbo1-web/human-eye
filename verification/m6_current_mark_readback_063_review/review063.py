"""Verify 063 from the native meshes, original two-view marks, wire frames and Git objects."""
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_prestroke_target_check_062_review"))
from review062 import app, brush, digest, first_hit, interval, inventory, objects, ordinary, read, same

RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063"
OLD = RUNS / "M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062"
PRODUCTS = ("26d6e40a1f137a97cce7e219420fba1b9787201a", "122100bcb6b6f0d5dd2d2023780a26fd73f25bd4")
INDEX = "58abf89cd0168b4c195ea46b9989df937fe3ba116df3908f753bef751300c45c"


def verified_source(folder, commit):
    pinned = read(folder / "RESULT.json")["product"]
    source = Path(read(folder / "ordinary/SPAWN.json")["cwd"])
    files = {r["path"]: r["sha256"] for r in pinned["identity"]["source_files"]}
    files["pyproject.toml"] = digest(source / "pyproject.toml")
    assert pinned["commit"] == commit and len(files) == pinned["module_count"] == 176
    data = subprocess.check_output(["git", "ls-tree", "-rz", commit, "--", *files], cwd=HERE.parents[1])
    entries = dict((name.decode(), meta.split()[-1].decode())
                   for meta, name in (e.split(b"\t", 1) for e in data.rstrip(b"\0").split(b"\0")))
    for name, sha in files.items():
        raw = (source / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == sha
        assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == entries[name]
    return {"commit": commit, "files": len(files), "source_sha256": pinned["identity"]["source_sha256"]}


def old_business(value):
    if isinstance(value, dict):
        return {k: old_business(v) for k, v in value.items()
                if k not in {"scope_ref", "wall_ns", "solver_wall_ns", "projection_wall_ns"}}
    if isinstance(value, list):
        return list(map(old_business, value))
    return value


def replays():
    results = {}
    for n, asset in enumerate(("yanyite", "yanyite", "yunhex", "yunhex"), 1):
        slot = f"s{n:02d}"
        source = OLD / "formal/formal_001" / slot / "service_wire"
        incoming = [json.loads(line) for path in source.glob("*/IN.jsonl") for line in path.read_bytes().splitlines()]
        query, = [p["params"]["arguments"] for p in incoming if p.get("method") == "tools/call"
                  and p["params"]["arguments"].get("measurement_detail") == "points"]
        old = ROOT / "ordinary" / f"a_{asset}_001/A"
        new = ROOT / "ordinary" / ("b_yanyite_002/B" if asset == "yanyite" else "b_yunhex_001/B")
        detail, legacy = slot.upper() + "_POINTS.json", slot.upper() + "_LEGAL_062.json"
        for folder in (old, new):
            args = read(folder / detail)["arguments"]
            base = read(folder / legacy)["arguments"]
            assert query | {"scope_ref": args["scope_ref"], "session_id": args["session_id"]} == args
            assert base | {"measurement_detail": "points"} == args and "measurement_detail" not in base
        assert ordinary(old, detail)["error"] == "local_refine_operation_arguments_invalid"
        body = ordinary(new, detail)
        assert old_business(ordinary(old, legacy)) == old_business(ordinary(new, legacy))
        current = body["current_mark_readback"]
        assert current["measured_mark_count"] == len(current["marks"]) == (3 if asset == "yanyite" else 2)
        assert ("prestroke_check" in body) == ("strength" in query)
        assert ("strength_feasibility" in body) == (body.get("prestroke_check", {}).get("decision") == "original_native_forecast_calculable")
        results[slot] = {"marks": len(current["marks"]), "forecast_requested": "strength" in query}

    folder = ROOT / "ordinary/b_occluded_001/B"
    physical = read(folder / "PHYSICAL_FOREGROUND.json")
    body = ordinary(folder, "S01_POINTS.json")
    for row in body["current_mark_readback"]["marks"]:
        idx = str(row["triangle"])
        for view in ("front", "target_angle"):
            prior, actual = (physical[k][idx][view] for k in ("first_hit_before", "first_hit_with_foreground"))
            if (idx, view) == ("37849", "front"):
                assert actual["object"] == physical["disposable_test_object"] != prior["object"]
                assert not {"actual_outward_since_bind_mm", "actual_remaining_to_authored_interval_mm"}.intersection(row)
                assert row["status"] == "unknown"
            else:
                assert prior == actual
        if idx != "37849":
            assert row["status"] == "measured" and row["actual_outward_since_bind_mm"] == 0
    return results


def native_marks(folder, state, body):
    cfg = read(folder / "LIVE_MARKS_063.json")["local_refine"]
    reg = cfg["registration"]
    evidence, description = body["target_evidence"], body["current_mark_readback"]
    assert not body["wrote_shape_key"] and description["trial_attempts_remaining"] == 0
    assert description["healthy_ideal_depth"]["status"] == "unknown"
    def key_state(name):
        response = read(folder / (name + ".json"))["response"]["result"]["result"]
        return json.loads(response.split("=", 1)[1])
    assert key_state("NATIVE_ORIGINAL") == key_state("AFTER_REVERT")
    assert key_state("ACTIVE_KEY_STATE") == key_state("AFTER_MARK_READ")
    historical = read(ROOT / "geometry/FROZEN_HISTORICAL_001.json")[state]["independent_saved_native"]
    assert digest(Path(historical["path"])) == historical["sha256"]
    with (np.load(folder / "NATIVE_BEFORE.npz") as base, np.load(folder / "NATIVE_ACTIVE_DRAFT.npz") as active,
          np.load(folder / "NATIVE_AFTER_MARK_READ.npz") as after, np.load(folder / "NATIVE_AFTER_REVERT.npz") as reverted,
          np.load(historical["path"]) as cold):
        same(base, reverted)
        same(active, after)
        same(active, cold, base.files)
        same(base, active, ("triangles", "matrix"))
        faces, w = base["triangles"], base["world"]
        assert reg["units_m"] == 1
        delta = (active["world"] - w) * 1000
        moving = set(np.flatnonzero(np.any(delta != 0, axis=1)))
        _, eligible = brush(w * 1000, faces, reg)
        assert len(moving) == 10 and moving <= set(eligible)
        assert not any(moving.intersection(group) for group in reg["hard_regions"].values())
        direction = np.array(reg["view_direction_outward"], dtype=float)
        direction /= np.linalg.norm(direction)
        cameras = {k: {"camera_readback": v} for k, v in evidence["cameras"].items()}
        marks = []
        y = []
        for target, row, views in zip(cfg["sparse_targets"]["guides"][0]["points"], description["marks"],
                                      evidence["points"], strict=True):
            idx = target["triangle"]
            assert idx == row["triangle"] == views["triangle"]
            verts = faces[idx]
            np.testing.assert_array_equal(verts, row["vertices"])
            b = np.array(target["barycentric"], dtype=float)
            b /= b.sum()
            b[-1] = 1 - b[:2].sum()
            start, end = b @ w[verts], b @ active["world"][verts]
            for role, cam in cameras.items():
                origin = {"matrix_world": cam["camera_readback"]["world_camera"]}
                assert first_hit(w, faces, start, origin) == first_hit(active["world"], faces, end, origin) == idx
            y.append(views["views"]["front"]["current_full_xy"][1])
            displacement = b @ delta[verts]
            lift = float(displacement @ direction)
            side = np.linalg.norm(displacement - lift * direction)
            bounds = np.array(interval(start, direction, target, cameras))
            rest = bounds - lift
            np.testing.assert_allclose([lift, side], [row["actual_outward_since_bind_mm"], row["actual_lateral_since_bind_mm"]],
                                       atol=1e-9, rtol=0)
            np.testing.assert_allclose(rest, row["actual_remaining_to_authored_interval_mm"], atol=2e-6, rtol=0)
            near = bool(abs(rest[0]) <= .105)
            assert near == row["lower_endpoint_within_arrival_tolerance"]
            assert max(abs(rest)) > .105 and not row["whole_interval_within_arrival_tolerance"]
            marks.append({"triangle": idx, "lift_mm": lift, "remaining_to_endpoints_mm": rest.tolist(), "lower_near": near})
        assert y[0] < y[1]
        return {"vertex_count": len(w), "moved": len(moving), "protected_moved": 0,
                "outside_support_moved": 0, "same_as_independent_reopen": True, "marks": marks}


def formal(slot, state):
    leaf = ROOT / "formal/formal_001" / slot
    tx, frames = app(leaf)
    prompt, = [p["params"] for p in tx if p.get("method") == "turn/start"]
    turn = read(leaf / "turn_1/TURN.json")
    link = read(leaf / "ACTUAL_LIVE_HANDOFF.json")
    assert link["public_input_item"] in prompt["input"]
    assert len(prompt["input"]) == 2
    assert not any(v in prompt["input"][0]["text"] for v in (link["actual_issued_refs"]["scope_ref"], link["actual_issued_refs"]["preview_ref"]))
    ledger = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    attempt, = ledger["attempts"]
    proof = attempt["provider"]
    service = leaf / "service_wire" / str(proof["wrapper_pid"])
    line, = [raw for raw in (service / "IN.jsonl").read_bytes().splitlines(keepends=True)
             if hashlib.sha256(raw).hexdigest() == proof["sha256"]]
    req = json.loads(line)
    params, args = req["params"], req["params"]["arguments"]
    assert params["name"] == "human_eye_local_refine" and args["measurement_detail"] == "points"
    assert args["op"] == "measure_sparse" and params["_meta"]["threadId"] == prompt["threadId"]
    assert params["_meta"]["x-codex-turn-metadata"]["turn_id"] == turn["turn_id"]
    assert all(args[k] == v and v in link["public_input_item"]["text"] for k, v in link["actual_issued_refs"].items())
    preview = read(leaf / "OPERATOR_PREVIEW.json")["body"]
    actual_action = preview["next_actions"]["measure_points"]["arguments"]
    assert all(actual_action[k] == args[k] for k in ("op", "session_id", "scope_ref", "preview_ref", "target_id", "measurement_detail"))
    catalog = (leaf / "VISIBLE_CATALOG.json").read_text("utf-8")
    assert args["session_id"] in catalog and args["scope_ref"] not in catalog and args["preview_ref"] not in catalog
    reply, = [q["result"] for q in (json.loads(l) for l in (service / "OUT.jsonl").read_bytes().splitlines())
              if q.get("id") == req["id"]]
    assert not reply.get("isError") and [b["type"] for b in reply["content"]] == ["text"]
    body = json.loads(reply["content"][0]["text"])
    assert all(body[k] == preview[k] for k in ("scope_ref", "preview_ref", "evaluated_geometry_sha256"))
    native = native_marks(leaf, state, body)
    with np.load(leaf / "NATIVE_AFTER_MODEL_OR_CONTROL.npz") as after_model, np.load(leaf / "NATIVE_ACTIVE_DRAFT.npz") as active:
        same(active, after_model)
    assert (read(leaf / "ACTIVE_KEY_STATE.json")["response"]["result"]["result"]
            == read(leaf / "AFTER_MODEL_OR_CONTROL.json")["response"]["result"]["result"])
    score = read(ROOT / "audit" / (slot.upper() + "_SCORE_001.json"))
    claims = read(Path(score["anonymous_score"]["path"]))["independent_claims"]
    traces, messages, input_at, call_id = {}, defaultdict(str), None, None
    final = (leaf / "turn_1/FINAL.txt").read_text("utf-8").strip()
    final_at = usage = None
    for at, event in frames:
        p, method = event.get("params", {}), event.get("method")
        if (p.get("threadId"), p.get("turnId")) != (prompt["threadId"], turn["turn_id"]):
            continue
        item = p.get("item", {})
        if method == "rawResponseItem/completed":
            if item.get("type") == "custom_tool_call" and item["id"] == params["_meta"]["itemId"]:
                call_id = item["call_id"]
            if item.get("type") == "custom_tool_call_output" and call_id is not None and item["call_id"] == call_id:
                assert any(o.get("current_mark_readback") == body["current_mark_readback"] for o in objects(item["output"]))
                input_at = at
        if method == "item/agentMessage/delta":
            key = p["itemId"]
            messages[key] += p["delta"]
            for kind, claim in claims.items():
                if claim["appears"] and key == claim["item"] and claim["whole_phrase_first_seen"] in messages[key]:
                    traces.setdefault(kind, at)
        if method == "item/completed" and item.get("phase") == "final_answer":
            assert messages[item["id"]] == item["text"] == final
            final_at = at
        if method == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert set(traces) == {"true_lift", "lower", "scope"}
    assert input_at <= max(traces.values()) <= final_at
    reported = (.188, .071, .190, .073) if state == "light" else (.3767, .1424, .0020, .0020)
    for val, target in zip(reported, [p["lift_mm"] for p in native["marks"]] +
                           [p["remaining_to_endpoints_mm"][0] for p in native["marks"]], strict=True):
        assert abs(val - target) <= .00051 and f"{val:.{3 if state == 'light' else 4}f}" in final
    assert "健康" in final and ("观感" in final or "视觉" in final)
    timings = [round((t - turn["posted_ns"]) / 1e9, 6) for t in (attempt["first_app_ns"], input_at, max(traces.values()), final_at)]
    assert abs(timings[2] * 1000 - score["first_complete_grounded_user_visible_ms"]) < .01
    assert not list((leaf / "delivery").glob("*.blend*"))
    close = read(leaf / "RESULT.json")["app_close"]
    assert close["readers_joined"] and close["exit_code"] == 0 and not close["pids"]
    return {"native": native, "model_calls": 1, "model_images": 0, "supplied_true_refs": True,
            "ordinary_preview_contains_scoped_read_action": True, "catalog_exposes_session_only_of_dynamic_refs": True,
            "question_to_first_call_input_complete_final_s": timings, "usage": usage}


def main():
    result = {"inventory": inventory(ROOT, INDEX), "sources": [], "062_first_requests": replays(), "drafts": {}}
    for folder, commit in zip(("a_yunhex_001/A", "b_yunhex_001/B"), PRODUCTS):
        result["sources"].append(verified_source(ROOT / "ordinary" / folder, commit))
    for slot, state, case in (("s01", "light", "live_light_002/A"), ("s02", "moderate", "live_moderate_001/A")):
        folder = ROOT / "ordinary" / case
        geometry = native_marks(folder, state, ordinary(folder, "CURRENT_MARK_POINTS.json"))
        readback = formal(slot, state)
        assert readback["native"] == geometry
        cap = ordinary(folder, "CURRENT_AFTER_CAP_WITH_STRENGTH.json")
        assert cap["prestroke_check"]["decision"] == "trial_attempt_limit_reached"
        assert cap["current_mark_readback"]["marks"] == ordinary(folder, "CURRENT_MARK_POINTS.json")["current_mark_readback"]["marks"]
        for name in ("WRONG_DRAFT", "REVERTED_DRAFT", "CONFLICTING_PLAN", "UNKNOWN_STRENGTH"):
            assert ordinary(folder, name + ".json")["status"] == "error"
        reset = ordinary(folder, "ORIGINAL_AFTER_REVERT.json")
        assert reset["preview_ref"] is None and all(p["actual_outward_since_bind_mm"] == 0 for p in reset["current_mark_readback"]["marks"])
        result["drafts"][state] = readback
    (HERE / "RESULTS.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(result["inventory"], {s: d["question_to_first_call_input_complete_final_s"] for s, d in result["drafts"].items()})


if __name__ == "__main__":
    main()
