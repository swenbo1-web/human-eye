"""Exercise the sparse eye-transition guide in ordinary owned Blender and stdio."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
from uuid import uuid4

import numpy as np

HERE = Path(__file__).resolve().parent
for sibling in ("m6_plugin_eye_surface_reconstruction_066", "m6_plugin_eye_surface_damage_discrimination_067"):
    sys.path.insert(0, str(HERE.parent / sibling))

import run066 as old
from run067 import apply_lamp_control
from fixture066 import need, pin, put, read


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068")
PRIOR = ROOT.with_name("M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066")
JOINT = ROOT.with_name("M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
CONTRACT = "d964a77e3cced5a69b11da112d210f94601dda30:docs/M6_PLUGIN_EYE_REFERENCE_GUIDED_TRANSITION_068_TASK.md"
CONTRACT_BLOB = "3a4486be4a6e286d1d5649ce879382962caf3ddf"
SESSION = "eye-transition-068"


def setup(source):
    old.ROOT = ROOT
    old.SESSION = SESSION
    old.set_source(source)


def qualification_inputs(wind_path, face_path, generation):
    path = ROOT / "intake" / generation
    path.mkdir(parents=True)
    baseline = PRIOR / "fixtures/frozen_002/inputs/PUBLIC.json"
    eye_settings = PRIOR / "geometry/SETTINGS_002.json"
    accepted = JOINT / "ordinary/candidate_001"
    previous = read(accepted/"RESULT.json")
    need(previous["status"] == "saved_verified", "052 real and independently reopened comparator absent")
    lanes = deepcopy(read(baseline)["lanes"])
    del lanes["face_wide"]
    lanes["wind"]["strength"] = "light"
    lanes["face_light"] = deepcopy(lanes["face_normal"])
    lanes["face_foreground"] = deepcopy(lanes["face_tight"])
    data = {"contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "normal_input_set": pin(baseline),
            "observation_settings": pin(eye_settings), "same_face_target_file_in_every_face_lane": pin(face_path),
            "same_wind_partial_protection_as_052": True, "wind_sparse_target_file": pin(wind_path),
            "real_052_comparator": pin(accepted/"RESULT.json"),
            "real_052_scene": pin(accepted/"delivery/lift-bounded-visibility-052.blend"),
            "real_066_face_baseline": pin(PRIOR/"ordinary/physical_002/face_tight/geometry/RESULT.json"),
            "quality_metrics": {"face_point_threshold_mm": .001, "face_repeat_mm": .003,
                                "face_area_tolerance_mm": .15, "wind_existing_registration_mm": .008},
            "trial_count_limit": 2,
            "trial_count_reason": "preview, inspect and restore first draft; reproduce exactly from same original before one save",
            "candidate_count_per_locus": 1, "lanes": lanes}
    return put(path/"INPUTS.json", data)


def configure(leaf, owner, support, source, identity, reg, optics, skin, guide, visible_only, strength):
    base = old.configure(leaf, owner, support, source, identity, reg, optics, skin, visible_only)
    prepared = read(base)
    prepared["local_refine"].update(eye_transition_guide=guide, trial_limits={"strengths": [strength], "attempts": 2})
    path = leaf/"ARMED_SPARSE_GUIDE.json"
    put(path, prepared)
    return path


def block_center(owner, leaf, reg, settings):
    base = np.asarray(reg["point_world"])
    direction = np.asarray(reg["view_direction_outward"])
    units = reg["units_m"]*1000
    center = base + 2.*direction/units
    half_u = np.asarray(settings["target"]["outer_axis"])*.28/units
    half_v = np.asarray(settings["target"]["down_axis"])*.23/units
    corners = [(center+a*half_u+b*half_v).tolist() for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
    old.base.gui_qa(owner, "PHYSICAL_FOREGROUND_CONTROL",
        "import bpy\nmesh=bpy.data.meshes.new('068 foreground probe')\n"
        f"mesh.from_pydata({corners!r}, [], [(0,1,2),(0,2,3)])\nmesh.update()\n"
        "cover=bpy.data.objects.new('068 foreground probe',mesh)\n"
        "bpy.context.scene.collection.objects.link(cover)\nbpy.context.view_layer.update()\nprint(len(mesh.polygons))\n", leaf)


def drive(leaf, rpc, owner, reg, lane, case, result):
    slot = old.Slot(leaf, rpc)
    tools = rpc.rpc("tools/list", {})["tools"]
    schema, = [entry for entry in tools if entry["name"] == old.older.TOOL]
    options = schema["inputSchema"]["properties"]
    need("assess_eye_transition" in options["op"]["enum"] and options["goal"]["enum"] == [old.INTENT],
         "Ordinary tool catalogue lacks the scoped guide operation")
    put(leaf/"TOOLS.json", tools)
    name = reg["object_name"]
    original = old.base.probe(owner, leaf, "NATIVE_BEFORE", name)
    if case == "face_light":
        apply_lamp_control(owner, leaf)
        need(old.base.probe(owner, leaf, "SAME_SHAPE_AFTER_LAMPS", name) == original, "Light controls changed source")
    region = slot.rpc.call("human_eye_scene_observe",
        {"session_id": SESSION, "response_detail": "full", "include_image": False,
         "query": {"mode": "source_region", "region": {"object": {"name": name},
                   "source_triangle_indices": [reg["source_triangle"]]},
                   "reference": {"name": name}, "requested_facts": ["surface_proximity"]}})
    put(leaf/"REAL_REGION.json", region)
    ref = region["region_ref"]
    args = {**old.base.scope_request(ref, reg), "goal": old.INTENT}
    bound, response = slot.ask("BOUND", "bind", **args)
    if response["isError"]:
        need(old.base.probe(owner, leaf, "NO_WRITE_AFTER_BIND_REFUSAL", name) == original,
             "Refused binder altered geometry")
        result.update(status="safe_bind_refusal", refusal=bound, reads_no_write=True)
        return
    need(bound["status"] == "bound", "Guide binder did not return an ordinary scope")
    scope_ref = bound["scope_ref"]
    strength = lane["strength"]
    measured, response = slot.ask("READ_GUIDE", "assess_eye_transition", scope_ref=scope_ref, strength=strength)
    need(not response["isError"] and measured["status"] == "assessed" and measured["writes"] == 0
         and measured["evaluated_geometry_sha256"] == bound["base_geometry_sha256"],
         "Read-only guide was not current, at the bound source, without writes")
    need(old.base.probe(owner, leaf, "AFTER_READ_GUIDE", name) == original, "Reading the guide changed geometry")
    result["guide_assessment"] = measured
    args = {"scope_ref": scope_ref, "edit": old.INTENT, "strength": strength}
    trial, envelope = slot.ask("FIRST_PREVIEW", "preview", **args)
    result["first_preview"] = trial
    if envelope["isError"] or trial.get("status") != "previewed":
        need(old.base.probe(owner, leaf, "NO_WRITE_AFTER_PREVIEW_REFUSAL", name) == original
             and not list((leaf/"delivery").glob("*.blend")), "Refused preview changed the original or made a file")
        result.update(status="safe_preview_refusal", technical_error=bool(envelope["isError"]))
        return
    active = old.base.probe(owner, leaf, "FIRST_REACHED_DRAFT", name)
    need(measured["draft_eligibility"] == "proposal_only" and active["evaluated"] != original["evaluated"]
         and active["base"] == original["base"], "No actual intact authored source under the guide draft")
    first_ref = trial["preview_ref"]
    readback, verified = slot.ask("REVIEW_FIRST", "review", preview_ref=first_ref)
    need(not verified["isError"] and readback["preview_ref"] == first_ref, "No actual verified same-shape review")
    result["first_review"] = readback
    normal = case in {"face_normal", "face_light", "face_foreground"}
    if readback["checks"]["status"] == "pass" and not normal:
        # Deliver photos through the same ordinary entry even before deciding to restore.
        first_images = leaf/"first_trial_images"
        first_images.mkdir()
        result["first_pictures"] = old.Slot(first_images, rpc).views(trial, "complete")
    restore, envelope = slot.ask("RESTORE_FIRST", "revert", preview_ref=first_ref)
    need(not envelope["isError"] and restore["base_evaluated_geometry_exact"]
         and old.base.probe(owner, leaf, "RESTORED_ORIGINAL", name) == original,
         "Actual rollback failed to recover original source before second trial")
    result["first_revert"] = restore
    if readback["checks"]["status"] != "pass" or normal:
        result.update(status="unexpected_control_trial_reverted" if normal else "required_checks_refused")
        return
    selected, envelope = slot.ask("EXACT_RECREATED_PREVIEW", "preview", **args)
    need(not envelope["isError"] and selected["status"] == "previewed"
         and all(selected[k] == trial[k] for k in ("base_geometry_sha256", "evaluated_geometry_sha256",
                    "shape_key_coordinate_sha256")), "Same fixture and sparse guide did not recreate exact trial bytes")
    result["preview"] = selected
    result["pictures"] = slot.views(selected, "complete") | slot.views(selected, "closeup")
    chosen = selected["preview_ref"]
    review, envelope = slot.ask("REVIEW_SELECTED", "review", preview_ref=chosen)
    need(not envelope["isError"] and review["checks"]["status"] == "pass"
         and review["evaluated_geometry_sha256"] == selected["evaluated_geometry_sha256"],
         "Review of same pictured shape failed required checks")
    result["review"] = review
    save, envelope = slot.ask("SAVE_SELECTED", "commit",
                              **old.base.commit_request(selected, review, "eye-transition-068-" + uuid4().hex))
    need(not envelope["isError"] and save["status"] == "saved" and save["preview_ref"] == chosen
         and save["evaluated_geometry_sha256"] == selected["evaluated_geometry_sha256"],
         "Ordinary tool did not save the exact photographed and reviewed preview")
    output = Path(save["path"]).resolve(strict=True)
    pinned = pin(output)
    need(output.parent == leaf/"delivery" and pinned["sha256"] == save["saved_sha256"]
         and list(output.parent.glob("*.blend")) == [output], "Wrong disk delivery")
    result.update(status="saved", save=save, delivery=pinned, live_native=active, baseline_native=original)


def start(generation, product_ref, public, case):
    began = perf_counter_ns()
    shared = read(public)
    lane = shared["lanes"][case]
    reg, optics = (read(old.checked(lane[key])) for key in ("registration", "visual"))
    skin = read(old.checked(shared["observation_settings"]))["wind" if case == "wind" else "face"]
    guide_ref = shared["wind_sparse_target_file" if case == "wind" else "same_face_target_file_in_every_face_lane"]
    guide = read(old.checked(guide_ref))
    source_product = read(product_ref)
    source = Path(source_product["path"])
    identity = source_product["product"]["identity"]
    setup(source)
    need(old.older.verify_product(source_product["product"]["commit"]) == source_product["product"],
         "Exact isolated Git product changed")
    asset = old.checked(lane["asset"])
    leaf = ROOT/"ordinary"/generation/case
    leaf.mkdir(parents=True, exist_ok=False)
    put(leaf/"PLAN.json", {"product": pin(product_ref), "frozen_batch": pin(public), "case": case,
                          "source": lane["asset"], "sparse_guide": guide_ref, "registration": lane["registration"],
                          "optics": lane["visual"], "strength": lane["strength"], "old_bounded_visible": case == "wind"})
    result = {"case": case, "variant": "sparse_guide", "status": "incomplete"}
    owner = None
    try:
        gui = old.base.load_owner()
        gui.ASSET_SHAS = {lane["asset"]["sha256"]: case}
        support = gui.prepare()
        owner = gui.Owned(leaf/"native", lane["asset"], support, {"cycle_id": ROOT.name, "status": "available",
                         "token": uuid4().hex})
        old.base.gui_qa(owner, "HOST_ADMISSION", f"import bpy\no=bpy.context.scene.objects[{reg['object_name']!r}]\n"
            "if o.mode != 'OBJECT':\n assert o==bpy.context.view_layer.objects.active\n bpy.ops.object.mode_set(mode='OBJECT')\n"
            "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(o.mode)\n", leaf)
        if case == "face_foreground":
            block_center(owner, leaf, reg, skin)
        config = configure(leaf, owner, support, source, identity, reg, optics, skin, guide,
                           case == "wind", lane["strength"])
        with old.r1.client(leaf/"production", config, identity) as rpc:
            drive(leaf, rpc, owner, reg, lane, case, result)
    except Exception:
        result.update(status="driver_failure", exception=traceback.format_exc())
    finally:
        if owner is not None:
            try:
                result["owned_close"] = old.r1.closed_owner(owner)
            except Exception:
                result.update(status="cleanup_failure", close_failure=traceback.format_exc())
        if result["status"] == "saved":
            try:
                result["reopen"] = old.reopened(leaf, config, identity, reg, result, owner)
                result["status"] = "saved_verified"
            except Exception:
                result.update(status="saved_but_unverified", reopen_failure=traceback.format_exc())
        need(pin(asset) == lane["asset"], "Immutable source file changed")
        result["wall_ns"] = perf_counter_ns()-began
        put(leaf/"RESULT.json", result)
    print({"case": case, "state": result["status"], "seconds": result["wall_ns"]/1e9, "path":str(leaf)}, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    ops = cli.add_subparsers(dest="action", required=True)
    export = ops.add_parser("export")
    export.add_argument("commit")
    export.add_argument("destination", type=Path)
    freeze = ops.add_parser("freeze")
    freeze.add_argument("wind", type=Path)
    freeze.add_argument("face", type=Path)
    freeze.add_argument("generation")
    run = ops.add_parser("run")
    run.add_argument("generation")
    run.add_argument("product", type=Path)
    run.add_argument("public", type=Path)
    run.add_argument("cases", nargs="+")
    args = cli.parse_args()
    if args.action == "export":
        print(old.export_product(args.commit, args.destination))
    elif args.action == "freeze":
        print(qualification_inputs(args.wind, args.face, args.generation))
    else:
        for case in args.cases:
            start(args.generation, args.product, args.public, case)
