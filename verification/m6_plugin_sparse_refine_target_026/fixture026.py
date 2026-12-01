"""Freeze and publish split public/private 026 inputs from real Blender documents."""
from __future__ import annotations

import argparse

import json
import os
from pathlib import Path

import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_dent_measure_and_view_023"))
from measure_fixture import BLENDER, BLENDER_SHA, copy, details, make_reference, pin, read, write

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026").resolve()
FACE = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-CHANGE-025").resolve()
BANK = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-MEASURE-AND-VIEW-023/measurement_assets_002").resolve()
YUNHEX = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-FIRST-REPLY-019/fixtures/yunhex").resolve()
FIXTURE_SOURCE = FACE / "candidate" / "src"
CONTRACT = "24d3591726119d31c8b4d7983d37d38f5df8f0ac:docs/M6_PLUGIN_SPARSE_REFINE_TARGET_026_TASK.md"
SUPPORT = {"read_radius_mm":18., "tolerance_mm":.10, "lateral_limit_mm":.15, "evidence_error_mm":.003}
REFERENCE_SHA = "a3aba3c729ec43dfd3eec7ff8ea5f433511b4e0552ff5ddb6bb0c90020859eae"
FACE_ID = "Face-018-approved-baked-main-skin"
YUNHEX_ID = "Yunhex-019-approved-posed-main-skin"
HOLDOFF = {
    "criterion": "One real moderate whole-reference trial must leave no axial residual or excess >0.105 mm on all originally damaged writable vertices and registered anchor, with contact/flip/hard protection passing.",
    "landmark_rays": "Approved native source triangle 37742 and the actual incoming Camera 01 ray; immutable two-view transform orientation checked against 019.",
    "normal": "Exact original, controls are never compared to another file's suggested target positions.",
    "tolerances": {"metrological_error_mm": .003, "healthy_band_mm": .105, "target_pixel_halfwidth": .5,
                   "target_quantization_px": .125, "normal_movement_mm": .003},
    "scoring_rule": "Exclude all vertices of the listed target triangles for the conservative unmarked denominator.",
    "resource_ceiling": {"allowed_product_strokes_per_condition":1, "independent_background_workers_concurrent_maximum":2,
                        "private_blender_attempt_seconds":100, "fixed_radius_mm":8.5, "fixed_moderate_cap_mm":1.02}}


def safe_pin(info):
    result = pin(info["path"])
    assert result == info
    return result


