"""Recompute 024 from the two Git objects, saved geometry, original paint and actual client frames."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys
import tarfile

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_dent_measure_view_023_review"))
from check_consumer import model_turn, photo
from verify_delivery import blob_id, git, hash_file, read, trees

FORMAL = "e35793546ca2772da9c635f50abfe350482d903b"
RECOVERY = "dbfdac1f9f860d25fa99e6db851a2a90ead253d7"
DELIVERY = "b86e3b54a71b0225e6ac861f1a390e3ff02a3fd9"
CASE_DIR = "verification/m6_plugin_measured_refine_and_review_024"


def checked(pin):
    path = Path(pin["path"])
    assert path.stat().st_size == pin["bytes"] and hash_file(path) == pin["sha256"], path
    return path


def sources(root, repo):
    manifest = root / "RAW_INVENTORY.json"
    assert hash_file(manifest) == "1af4e5380a69b945cdf8363625f23aeaa3e8430295d365e6e6999129a4e64198"
    contents = read(manifest)
    members = set()
    total = 0
    for row in contents["files"]:
        path = checked(row).resolve()
        assert path.is_relative_to(root) and (root / row["relative"]).resolve() == path and path not in members
        members.add(path)
        total += row["bytes"]
    assert total == contents["file_bytes"] and len(members) == contents["entries"]
    handoff = read(repo / CASE_DIR / "HANDOFF.json")
    for pin in handoff["artifacts"].values():
        assert checked(pin).resolve() in members
    builds = {}
    for folder, commit in [("candidate", FORMAL), ("candidate_recovery", RECOVERY)]:
        product = read(root / folder / "PRODUCT.json")
        assert product["commit"] == product["product"]["commit"] == commit
        identity = product["product"]["identity"]
        tracked = trees(repo, commit)
        with tarfile.open(checked(product["archive"])) as archive:
            for src in identity["source_files"]:
                name = src["path"]
                data = archive.extractfile(name).read()
                assert blob_id(data) == tracked[name] and hashlib.sha256(data).hexdigest() == src["sha256"]
                assert data == (root / folder / "src" / name).read_bytes()
        builds[commit] = {"sources": len(identity["source_files"]), "sha256": identity["source_sha256"]}
    assert git(repo, "rev-parse", DELIVERY+"^").decode().strip() == RECOVERY
    diffs = git(repo, "diff", "--name-only", RECOVERY, DELIVERY).decode().splitlines()
    tree = trees(repo, DELIVERY)
    assert all(p.startswith(CASE_DIR+"/") and tree[p] == blob_id((repo / p).read_bytes()) for p in diffs)
    return {"manifest_sha256": hash_file(manifest), "files": len(members), "bytes": total,
            "handoff_files": len(handoff["artifacts"]), "builds": builds, "delivery_files": len(diffs)}


def face(root):
    fixed = root / "measured_face_engineering_001/face_fixed"
    repaired = root / "measured_face_engineering_002/face_measured"
    rows = read(repaired.parent / "FROZEN_INPUTS.json")["rows"]
    row = next(r for r in rows if r["id"] == "face_measured")
    reg = read(checked(row["registration"]))
    inputs = {"before": checked(row["before_native"]["arrays"]),
              "reference": checked(row["scoring_normal_native"]["arrays"]),
              "fixed": fixed / "independent_native_scoring/NATIVE.npz",
              "measured": repaired / "independent_native_scoring/NATIVE.npz"}
    grids = {}
    for name, path in inputs.items():
        with np.load(path, allow_pickle=False) as archive:
            grids[name] = {key: archive[key] for key in ("world","triangles","loops","polygons","matrix")}
    ref = grids["reference"]
    for var in grids.values():
        for k in ("triangles","loops","polygons","matrix"):
            assert np.array_equal(var[k], ref[k])
    measurement = read(repaired / "BEFORE.json")["business"]
    scale = reg["units_m"] * 1000
    axis = np.asarray(reg["view_direction_outward"], dtype=float)
    axis /= np.linalg.norm(axis)
    n = len(ref["world"])
    writable = np.zeros(n, bool)
    region = np.zeros(n, bool)
    for rec in measurement["points"]:
        region[rec["vertex"]] = True
        if rec["zone"] == "permitted_write_region" and rec["classification"] != "unmatched":
            writable[rec["vertex"]] = True
    native_faces = ref["triangles"]
    faces = native_faces[region[native_faces].all(axis=1)]
    p, q, r = np.moveaxis(ref["world"][faces] * scale, 1, 0)
    face_area = np.linalg.norm(np.cross(q - p, r - p), axis=1) / 2
    weights = np.bincount(faces.ravel(), weights=np.repeat(face_area / 3, 3), minlength=n)
    baseline = grids["before"]["world"]
    normal = (baseline == ref["world"]).all(axis=1)
    bary = np.asarray(reg["barycentric"])
    assert (bary >= 0).all() and math.isclose(float(bary.sum()), 1)
    stages = {}
    for key in ("before", "fixed", "measured"):
        coords = grids[key]["world"]
        delta = (ref["world"] - coords) * scale
        signed = delta @ axis
        moved = np.any(coords != baseline, axis=1)
        threshold = measurement["classification_threshold_mm"]
        data = {"anchor_mm": float(bary @ signed[reg["source_vertices"]]),
                "rms_mm": float(np.sqrt(np.mean(np.square(delta[writable]).sum(axis=1)))),
                "underfill_mm2": float(weights[writable & (signed > threshold)].sum()),
                "overfill_mm2": float(weights[writable & (signed < -threshold)].sum()),
                "moved": int(moved.sum()), "max_shift_mm": float(np.max(np.linalg.norm((coords-baseline)*scale,axis=1))),
                "normal_moved": int((normal & moved).sum()), "outside_writable_moved": int((~writable & moved).sum()),
                "hard_moved": {k:int(moved[v].sum()) for k,v in reg["hard_regions"].items()}}
        assert not (data["normal_moved"] or data["outside_writable_moved"] or any(data["hard_moved"].values())
                    or data["overfill_mm2"])
        stages[key] = data
    for k, folder in (("fixed", fixed), ("measured", repaired)):
        reported = read(folder / "SCORE.json")["after"]
        for field, old in [("rms_mm","writable_rms_3d_mm"),("anchor_mm","anchor_mm"),("underfill_mm2","writable_dent_area_mm2")]:
            assert math.isclose(reported[old], stages[k][field], abs_tol=1e-8)
    cap = .68
    assert stages["measured"]["max_shift_mm"] <= cap and stages["fixed"]["max_shift_mm"] <= cap
    lower_bound = stages["before"]["anchor_mm"] - cap
    before_error = np.linalg.norm((ref["world"]-baseline)[writable] * scale, axis=1)
    rms_floor = float(np.sqrt(np.mean(np.maximum(before_error-cap,0)**2)))
    assert stages["measured"]["anchor_mm"] >= lower_bound and stages["measured"]["rms_mm"] >= rms_floor
    delivered = read(root / "runtime/formal_001/face/ACTUAL_DELIVERY.json")
    saved = delivered["reopen"]["save_receipt"]
    reopened = delivered["reopen"]["verification"]["readback"]
    independent = read(repaired / "VERIFICATION_FIRST.json")["body"]["verification"]["readback"]
    checked(delivered["file"])
    assert reopened["pid"] != saved["saved_host_pid"] and all(reopened["checks"].values())
    for k in ("evaluated_geometry_sha256","shape_key_coordinate_sha256","base_geometry_sha256_from_zero_weight","restored_geometry_sha256"):
        assert independent[k] == reopened[k]
    improvement = 1 - stages["measured"]["rms_mm"] / stages["fixed"]["rms_mm"]
    return {"stages":stages, "writable":int(writable.sum()), "vertices":n, "normal":int(normal.sum()),
            "threshold_mm":threshold, "one_stroke_cap_mm":cap, "one_stroke_lower_bound_anchor_mm":lower_bound,
            "gap_to_anchor_lower_bound_mm":stages["measured"]["anchor_mm"]-lower_bound,
            "per_vertex_one_stroke_optimistic_rms_floor_mm":rms_floor,
            "relative_rms_improvement_vs_fixed":improvement,"same_evaluated_geometry_in_model_selected_file":True}


def client(root):
    # Bind each model output to the MCP reply it received, in wire order, including repeated images.
    expected = read(root / "runtime/formal_audit_002/SCORES.json")
    totals = Counter()
    controller_totals = Counter()
    slots = {}
    for score in expected["rows"]:
        leaf = root / "runtime/formal_001" / score["id"]
        session = read(leaf / "RESULT.json")
        turn = read(leaf / "turn_1/TURN.json")
        assert session["observed_turn_submissions"] == 1
        frames, messages, _, usage, errors = model_turn(leaf,session,turn)
        actual = [[p[0] for p in pins] for _, pins in frames]
        transmitted = []
        for row in read(leaf / "BUDGET.json")["requests"]:
            wire = leaf / "service_wire" / str(row["wrapper_pid"])
            key = str(row["request_id"])
            with (wire / "IN.jsonl").open("rb") as src:
                requests = [json.loads(line) for line in src if hashlib.sha256(line).hexdigest() == row["sha256"]]
            assert len(requests) == 1 and str(requests[0]["id"]) == key
            with (wire / "OUT.jsonl").open("rb") as src:
                replies = [m for ln in src if str((m:=json.loads(ln)).get("id")) == key]
            assert len(replies) == 1
            blocks = replies[0].get("result",{}).get("content",[])
            photos = [photo(b["data"])[0] for b in blocks if b["type"]=="image"]
            if photos:
                transmitted.append(photos)
        assert actual == transmitted
        assert sum(map(len,actual)) == score["image_count_model"]
        assert session["app_close"]["readers_joined"] and not session["app_close"]["pids"] and session["gui_close"]["status"]=="pass"
        for k in ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens"):
            totals[k] += usage[k]
            assert turn["token_usage"][-1]["tokenUsage"]["total"][k] == score["usage"][k]
            controller_totals[k] += score["usage"][k]
        if score["id"] != "wind":
            assert usage == score["usage"]
        slots[score["id"]] = {"terminal":turn["status"],"groups_sha256":actual,
                             "arrival_s":[(ts-turn["posted_ns"])/1e9 for ts,_ in frames],
                             "group_bytes":[sum(p[1] for p in pins) for _,pins in frames],
                             "errors":errors,"requests":len(read(leaf/"BUDGET.json")["requests"])}
        if score["id"] in ("face", "overfill"):
            hits = []
            for deltas in messages.values():
                shown = ""
                for t, text in deltas:
                    shown += text
                    if score["decision_phrase"] in shown:
                        hits.append(t)
                        break
            decision = (min(hits)-turn["posted_ns"])/1e6
            assert math.isclose(decision,score["first_supported_decision_ms"],abs_tol=.001)
            slots[score["id"]]["decision_and_final_s"] = [decision/1000,(turn["final_ns"]-turn["posted_ns"])/1e9]
    assert all(controller_totals[k]==expected["usage_sum"][k] for k in controller_totals)
    delta = {k: totals[k] - controller_totals[k] for k in totals}
    assert delta == {"inputTokens":30839, "cachedInputTokens":30464, "outputTokens":73, "reasoningOutputTokens":20}
    oldroot = root.parent / "M6-PLUGIN-DENT-MEASURE-AND-VIEW-023/runtime/formal_002"
    old = {}
    for key in ("q04","q07","q08"):
        leaf = oldroot / key
        turn = read(leaf/"turn_1/TURN.json")
        frames, _, _, _, errs = model_turn(leaf,read(leaf/"RESULT.json"),turn)
        old[key] = {"terminal":turn["status"],"first_hashes":[p[0] for p in frames[0][1]],"errors":errs}
    same = slots["heldout"]["groups_sha256"][0]
    assert same == slots["zero"]["groups_sha256"][0] == old["q08"]["first_hashes"]
    assert same[0] == same[1] and same[2] == same[3] and same[0] != same[2]
    assert old["q07"]["first_hashes"][:4] == same and len(old["q07"]["first_hashes"]) == 6
    assert old["q07"]["terminal"] == "pass" and old["q04"]["terminal"] == "pass" and len(old["q04"]["first_hashes"]) == 4
    assert all("Bad Request" in item["errors"][-1]["message"] and not item["errors"][-1]["will_retry"]
               for item in (old["q08"], slots["heldout"], slots["zero"]))
    return {"slots":slots,"last_same_turn_raw_usage":dict(totals),"controller_usage":dict(controller_totals),
            "extra_wind_shutdown_event":delta,"023_comparisons":old,
            "four_pictures_identical_across_three_failures":True,"unique_images_in_those_four":2,
            "possible_saved_png_bytes_per_first_call_if_losslessly_referenced":slots["heldout"]["group_bytes"][0]//2}


def wind(root):
    receipt = read(root / "WIND_GUARD_RECOVERY_AUDIT.json")
    frames = receipt["exact_actual_impact_frames"]
    for f in frames:
        files = list((root/"wind_guard_diag_002/delivery").rglob(f["role"]+".png"))
        path, = [p for p in files if hash_file(p) == f["wire_sha256"]]
        with Image.open(checked(f["source_full"])) as full, Image.open(path) as clip:
            assert np.array_equal(np.asarray(full.convert("RGB").crop(tuple(f["crop"]))),np.asarray(clip.convert("RGB")))
    test = read(checked(receipt["actual_external_change_blocked"]))
    delta = np.subtract(test["actual_transform"]["after"], test["actual_transform"]["before"])
    assert all("external_edit" in test["refusals"][k]["error"] and not test["refusals"][k]["executed"] for k in ("review","commit"))
    rep = read(checked(receipt["independent_reopen"]))
    assert rep["status"]=="verified" and rep["original_pid"] != rep["reopen_pid"]
    return {"exact_crops":len(frames),"actual_external_displacement_mm":float(np.linalg.norm(delta)*1000),
            "review_and_save_refused":True,"independent_technical_reopen":True}


def impact(root):
    cases = {}
    for name in ("regression","heldout","zero"):
        leaf = root / "impact_runtime_002" / name
        request = read(leaf/"TARGETED.json")
        effect = request["business"]["impact"]
        fullpins = read(leaf/"FULL_FACE.json")["received_images"]
        large = []
        for role in ("portrait_before","portrait_preview"):
            with Image.open(checked(fullpins[role])) as picture:
                large.append(picture.convert("RGB"))
        if name == "zero":
            assert not request["received_images"] and not effect.get("window")
            assert np.array_equal(np.asarray(large[0]),np.asarray(large[1])) and effect["exact_moved_vertices"]==0
            cases[name] = {"exact_full_rgb_match":True,"crop_count":0}
            continue
        window = effect["window"]
        assert window["outside_both_local_frames"]
        parts = []
        for full, role in zip(large, ("impact_before","impact_preview"), strict=True):
            with Image.open(checked(request["received_images"][role])) as clip:
                raw = np.asarray(clip.convert("RGB"))
            assert np.array_equal(np.asarray(full.crop(tuple(window["crop_xyxy"]))),raw)
            parts.append(raw.astype(np.int16))
        peak = np.max(np.abs(parts[0]-parts[1]),axis=-1)
        above10 = int(np.count_nonzero(peak>=10))
        assert above10 == read(leaf/"RESULT.json")["window_visual_delta"]["at_least_ten"]
        cases[name] = {"effective_moved_vertices":effect["exact_moved_vertices"],"observed_faces":window["visible_source_triangles"],
                       "pixels_at_least_ten":above10,"max_channel_difference":int(peak.max()),"crop_xyxy":window["crop_xyxy"]}
    return cases


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("raw", type=Path)
    args.add_argument("repo", type=Path)
    args.add_argument("output", type=Path)
    opt = args.parse_args()
    raw = opt.raw.resolve(strict=True)
    result = {"delivery":sources(raw,opt.repo), "face":face(raw),"formal":client(raw), "wind":wind(raw),"impact":impact(raw)}
    opt.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
