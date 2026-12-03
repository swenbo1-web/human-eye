"""Check the 049 ordinary replies against independently reopened 048 geometry."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_opposite_eye_048_review"))
from review048 import ROOT as PREVIOUS, digest, read, verify as verify_native


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049")
PIN = "8ac7a40e5932fa6390872bd36a51fbec9266581620892e4274ab9850839a95c5"
SOURCE = "20e529dab0a48806e3b948342626782b33c7f71364326809078604fcf709e381"
TOOL = "human_eye_local_refine"
STAGES = ("base", "subtle", "light")


def verify_files(root):
    inventory = root / "RAW_INVENTORY.json"
    assert digest(inventory) == PIN
    listing = read(inventory)
    files = listing["files"]
    assert len({f["relative"] for f in files}) == len(files) == listing["entries"] == 1234
    for f in files:
        path = (root / f["relative"]).resolve()
        assert path.is_relative_to(root.resolve())
        assert path.stat().st_size == f["bytes"] and digest(path) == f["sha256"]
    assert sum(f["bytes"] for f in files) == listing["file_bytes"]
    return listing["file_bytes"]


def wire(directory):
    tx, rx = (directory.joinpath(n).read_bytes().splitlines(keepends=True) for n in ("TX.jsonl", "RX.jsonl"))
    calls = {}
    for sent, received in zip(tx, rx, strict=True):
        q, a = json.loads(sent), json.loads(received)
        i = q["id"]
        assert i == a["id"] and i not in calls and "error" not in a
        clock = read(directory / f"{i:03d}_CLOCK.json")
        assert [len(sent), len(received)] == [clock["tx_bytes"], clock["rx_bytes"]]
        assert not clock["client_response_deliberately_discarded"]
        result = a["result"]
        if q["method"] == "tools/call":
            body = json.loads(result["content"][0]["text"])
        else:
            body = result
        calls[i] = (q.get("params", {}), body, result.get("isError"), clock)
    closed = read(directory / "CLOSED.json")
    assert closed["pid"] == read(directory / "SPAWN.json")["pid"]
    assert closed["reader_closed"] and closed["exit_code"] == 0 and not closed["forced"]
    return calls


def same_scene(slot, previous_native, after="AFTER"):
    before = slot / "NATIVE_BEFORE.npz"
    with np.load(before) as a, np.load(slot / f"NATIVE_{after}.npz") as b, np.load(previous_native) as old:
        assert set(a.files) == set(b.files) == {"world", "local", "matrix", "triangles"}
        for name in a.files:
            np.testing.assert_array_equal(a[name], b[name])
            np.testing.assert_array_equal(a[name], old[name])
    for label in ("NATIVE", "SCOPE"):
        a, b = (read(slot / f"{label}_{phase}.json")["response"] for phase in ("BEFORE", after))
        assert a == b and a["status"] == "success"
    assert not any((slot / "delivery").iterdir())
    owner = read(slot / "OWNER_EXIT.json")
    assert owner["process_reaped"] and owner["exit_code"] == 0 and not owner["forced"]
    assert owner["released_port"]["rows"] == [] and owner["source_unchanged"] and owner["owned_copy_unchanged"]
    return owner["pid"]


def row_mask(root, stage, patch):
    source = read(root / "registration" / f"{stage.upper()}_POINTS.json")
    flags = {side: np.array([[p["status"] == "measured" for p in row] for row in source[side]])
             for side in ("reference", "target")}
    common = np.ones((13, 29), dtype=bool)
    for side, ok in flags.items():
        assert ok.sum() == patch["side_sample_outcomes"][side]["measured"]
        common &= ok & ok[:, :1] & ok[:, -1:]
    xs = np.arange(-3.5, 3.501, .25)
    for row, (height, count, runs) in enumerate(patch["paired_valid_rows"]):
        assert height == -1.5 + row * .25
        received = np.zeros(29, dtype=bool)
        for lo, hi in runs:
            assert lo in xs and hi in xs and lo <= hi
            received |= (lo <= xs) & (xs <= hi)
        np.testing.assert_array_equal(received, common[row])
        assert count == received.sum()
    assert len(patch["paired_valid_rows"]) == 13 and common.sum() == patch["valid"] == 251
    assert common.size == patch["total"] == 377 and patch["status"] == "unknown"
    assert patch["coverage"] == 251 / 377 < patch["required_minimum"] == .8


def check_numeric(sec, reg, expected):
    got = [sec["reference"]["center_sag_mm"], sec["target"]["center_sag_mm"], sec["target_excess_sag_mm"],
           -sec["target"]["lowest_relative_height_mm"], sec["target"]["nasal_crest"]["outward_above_own_chord_mm"],
           sec["target"]["nasal_crest"]["offset_from_center_mm"], *reg["target_excess_sag_sampled_mm"]]
    target = expected["target"]
    wanted = [expected["center_sag_mm"]["reference"], expected["center_sag_mm"]["target"], expected["excess_mm"],
              target["deepest_mm"], target["outward_peak_mm"], target["outward_peak_lateral_mm"],
              *expected["sampled_excess_range_mm"]]
    assert reg["tested"] == reg["qualified"] == 281
    assert sec["width_mm"] == 7 and sec["numeric_resolution_mm"] == reg["numeric_resolution_mm"] == .008
    error = float(np.max(np.abs(np.subtract(got, wanted))))
    assert error < .008
    return error


def no_comparison(call, reason):
    _, body, is_error, _ = call
    c = body["opposite_eye_comparison"]
    assert is_error and body["status"] == c["status"] == "unknown" and body["writes"] == 0
    assert c["reason"] == reason and "target_excess_sag_mm" not in c.get("section", {})


def verify(root, previous):
    size = verify_files(root)
    native = verify_native(previous)
    ordinary = root / "ordinary"
    stages, references, pids = {}, [], []
    for stage in STAGES:
        slot = ordinary / "candidate_001" / stage
        old = previous / "native" / stage
        pids.append(same_scene(slot, old / "NATIVE.npz"))
        baseline = wire(ordinary / "baseline_001" / stage / "production")
        calls = wire(slot / "production")
        assert baseline[3][1]["local_profile"]["sections"] == calls[3][1]["local_profile"]["sections"]
        params, body, is_error, clock = calls[5]
        assert params["name"] == TOOL and not is_error and body["read_only"] and body["writes"] == 0
        args = params["arguments"]
        assert args["op"] == "review" and args["profile_detail"] == "opposite_eye" and args["preview_ref"] == "current"
        props = next(t for t in calls[2][1]["tools"] if t["name"] == TOOL)["inputSchema"]["properties"]
        assert set(props["op"]["enum"]) == {"review", "view_preview", "measure"}
        assert props["reference_ref"]["const"] == args["reference_ref"]
        c = body["opposite_eye_comparison"]
        assert c["status"] == "measured" and not c["requests_further_edit"]
        binding = c["binding"]
        assert binding["session_id"] == args["session_id"] and binding["reference_ref"] == args["reference_ref"]
        assert binding["stage"] == stage and binding["registration_sha256"] == digest(slot / "OPPOSITE_EYE_DOSSIER.json")
        admission = json.loads(read(slot / "HOST_ADMISSION.json")["response"]["result"]["result"])
        opened = Path(admission["source"]).resolve()
        assert opened == (slot / "native" / "input.blend").resolve() and admission["pid"] == pids[-1]
        assert binding["file_sha256"] == digest(opened) == read(old / "NATIVE.json")["source"]["sha256"]
        assert digest(slot / "comparative.blend") == read(previous / "native/base/NATIVE.json")["source"]["sha256"]
        sec = c["section"]
        assert c["registration"]["reference_coarse_locator"]["source_triangle"] == 16730
        assert [sec[side]["center_source"]["source_triangle"] for side in ("reference", "target")] == [16734, 50570]
        error = check_numeric(sec, c["registration_uncertainty"], native["stages"][stage])
        row_mask(previous, stage, c["patch"])
        identity = calls[1][1]["_meta"]["human_eye"]
        assert identity["production_mode"] and identity["source_sha256"] == SOURCE
        slot_record = read(slot / "RESULT.json")
        assert not any(slot_record[k] for k in ("actual_edit_attempts", "renders", "save_calls", "models"))
        if references:
            assert calls[6][0]["arguments"]["reference_ref"] == references[-1]
            no_comparison(calls[6], "opposite_eye_reference_mismatch_or_expired")
        else:
            for i, reason in enumerate(("opposite_eye_reference_required", "opposite_eye_reference_mismatch_or_expired",
                                        "opposite_eye_session_mismatch"), 6):
                no_comparison(calls[i], reason)
        references.append(args["reference_ref"])
        stages[stage] = {"target_mm": sec["target"]["center_sag_mm"], "reference_mm": sec["reference"]["center_sag_mm"],
                         "excess_mm": sec["target_excess_sag_mm"],
                         "nasal_crest_mm": sec["target"]["nasal_crest"]["outward_above_own_chord_mm"],
                         "range_mm": c["registration_uncertainty"]["target_excess_sag_sampled_mm"],
                         "max_native_discrepancy_mm": error, "common_samples": c["patch"]["valid"],
                         "duration_s": (clock["received_ns"] - clock["start_ns"]) / 1e9,
                         "rx_bytes": clock["rx_bytes"], "tx_bytes": clock["tx_bytes"],
                         "controller_slot_s": slot_record["total_ns"] / 1e9}
    assert len(set(references)) == len(STAGES)
    old = previous / "native" / "base" / "NATIVE.npz"
    remaining = {}
    for covered, clear in (("reference", "target"), ("target", "reference")):
        slot = ordinary / "foreground_001" / covered
        pids.append(same_scene(slot, old))
        ray = read(slot / "PHYSICAL_WITNESS.json")
        before, after = ray["initial"], ray["with_foreground"]
        assert before[covered]["object"] == before[clear]["object"] == after[clear]["object"]
        assert after[covered]["object"] != before[covered]["object"] and after[covered]["hit"]
        _, body, is_error, _ = wire(slot / "production")[5]
        sec = body["opposite_eye_comparison"]["section"]
        assert is_error and sec["status"] == "unknown" and "target_excess_sag_mm" not in sec
        assert sec[covered]["reason"] == "foreign_first_layer" and sec[covered]["status"] == "unknown"
        assert sec[clear]["status"] == "measured" and "center_sag_mm" not in sec[covered]
        assert abs(sec[clear]["center_sag_mm"] - native["stages"]["base"]["center_sag_mm"][clear]) < .008
        remaining[covered] = clear
    slot = ordinary / "wrong_layer_001" / "base"
    pids.append(same_scene(slot, old))
    dossier = read(slot / "WRONG_LAYER_DOSSIER.json")
    with np.load(old) as data:
        assert dossier["reference_registered_triangle"] == 1780
        assert data["material_slots"][1780] == 1 and dossier["reference_material_slot"] == 0
    no_comparison(wire(slot / "production")[3], "native_registered_skin_material_mismatch")
    slot = ordinary / "baseline_guard_001" / "base"
    pids.append(same_scene(slot, old, after="AFTER_LEFT_GUARD"))
    params, body, is_error, _ = wire(slot / "left_guard")[3]
    assert params["arguments"]["op"] == "bind" and params["arguments"]["region_ref"]["source_triangle_indices"] == [16730]
    assert is_error and not body["executed"] and not body["host_mutation_started"]
    assert body["error"].endswith("local_refine_approved_source_face_mismatch")
    assert len(set(pids)) == len(pids)
    source = root / "candidate_b7ff0f0a_002" / "src"
    files = [{"path": p.relative_to(source).as_posix(), "sha256": digest(p)} for p in source.rglob("*.py")]
    sha_input = {"base_version": identity["base_version"], "implementation_revision": identity["implementation_revision"],
                 "files": sorted(files, key=lambda row: row["path"])}
    assert hashlib.sha256(json.dumps(sha_input, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == SOURCE
    return {"inventory_sha256": PIN, "files": 1234, "file_bytes": size, "runtime_python_files": len(files),
            "previous_native_files": native["files"], "previous_native_rays": native["blender_ray_count"],
            "stages": stages, "clear_side_under_occlusion": remaining, "stale_comparisons_rejected": 2,
            "patch_total": 377, "wrong_layer_rejected": True, "reference_edit_rejected": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--previous", type=Path, default=PREVIOUS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = json.dumps(verify(args.root, args.previous), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(report, encoding="utf-8", newline="\n")
    else:
        print(report, end="")
