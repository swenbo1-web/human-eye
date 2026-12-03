"""Supervise the fixed fresh Blender zero draft and optional ordinary mismatch proof."""
from pathlib import Path
from time import perf_counter_ns
import argparse
import os
import re
import shutil
import subprocess
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_yanyite_patch_060"))
import open060
import preflight060
import source060


ROOT = source060.ROOT.with_name("M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061")
PUBLIC = source060.ROOT / "annotation_001/frozen_public/INPUTS.json"
CONTRACT = "4b2b8af0387ebee56c436b5d3eaccbe47b3581f1:docs/M6_PLUGIN_REFINE_YANYITE_SURFACE_DETAIL_061_TASK.md"
VISUAL = source060.ROOT / "annotation_001/VISUAL.json"
need, pin, read, put = source060.need, source060.pin, source060.read, source060.put


def own_dir(phase, name):
    need(re.fullmatch(r"[a-z][a-z0-9_]+", name), "Invalid exclusive raw generation")
    work = ROOT / phase / name
    work.mkdir(parents=True, exist_ok=False)
    return work


def blender(job, work, stem, timeout=240):
    script = HERE / stem
    script_pin = pin(script)
    shutil.copyfile(script, work / "RUNNER_SOURCE.py")
    put(work / "RUNNER_SOURCE.json", {"executed": script_pin, "copy": pin(work / "RUNNER_SOURCE.py"),
                                      "controller": pin(Path(__file__))})
    job_path = work / "JOB.json"
    put(job_path, {**job, "runner_sha256": script_pin["sha256"]})
    cmd = [str(open060.BLENDER), "-b", "--factory-startup", "--disable-autoexec", job["input"],
           "--python-exit-code", "1", "--python", str(script), "--", str(job_path)]
    t0 = perf_counter_ns()
    forced = False
    with (work / "STDOUT.txt").open("xb") as stdout, (work / "STDERR.txt").open("xb") as stderr:
        with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, cwd=work,
                              env={**os.environ, "BLENDER_USER_RESOURCES": str(work / "blender_profile")},
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            put(work / "SPAWN.json", {"pid": proc.pid, "command": cmd, "created_ns": t0})
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                forced = True
                proc.kill()
                code = proc.wait(timeout=10)
    closed = {"exit_code": code, "forced": forced, "wall_ns": perf_counter_ns()-t0, "pid": proc.pid}
    put(work / "CLOSED.json", closed)
    need(pin(script) == script_pin, "Executable Blender source changed while owned process was active")
    return code == 0 and not forced


def zero(generation, plan, plan_sha):
    work = own_dir("research", generation)
    source = source060.selected_source()
    current = source060.headers()["current"]
    plan_pin = pin(plan)
    need(plan_pin["sha256"] == plan_sha and Path(plan).resolve().is_relative_to(ROOT.resolve()), "Unapproved plan location or digest")
    raw_input = work / "current.blend"
    shutil.copyfile(current["path"], raw_input)
    put(work / "PLAN.json", {"contract": CONTRACT, "method": plan_pin, "input": current,
                             "product": source, "visual": pin(VISUAL), "activations": 0, "models": 0})
    job = {"input": str(raw_input), "source_sha256": current["sha256"], "plan": str(Path(plan).resolve()),
           "plan_sha256": plan_sha, "visual": str(VISUAL), "product": str(source060.SOURCE), "phase": "zero"}
    completed = blender(job, work, "derive061.py")
    need(pin(Path(current["path"])) == current and pin(raw_input)["sha256"] == current["sha256"], "Input bytes changed")
    return completed


