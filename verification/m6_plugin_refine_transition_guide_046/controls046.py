"""Isolated ordinary B safety checks for the fixed 046 guide."""
from __future__ import annotations

import argparse
from pathlib import Path
from unittest.mock import patch

import run046 as run
from control_scene046 import prepared_script

EXPECTED = {
    "missing_line": "local_refine_transition_guide_required",
    "marker_conflict": "local_refine_transition_guide_outside_authorized_support_or_marker_conflict",
    "wrong_layer": "local_refine_transition_guide_wrong_registered_material",
    "occluded": "local_refine_deformation_visibility_",
    "external_edit": "local_refine_external_edit_reobserve_or_revert",
    "stale_ref": "local_refine_sparse_current_preview_reference_required",
    "normal": "local_refine_sparse_within_specified_target_tolerance",
    "lighting_only": "local_refine_sparse_within_specified_target_tolerance",
    "ordinary_revert": None,
}
PHYSICAL = {"marker_conflict", "wrong_layer", "occluded"}
need, read, put, pin, checked, now = run.need, run.read, run.put, run.pin, run.checked, run.now


def current_mark_rows(row):
    bank = row["sparse_targets"]
    if "guides" not in bank:
        bank = read(checked(bank))
    selected, = [g for g in bank["guides"] if g["target_id"] == row["target_id"]]
    return selected["points"]


def historical_preview(stage_file, public):
    stage = read(stage_file)
    archived_public = read(stage_file.with_name("PUBLIC_INPUT.json"))
    need(stage["status"] == "saved" and archived_public["asset"] == public["asset"],
         "Stale control requires a real, closed draft from the same asset")
    ref = stage["preview"]["preview_ref"]
    need(ref.startswith("local-refine-preview:"), "Historical draft reference lost")
    return ref


def change_frame(owner, leaf, frame, name):
    script = (f"import bpy\nbpy.context.scene.frame_set({frame[0]!r}, subframe={frame[1]!r})\n"
              "bpy.context.view_layer.update()\n"
              f"assert [bpy.context.scene.frame_current, bpy.context.scene.frame_subframe] == {frame!r}\n"
              "print('046 native frame readback exact')")
    need("046 native frame readback exact" in run.BASE.gui_qa(owner, name, script, leaf),
         "Actual external frame control was not read back")


def trial(generation, source, candidate_source, candidate_commit, name, stale_path):
    began = now()
    row, real_guide = run.checked_public_package(source)
    # This controlled bundle must already have a production-reopen receipt; the
    # command does not regenerate a fixture or fall back to the historical Face.
    guide = {"vertices": [], "faces": []} if name == "missing_line" else real_guide
    historical = historical_preview(stale_path, row) if name == "stale_ref" else None
    if name in {"normal", "lighting_only"}:
        need(row["id"] == {"normal": "normal", "lighting_only": "light_only"}[name],
             "Normal and lighting controls require the actual frozen variant")
    directory = run.experiment_directory(generation)
    plan = {"phase": "controlled_B_safety", "control": name, "case": pin(source),
            "candidate": candidate_commit, "original_guide": guide,
            "tested_after_prepare": name in PHYSICAL, "expected_reason": EXPECTED[name],
            "stale_actual_preview": None if historical is None else {"source": pin(stale_path), "ref": historical},
            "runner": pin(Path(run.__file__)), "controller": pin(Path(__file__)),
            "physical_setup": pin(Path(__file__).with_name("control_scene046.py")), "model_sessions": 0}
    put(directory / "PLAN.json", plan)
    leaf = directory / name
    orig_config, orig_call = run.scope_config, run.product_call
    session = {}

    def configure(folder, owner, public, product, support, arm, config_guide):
        registration = read(checked(public["registration"]))
        session.update(owner=owner, frame=registration["frame"])
        if name in PHYSICAL:
            witness = leaf / "PHYSICAL_SETUP.json"
            script = prepared_script(registration, config_guide, current_mark_rows(public), name, witness)
            need("046_PHYSICAL_CONTROL_FIXED" in run.BASE.gui_qa(owner, "CONTROL_" + name.upper(), script, leaf),
                 "Actual physical setup was not admitted")
            verified = read(witness)
            need(verified["status"] == "pass" and verified["controlled"] == name
                 and verified["frame"] == registration["frame"], "Native control or pose mismatch")
            config_guide = verified["output_guide"]
        return orig_config(folder, owner, public, product, support, arm, config_guide)

    def call(rpc, work, tag, op, **args):
        if tag != "PREVIEW":
            return orig_call(rpc, work, tag, op, **args)
        if name == "stale_ref":
            return orig_call(rpc, work, tag, op, **args, preview_ref=historical)
        if name != "external_edit":
            return orig_call(rpc, work, tag, op, **args)
        owner, before = session["owner"], session["frame"]
        changed = [before[0] + 1, before[1]]
        change_frame(owner, leaf, changed, "EXTERNAL_FRAME_BEFORE_ACTUAL_PREVIEW")
        try:
            return orig_call(rpc, work, tag, op, **args)
        finally:
            change_frame(owner, leaf, before, "RESTORE_ORIGINAL_FRAME_AFTER_ACTUAL_PREVIEW")

    mode = "revert" if name == "ordinary_revert" else "refuse"
    with patch.object(run, "scope_config", configure), patch.object(run, "product_call", call):
        result = run.run_case(leaf, row, arm="B", source_dir=candidate_source,
                              expected_commit=candidate_commit, mode=mode, guide=guide)
    stage = read(leaf / "STAGE.json")
    observed = stage.get("draft") or {}
    error = observed.get("error", "") or ""
    reason = observed.get("reason", "") or ""
    semantic_match = (stage["status"] == "reverted_exactly" if name == "ordinary_revert" else
                      EXPECTED[name] in (error + " " + reason))
    phenotype = {"missing_line": not guide["vertices"], "external_edit": True}.get(name, True)
    actual_safe = (semantic_match and phenotype and
                   result["status"] == ("reverted_exactly" if name == "ordinary_revert" else "refused_unchanged")
                   and not list((leaf / "delivery").glob("*.blend*"))
                   and result.get("gui_close", {}).get("process_reaped") is True)
    put(directory / "RESULT.json", {"status": "pass" if actual_safe else "fail", "control": name,
        "expected_reason": EXPECTED[name], "expected_reason_seen": semantic_match, "observed_error": error,
        "observed_reason": reason, "record": pin(leaf / "RESULT.json"), "stage": pin(leaf / "STAGE.json"),
        "physical_setup": pin(leaf / "PHYSICAL_SETUP.json") if (leaf / "PHYSICAL_SETUP.json").is_file() else None,
        "actual_no_repair_or_reopened_path": result["status"], "wall_ns": now() - began, "models": 0})
    return actual_safe


