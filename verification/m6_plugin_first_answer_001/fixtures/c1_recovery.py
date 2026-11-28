"""Certify same-surface C1 encoding recovery before any model request."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import os
from pathlib import Path
import subprocess
from time import perf_counter_ns

from build import BLENDER, BLENDER_PIN, ROOT, pin, read, save, verify_pin
from truth import local_cuboid

HERE = Path(__file__).resolve().parent
RECOVERY = ROOT / "recovery_001"
ORIGINAL = "e1a5498713703480aa333da2ceafdf3a6445f2bd3c07af770a720bd1d540aa2e"
PARITY = ROOT.parent / "relay/parity_002/referent/RESULT.json"


def blender(stage, plan):
    folder = RECOVERY / stage
    folder.mkdir()
    env = {k:v for k,v in os.environ.items()
           if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
    for key in ("CONFIG", "SCRIPTS", "DATAFILES", "EXTENSIONS"):
        private = folder / key.lower()
        private.mkdir()
        env[f"BLENDER_USER_{key}"] = str(private)
    command = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "32",
               "--python", str(HERE / "c1_native.py"), "--", stage, plan["path"]]
    started = perf_counter_ns()
    with (folder / "stdout.log").open("xb") as stdout, (folder / "stderr.log").open("xb") as stderr:
        result = subprocess.run(command, cwd=folder, env=env, stdout=stdout, stderr=stderr,
                                timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
    record = save(folder / "RESULT.json", {
        "argv": command, "returncode": result.returncode, "started_ns": started, "ended_ns": perf_counter_ns(),
        "stdout": pin(folder / "stdout.log"), "stderr": pin(folder / "stderr.log"),
    })
    if result.returncode != 0:
        raise RuntimeError(f"C1 native {stage} failed; see {record['path']}")
    return record


def c1(doc):
    row, = [r for r in doc["cases"] if r["case_id"] == "C1"]
    return row


def unchanged_other_rows(before, after, c1_change_keys):
    left, right = deepcopy(before), deepcopy(after)
    for doc in (left, right):
        row = c1(doc)
        for key in c1_change_keys:
            del row[key]
    if left != right:
        raise ValueError("a C1-independent or non-pointer field changed")


def main():
    original_freeze_ref = pin(ROOT / "FREEZE.json", ORIGINAL)
    original = read(original_freeze_ref["path"])
    for key in ("public", "truth", "native_ready", "native_code", "truth_code", "builder"):
        verify_pin(original[key])
    public = read(original["public"]["path"])
    truth = read(original["truth"]["path"])
    ready = read(original["native_ready"]["path"])
    old_pub, old_truth = c1(public), c1(truth)
    old_asset, old_native = old_pub["asset"], old_pub["native"]
    for leaf in ("assets", "native"):
        (RECOVERY / leaf).mkdir(parents=True)
    proof_inputs = save(RECOVERY / "PLAN.json", {
        "original_freeze": original_freeze_ref, "old_c1_asset": old_asset, "old_c1_native": old_native,
        "observed_old_gate": pin(PARITY),
        "only_change": "C1 original native quad polygon representation to already-read native loop triangle rows",
        "other_assets": {k: v for k,v in ready["assets"].items() if k != "C1"},
        "pinned_blender": pin(BLENDER, BLENDER_PIN),
        "native_worker": pin(HERE / "c1_native.py"), "original_native_readback": original["native_code"],
    })
    initial = read(proof_inputs["path"])
    for ref in (old_asset, old_native, *initial["other_assets"].values()):
        verify_pin(ref)
    written = blender("generate", proof_inputs)
    new_asset = pin(RECOVERY / "assets/C1.blend")
    reopened = blender("reopen", proof_inputs)
    new_native = pin(RECOVERY / "native/C1.json")
    verify_pin(new_asset)
    for ref in (old_asset, old_native, *initial["other_assets"].values(), original_freeze_ref,
                original["public"], original["truth"], original["native_ready"]):
        verify_pin(ref)
    before, after = read(old_native["path"]), read(new_native["path"])
    for key in ("frame", "scale", "subframe", "geometry", "objects"):
        if before[key] != after[key]:
            raise ValueError("C1 original geometry data drift: " + key)
    if Path(after["asset"]).resolve() != Path(new_asset["path"]).resolve() or not after["background"]:
        raise ValueError("no independent reopened C1 geometry")
    old_encoding = read(RECOVERY / "ENCODING_BEFORE.json")
    new_encoding = read(RECOVERY / "ENCODING_AFTER.json")
    for n in before["objects"]:
        old, new = old_encoding[n], new_encoding[n]
        row = before["objects"][n]
        if (old["vertices"], old["polygons"], old["loops"], old["polygon_loop_counts"]) != (8, 6, 24, [4]):
            raise ValueError("C1 original encoding differs")
        if (new["vertices"], new["polygons"], new["loops"], new["polygon_loop_counts"]) != (8, 12, 36, [3]):
            raise ValueError("C1 new encoding differs")
        if new["polygons_by_native_vertex_row"] != row["triangles"]:
            raise ValueError("C1 rebuilt surface differs from original ordered loop triangles")
    old_score = local_cuboid(before["objects"])
    new_score = local_cuboid(after["objects"])
    if old_score != new_score or any(old_truth[key] != val for key,val in new_score.items()):
        raise ValueError("C1 referent or all independent exact distances changed")
    public2, truth2 = deepcopy(public), deepcopy(truth)
    c1(public2).update(asset=new_asset, native=new_native, native_snapshot=new_native)
    c1(truth2).update(asset=new_asset, native=new_native)
    unchanged_other_rows(public, public2, ("asset", "native", "native_snapshot"))
    unchanged_other_rows(truth, truth2, ("asset", "native"))
    public_ref = save(RECOVERY / "PUBLIC.json", public2)
    truth_ref = save(RECOVERY / "TRUTH.json", truth2)
    ready2 = deepcopy(ready)
    ready2["assets"]["C1"] = new_asset
    ready2["native"]["C1"] = new_native
    ready2["c1_only_recovery"] = {"saved": written, "separately_reopened": reopened,
                                  "old_native_ready": original["native_ready"]}
    ready_ref = save(RECOVERY / "NATIVE_READY.json", ready2)
    coverage = pin(RECOVERY / "NATIVE_TRIANGLE_FORMAL_SOURCES.json")
    check = save(RECOVERY / "SURFACE_DIFF.json", {
        "status": "pass", "only_case": "C1", "original_change_trigger": initial["observed_old_gate"],
        "cause": "Original 049 static acquisition demands native triangular polygons, not only evaluated loop triangles.",
        "old_asset": old_asset, "new_asset": new_asset, "old_native": old_native, "new_native": new_native,
        "exact_local_and_world_f64_rows": True, "exact_original_triangle_row_order": True, "boxes_coplanar_and_closed": True,
        "visibility_and_transform_equal": True, "frame_units_prompt_and_referent_same": True,
        "all_pair_distance_squared_values_equal": True, "all_other_case_and_preflight_pointers_equal": True,
        "old_encoding": pin(RECOVERY / "ENCODING_BEFORE.json"), "new_encoding": pin(RECOVERY / "ENCODING_AFTER.json"),
        "all_formal_sources_native_triangle_encoding": coverage,
        "geometry_model_turns": 0,
    })
    freeze_ref = save(RECOVERY / "FREEZE.json", {
        **original, "public": public_ref, "truth": truth_ref, "native_ready": ready_ref,
        "c1_only_recovery": {"plan": proof_inputs, "verification": check, "original_freeze": original_freeze_ref,
                             "recovery_script": pin(__file__), "native_recovery_worker": initial["native_worker"]},
    })
    print(freeze_ref)


if __name__ == "__main__":
    main()