def native_refusal(generation, derived_path, derived_sha):
    work = own_dir("ordinary", generation)
    source = source060.selected_source()
    asset = pin(derived_path)
    need(asset["sha256"] == derived_sha and Path(derived_path).resolve().is_relative_to(ROOT.resolve()), "Unexpected private zero derivative")
    row, _ = source060.old.checked_public_package(PUBLIC)
    original_pin = row["asset"]
    row["asset"] = asset
    row["id"] = "yanyite_061_zero_refined_control_mapping"
    old = source060.old
    old.ROOT, old.CONTRACT, old.SESSION = ROOT, CONTRACT, "local-refine-061"
    put(work / "PLAN.json", {"contract": CONTRACT, "ordinary_product": source, "zero_derivative": asset,
                             "old_registration": row["registration"], "original_asset": original_pin,
                             "models": 0, "preview_or_write_requests": 0})
    with patch.object(old, "stage", preflight060.read_stage):
        outcome = old.run_case(work / "A", row, arm="A", source_dir=source060.SOURCE,
                               expected_commit=source060.COMMIT, mode="read_only", guide=None)
    stage = read(work / "A/STAGE.json")
    detail = stage.get("scope", {}).get("error")
    native_reason = bool(detail and ("approved_source_face_mismatch" in detail or "control_mapping_unproven" in detail
                                     or "native_indices_changed" in detail or "native_triangles_do_not_correspond" in detail))
    ok = (outcome["status"] == "bind_refused_unchanged" and stage.get("native_state_unchanged") is True
          and native_reason and outcome.get("gui_close", {}).get("status") == "pass")
    put(work / "RESULT.json", {"status": "pass" if ok else "incorrect_or_unresolved_ordinary_refusal",
                              "ordinary": pin(work / "A/RESULT.json"), "actual_error": detail,
                              "models": 0, "preview_or_write_requests": 0})
    return ok


def detail_or_reopen(phase, generation, asset, asset_sha, authorization=None, authorization_sha=None):
    work = own_dir("research", generation)
    asset = asset.resolve(strict=True)
    asset_pin = pin(asset)
    need(asset.is_relative_to(ROOT.resolve()) and asset_pin["sha256"] == asset_sha, "Unexpected private Blender input")
    source = source060.selected_source()
    job = {"input": str(asset), "source_sha256": asset_sha, "visual": str(VISUAL),
           "product": str(source060.SOURCE), "phase": phase}
    if phase in {"detail", "foreground"}:
        authorization = authorization.resolve(strict=True)
        qualification = pin(authorization)
        need(authorization.is_relative_to(ROOT.resolve()) and qualification["sha256"] == authorization_sha,
             "Unapproved qualification receipt")
        if phase == "detail":
            job.update(zero_qualification=str(authorization), zero_qualification_sha256=authorization_sha)
        else:
            job.update(lineage=str(authorization), lineage_sha256=authorization_sha)
    else:
        qualification = None
    put(work / "PLAN.json", {"contract": CONTRACT, "input": asset_pin, "product": source,
                             "phase": phase, "visual": pin(VISUAL), "authorization": qualification, "models": 0})
    passed = blender(job, work, "derive061.py", timeout=300)
    return passed and read(work / "RESULT.json")["status"] in {
        "saved_requires_independent_cold_toggle", "independent_cold_toggle_pass", "same_source_images_read_only",
        "foreground_first_layer_control_pass"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="phase", required=True)
    a = modes.add_parser("zero")
    a.add_argument("generation")
    a.add_argument("plan", type=Path)
    a.add_argument("plan_sha256")
    b = modes.add_parser("ordinary-refusal")
    b.add_argument("generation")
    b.add_argument("file", type=Path)
    b.add_argument("file_sha256")
    for name in ("detail", "reopen", "repeat_original", "foreground"):
        sub = modes.add_parser(name)
        sub.add_argument("generation")
        sub.add_argument("file", type=Path)
        sub.add_argument("file_sha256")
        if name in {"detail", "foreground"}:
            sub.add_argument("authorization", type=Path)
            sub.add_argument("authorization_sha256")
    opts = parser.parse_args()
    if opts.phase == "zero":
        passed = zero(opts.generation, opts.plan, opts.plan_sha256)
    elif opts.phase == "ordinary-refusal":
        passed = native_refusal(opts.generation, opts.file, opts.file_sha256)
    else:
        passed = detail_or_reopen(opts.phase, opts.generation, opts.file, opts.file_sha256,
                                  getattr(opts, "authorization", None), getattr(opts, "authorization_sha256", None))
    raise SystemExit(0 if passed else 1)