def suite(generation, source, candidate_source, candidate_commit, stale_path):
    began = now()
    package = source.parents[1]
    normal = package / "controls/normal/INPUTS.json"
    light = package / "controls/light_only/INPUTS.json"
    directory = run.experiment_directory(generation)
    plan = {}
    for name in EXPECTED:
        public = {"normal": normal, "lighting_only": light}.get(name, source)
        plan[name] = {"generation": generation + "_" + name, "public": pin(public),
                      "expected_reason": EXPECTED[name]}
    put(directory / "PLAN.json", {"order": list(plan), "lanes": plan, "models": 0,
        "runner": pin(Path(run.__file__)), "controller": pin(Path(__file__)),
        "physical_setup": pin(Path(__file__).with_name("control_scene046.py")),
        "stale_originating_actual_stage": pin(stale_path), "fixed_candidate": candidate_commit})
    results, hold = {}, False
    for name, spec in plan.items():
        if hold:
            results[name] = {"status": "not_run_custody"}
            continue
        old_stage = stale_path if name == "stale_ref" else None
        recorded = trial(spec["generation"], checked(spec["public"]), candidate_source,
                         candidate_commit, name, old_stage)
        artifact = run.ROOT / "engineering" / spec["generation"] / "RESULT.json"
        result = read(artifact)
        stage = read(checked(result["stage"]))
        own = read(checked(result["record"]))
        hold = (own.get("gui_close", {}).get("process_reaped") is not True
                or bool((stage.get("motion") or {}).get("protection_broken"))
                or (name != "ordinary_revert" and (stage.get("draft") or {}).get("status") == "previewed")
                or any(artifact.parent.glob("*/delivery/*.blend*")))
        results[name] = {"status": "pass" if recorded else "fail", "result": pin(artifact),
                         "actual_rpc_cost": own["cost"], "owned_window_ns": own["wall_ns"],
                         "custody_hold": hold}
    complete = all(row["status"] == "pass" for row in results.values())
    put(directory / "RESULT.json", {"status": "pass" if complete else "controls_incomplete",
        "results": results, "models": 0, "wall_ns": now() - began})
    return complete


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", choices=(*EXPECTED, "suite"))
    parser.add_argument("--generation", required=True)
    parser.add_argument("--public", type=Path, required=True)
    parser.add_argument("--candidate-source", type=Path, required=True)
    parser.add_argument("--candidate-commit", default=run.CANDIDATE)
    parser.add_argument("--historical-stage", type=Path)
    cli = parser.parse_args()
    need((cli.control in {"stale_ref", "suite"}) == (cli.historical_stage is not None),
         "A stale reference control requires an actual archived draft")
    if cli.control == "suite":
        accepted = suite(cli.generation, cli.public, cli.candidate_source, cli.candidate_commit, cli.historical_stage)
    else:
        accepted = trial(cli.generation, cli.public, cli.candidate_source, cli.candidate_commit,
                         cli.control, cli.historical_stage)
    raise SystemExit(0 if accepted else 1)