def readonly_blender(folder, source, lane, job):
    folder.mkdir()
    request = {"input": source["path"], "input_sha": source["sha256"], "lane": lane,
               "base_source": str(FIXTURE_SOURCE), **job}
    request_pin = write(folder / "REQUEST.json", request)
    code = pin(HERE / "fixture_native026.py")
    argv = [str(BLENDER), "--background", "--factory-startup", "--disable-autoexec", "-t", "2",
            source["path"], "--python-exit-code", "43", "--python", code["path"], "--", request_pin["path"]]
    launch_ns = time.perf_counter_ns()
    with tempfile.TemporaryDirectory(prefix="blender_", dir=folder) as tmp, (folder/"PROCESS.log").open("xb") as log:
        environment = {k:v for k,v in os.environ.items()
                       if not k.upper().startswith(("BLENDER_", "BLENDERMCP_", "PYTHON"))}
        for key in ("APPDATA", "LOCALAPPDATA", "BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS",
                    "BLENDER_USER_DATAFILES", "BLENDER_USER_EXTENSIONS", "TMP", "TEMP"):
            location = Path(tmp) / key.lower()
            location.mkdir()
            environment[key] = str(location)
        blender = subprocess.Popen(argv, cwd=folder, env=environment, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        terminated = False
        try:
            blender.wait(timeout=100)
        except subprocess.TimeoutExpired:
            blender.kill()
            blender.wait(timeout=8)
            terminated = True
    process = write(folder/"PROCESS.json", dict(pid=blender.pid, exit_code=blender.returncode,
                    wall_ns=time.perf_counter_ns()-launch_ns, process_reaped=blender.poll() is not None,
                    force_terminated=terminated, profile_removed=not Path(tmp).exists(),
                    argv=argv, script=code, request=request_pin, log=pin(folder/"PROCESS.log")))
    if blender.returncode:
        raise RuntimeError(f"Native input qualification stopped at {folder/'PROCESS.log'}")
    result = read(folder/"NATIVE.json")
    assert result["pid"] == blender.pid and result["source_sha256"] == source["sha256"] and result["source_unchanged"]
    return dict(proof=pin(folder/"NATIVE.json"), arrays=pin(folder/"NATIVE.npz"), process=process)


def publish(root, lane, source, record, visual_config, guide_folder):
    public = root / "public" / lane
    public.mkdir(parents=True)
    asset = copy(source, public/"Scene.blend")
    observed = details(record)
    assert observed["source_sha256"] == asset["sha256"]
    visual = write(public/"VISUAL.json", visual_config)
    registration = write(public/"REGISTRATION.json", observed["registration"])
    current = write(public/"NO_REFERENCE.json", {**SUPPORT, "reference":None})
    sparse = copy(pin(guide_folder/"SPARSE_TARGETS.json"), public/"SPARSE_TARGETS.json") if guide_folder else None
    status = dict(id=lane, asset=asset, registration=registration, visual=visual,
                  sparse_targets=sparse, current_only=current, base_geometry_sha256=observed["geometry_sha256"],
                  registered_writable_vertices=len(observed["registration"]["transition_vertices"]),
                  original_brush_active_vertices=observed["support"])
    write(root/f"PUBLIC_{lane.upper()}.json", status)
    return status


def face(root):
    private = root/"truth_private"/"face"
    private.mkdir(parents=True)
    row = read(FACE/"face_engineering_001/FROZEN.json")["row"]
    old = safe_pin(row["asset"])
    reference_measure = safe_pin(row["measurement"])
    prior_before = safe_pin(row["before_native"]["arrays"])
    ref_native = safe_pin(row["scoring_normal_native"]["arrays"])
    visual = read(safe_pin(row["visual"])["path"])
    native_reg = read(safe_pin(row["registration"])["path"])
    options = dict(same_source_identity=FACE_ID, registration=native_reg, visual=visual,
                   marker_offsets_mm=[-2.5, 2.5], fraction=.25, truth_arrays=ref_native["path"])
    write(private/"FROZEN.json", dict(contract=CONTRACT, lane="face", source=old, prior_before=prior_before, reference=ref_native,
          marker_rule="Center native ray plus nearest visible strictly interior triangle centroid to each predeclared horizontal offset, active envelope >0.005 at all corners. Proposed motion is 1/4 of positive axial displacement toward isolated same-source healthy point. Healthy shape remains out of reach under one stroke.",
          endpoint_rule=HOLDOFF, marker_offsets_mm=options["marker_offsets_mm"], fraction=.25,
          source_freeze=pin(FACE/"face_engineering_001/FROZEN.json")))
    guide_folder = private/"reopen_input"
    captured = readonly_blender(guide_folder, old, "face", options)
    with np.load(prior_before["path"], allow_pickle=False) as prior, np.load(captured["arrays"]["path"], allow_pickle=False) as now:
        assert np.array_equal(prior["world"], now["world"]) and np.array_equal(prior["triangles"], now["triangles"])
    publish(root, "face", old, captured, visual, guide_folder)
    write(private/"PRIVATE.json", dict(id="face", native_before=captured,
          score_truth=ref_native, full_reference_measure=reference_measure,
          face_bound="A convex barycentric point cannot move more than 1.020 mm if each support vertex cannot.",
          valid_target_intent=details(captured)["guide_evidence"]))


def yunhex_config(anchor, old):
    camera = {k: v["camera"] for k, v in old["facts"]["views"].items()}
    target = anchor["anchor"]["reference"]["point_world"]
    # Product studio uses the source pose directions. Requested local magnification
    # increases sampling while preserving the pose and source pixel mapping.
    def angles(camera):
        matrix = np.asarray(camera["matrix_world"])
        return matrix[:3, 2].tolist(), matrix[:3, 1].tolist()
    views = {}
    for role, k in (("front", "front"), ("target_angle", "oblique"), ("portrait", "front")):
        back, up = angles(camera[k])
        if role == "portrait":
            native = camera[k]
            rotation = np.asarray(native["matrix_world"])
            frame_center = (rotation[:3, 3] - .5 * rotation[:3, 2]).tolist()
            views[role] = {"target":frame_center, "back":back, "up":up, "scale":native["ortho_scale"], "crop":None}
        else:
            views[role] = {"target":target, "back":back, "up":up, "scale":.077, "crop":[200,200,1240,1240]}
    return {"size":1440, "views":views, "sides":{"screen_left":"character_right","screen_right":"character_left"}}


def holdout(root):
    private = root/"truth_private"/"holdout"
    private.mkdir(parents=True)
    # Richie is considered only on trusted input geometry; 019 Yunhex has denser
    # native cheek support in a qualified same-pose independent source.
    richie_row = read(BANK/"FROZEN_DESIGN.json")["richie"]["region"]
    richie = readonly_blender(private/"richie_input_qualification", pin(BANK/"richie"/"s40"/"Scene.blend"), "richie",
                              dict(same_source_identity="Richie-019-approved-posed-main-skin",
                                   registration_source=richie_row))
    richie_data = details(richie)
    assert richie_data["support"] == 3
    registration_source = pin(YUNHEX/"anchor_001"/"APPROVED_ANCHOR.json")
    anchor = read(registration_source["path"])
    approved = safe_pin(anchor["approved_source"])
    assert approved["sha256"] == REFERENCE_SHA
    previous_views = pin(YUNHEX/"run_002"/"read_reference"/"RESULT.json")
    visual = yunhex_config(anchor, read(previous_views["path"]))
    regions = dict(lower_lid=[[324,300],[334,304],[350,306],[367,305],[384,302],[396,299]],
                   other_eye=[196,271,288,322], transition=[337,318,410,403])
    damage = dict(base_amplitude_mm=.94, tilt=.33, tilt_halfwidth_mm=4.)
    write(private/"FROZEN.json", dict(contract=CONTRACT, lane="holdout", original_approved=approved,
          native_anchor=registration_source, native_view_receipts=previous_views, normality_and_limits=HOLDOFF,
          preselection=[dict(source="Richie original authorized region", eligibility="inadequate_nonzero_native_support",
                             independent_read=richie, active_vertices=3, original_target_triangle=richie_data["registration"]["source_triangle"]),
                        dict(source="Yunhex approved visible same pose from 019", eligibility="only_dense_independent_archive_considered_for_a_trial")],
          source_affecting_recipe=damage, registration_shape=regions, visual=visual,
          marker_rule="Anchor plus one closest other visible supported native triangle centroid 2.5 mm toward the inner cheek on screen, ranked before reading truth. Negative normal and holdout guides remain separate.",
          marker_offsets_mm=[-2.5], healthy_barycentric_fraction=1.))
    cfg = dict(same_source_identity=YUNHEX_ID, registration_source=anchor, holdout_regions=regions,
               visual=visual, damage_topology=damage, marker_offsets_mm=[-2.5], fraction=1.)
    matching_normal = copy(approved, private/"Reference.blend")
    pristine = readonly_blender(private/"reopen_reference", matching_normal, "holdout", cfg)
    export = make_reference(private, matching_normal, pristine)
    match_measure = write(private/"MEASUREMENT.json", dict(**SUPPORT, reference=dict(
            path=export["path"], sha256=export["sha256"], source_blend=matching_normal["path"])))
    dent = private/"Current.blend"
    writer = readonly_blender(private/"write_holdout", matching_normal, "holdout",
                             {**cfg, "stage":"write_holdout", "output":str(dent), "owned_area":str(private)})
    dent = pin(dent)
    assert details(writer)["bake"]["saved_sha256"] == dent["sha256"]
    contact = details(writer)["bake"]["contact"]
    write(private/"QUALIFICATION.json", {"writer_motion_and_contact":details(writer)["bake"],
          "source_still_pinned":safe_pin(approved)})
    if contact["status"] != "pass":
        raise ValueError("Predeclared controlled dent failed the native contact/orientation qualification")
    captured = readonly_blender(private/"reopen_input", dent, "holdout", {**cfg, "truth_arrays":pristine["arrays"]["path"]})
    normal = readonly_blender(private/"reopen_normal", matching_normal, "normal", {**cfg, "truth_arrays":pristine["arrays"]["path"]})
    assert len({details(row)["pid"] for row in (pristine, writer, captured, normal)}) == 4
    with np.load(captured["arrays"]["path"], allow_pickle=False) as readback, np.load(writer["arrays"]["path"], allow_pickle=False) as produced:
        assert np.array_equal(readback["world"], produced["world"])
    publish(root, "holdout", dent, captured, visual, private/"reopen_input")
    publish(root, "normal", matching_normal, normal, visual, private/"reopen_normal")
    for lane, actual in (("holdout", captured), ("normal",normal)):
        lane_out = root/"truth_private"/lane
        lane_out.mkdir(exist_ok=True)
        write(lane_out/"PRIVATE.json", dict(id=lane, native_before=actual,
              score_truth=pristine["arrays"], full_reference_measure=match_measure, fit_criteria=HOLDOFF,
              valid_target_intent=details(actual)["guide_evidence"]))


def show(root, face_root):
    public = []
    for lane in ("face", "holdout", "normal"):
        source = face_root if lane == "face" else root
        public.append(read(source/f"PUBLIC_{lane.upper()}.json"))
    write(root/"PUBLIC_INPUTS.json", public)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("lane", choices=("face","holdout","publish"))
    cli.add_argument("--generation", default="fixture_026a")
    cli.add_argument("--face-generation")
    args = cli.parse_args()
    root = (ROOT/args.generation).resolve()
    assert root.parent == ROOT and pin(BLENDER)["sha256"] == BLENDER_SHA and FIXTURE_SOURCE.is_dir()
    root.mkdir(exist_ok=True, parents=True)
    if args.lane == "publish":
        face_root = (ROOT/(args.face_generation or args.generation)).resolve()
        assert face_root.parent == ROOT
        show(root, face_root)
    else:
        {"face":face, "holdout":holdout}[args.lane](root)


if __name__ == "__main__":
    main()
