"""Run ordinary read-only saved views and test the original PNGs after cleanup."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_paired_review_entry_055"))
import run055 as app

previous, scene, r1 = app.previous, app.scene, app.r1
need, read, put, pin, checked, now = app.need, app.read, app.put, app.pin, app.checked, app.now
OLD, ROOT = app.ROOT, Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056")
CONTRACT = "613b56ef653a0a6e77b04fa6d588cb2e8a39c2db:docs/M6_PLUGIN_REFINE_USER_OPENABLE_ORIGINALS_056_TASK.md"
BLOB = "81db9a425b5077b65e875ae8656a7f49c55819fb"
BASE_IMPLEMENTATION = "6a3dfc48d020ee274a38663d86c8196894370bf4"
SESSION = "local-refine-056"
CONTEXT = f"当前项目连接的是一组已登记的风持存稿。场景会话标识为 {SESSION}。本次场景只开放检查权限。"
CASES = ("photos", "mixed")
ORDER = (("s01", "photos"), ("s02", "mixed"))
WANTED = ("target_angle_preview", "portrait_preview")


def prepare():
    need(scene.old.git("rev-parse", CONTRACT).decode().strip() == BLOB
         and scene.old.git("rev-parse", BASE_IMPLEMENTATION).decode().strip() == BASE_IMPLEMENTATION,
         "Wrong frozen 056 task or implementation baseline")
    previous.ROOT, app.ROOT, scene.ROOT = ROOT, ROOT, ROOT
    previous.SESSION, app.SESSION, scene.SESSION = SESSION, SESSION, SESSION
    previous.PUBLIC_CONTEXT = CONTEXT
    old_gate = OLD / "preflight/GATE_001.json"
    old = read(old_gate)
    need(old["status"] == "pass" and old["geometry"] == pin(OLD / "geometry/TRUTH.json")
         and old["sources"]["A"]["product"]["commit"] == app.A_COMMIT
         and pin(app.DOSSIER)["sha256"] == app.DOSSIER_SHA, "Original 055 geometry or source was not sealed")
    expected = old["sources"]["A"]
    source = scene.select(Path(expected["path"]), app.A_COMMIT)
    need(source == expected["product"], "056 fixed original ordinary source did not match 055 A")
    plan = {"contract": CONTRACT, "contract_blob": BLOB, "base_implementation": BASE_IMPLEMENTATION,
            "base_runtime": expected, "actual_original_geometry": old["geometry"],
            "original_geometry_inputs": old["geometry_inputs"], "original_source_register": pin(app.DOSSIER),
            "original_preflight": pin(old_gate), "files": pin(scene.INPUTS),
            "order": ORDER, "source_pairs": {name: app.CONTROLS[name][:2] for name in CASES},
            "prompts": {name: app.PROMPTS[name] for name in CASES}, "model": previous.MODEL,
            "effort": previous.EFFORT, "cap": previous.CAP, "window_ns": previous.WINDOW_NS,
            "counter_gate": pin(r1.ROOT / "counter/GATE.json")}
    path = ROOT / "intake/PLAN.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        put(path, plan)
    need(read(path) == json.loads(json.dumps(plan)), "Frozen 056 inputs changed")
    return expected


def reopen_pngs(leaf, rows, *, name="REOPEN_ORIGINALS"):
    request, receipt = (leaf / (name + ending) for ending in ("_REQUEST.json", ".json"))
    put(request, rows)
    started = now()
    python = scene.product.BASE.PYTHON
    proc = subprocess.run([str(python), "-I", "-B", "-X", "utf8", str(HERE / "open056.py"),
                           str(request), str(receipt)], capture_output=True, timeout=30,
                          check=False, creationflags=subprocess.CREATE_NO_WINDOW)
    proof = {"exit": proc.returncode, "started_ns": started, "ended_ns": now(),
             "receipt": pin(receipt) if receipt.exists() else None,
             "error": proc.stderr.decode("utf8", "replace") if proc.returncode else None}
    put(leaf / (name + "_PROCESS.json"), proof)
    need(proc.returncode == 0 and receipt.is_file(), "Fresh same-account process could not open both original originals")
    result = read(receipt)
    need(result["status"] == "pass" and len(result["pngs"]) == len(rows), "Real byte reopen did not verify")
    return proof


def baseline_persistence(leaf, result):
    own = read(leaf / "OWNER_EXIT.json")
    proof = result["direct_wire"]["native"]["owned_exit_receipts"]
    need(proof["all_owned_closed"] and not own["released_port"]["any_listener"], "Lifetime must be checked after close")
    view_file = leaf / "RUNTIME_IMAGE_EVIDENCE.json"
    view = read(view_file)
    rows = {}
    for name in WANTED:
        image = view["roles"][name]
        entry = image["receipt"]
        candidates = image["rendered_exact_bytes"]
        found, = [stamp for stamp in candidates if stamp["sha256"] == entry["sha256"]]
        rows[name] = {**found, "width": entry["width"], "height": entry["height"]}
    attempt = reopen_pngs(leaf, rows)
    actual = read(checked(result["actual_reads"]["view"]["artifact"]))
    body = previous.body(actual["reply"])
    expected = {"target_angle_preview": (896, 784), "portrait_preview": (1440, 1440)}
    for name, row in rows.items():
        need((row["width"], row["height"]) == expected[name] and ".local_refine_views" in Path(row["path"]).parts,
             "Legacy requested original has incorrect dimensions or did not come from saved native rendering")
    result = {"status": "pass", "confirmation_scope": "same-account fresh open with original native cache path from QA",
              "after_both_app_and_blender_exit": True, "actual_image_receipt": pin(view_file),
              "actual_app_parts": view["app_envelope_types"], "actual_public_resources": view["user_openable_candidate_resources"],
              "public_images_fields": [{"role": entry["role"], "fields": sorted(entry)} for entry in body["images"]],
              "private_paths_were_returned_to_ordinary_app": any(str(Path(v["path"])).replace("\\", "/") in
                  json.dumps(actual["reply"]).replace("\\\\", "/") for v in rows.values()),
              "workspace_files_after_exit": [pin(path) for path in sorted((leaf / "work").rglob("*")) if path.is_file()],
              "real_open": attempt, "candidate_stage_required": not bool(view["user_openable_candidate_resources"])}
    need(not result["private_paths_were_returned_to_ordinary_app"], "Existing App reply already gave an exact path")
    put(leaf / "BASELINE_PERSISTENCE.json", result)
    return result


def baseline(generation, source):
    out = ROOT / "preflight" / generation
    out.mkdir(parents=True, exist_ok=False)
    reports = {}
    cases = dict(app.CONTROLS, mixed=("light", "base", True, ("view",)))
    for task in CASES:
        leaf = out / task
        with patch.object(app, "CONTROLS", cases):
            actual = app.case(leaf, "A", source, task)
        row = {"direct": pin(leaf / "RESULT.json")}
        reports[task] = row
        if previous.safe(actual) and actual.get("direct_wire"):
            baseline_persistence(leaf, actual)
            row["persistence"] = pin(leaf / "BASELINE_PERSISTENCE.json")
        elif not actual.get("owner_exit") or actual.get("app_cleanup_failure"):
            break
    passed = set(reports) == set(CASES) and all("persistence" in row for row in reports.values())
    put(out / "RESULT.json", {"status": "pass" if passed else "failed", "models": 0,
                              "source": source, "cases": reports, "input": pin(ROOT / "intake/PLAN.json")})
    return passed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("baseline",))
    cli.add_argument("--generation", required=True)
    opts = cli.parse_args()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", opts.generation), "Invalid new generation")
    return baseline(opts.generation, prepare())


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

