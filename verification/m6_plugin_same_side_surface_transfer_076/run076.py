"""Run the dense restoration comparison through ordinary production stdio."""
from argparse import ArgumentParser
from base64 import b64decode
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE.parent/"m6_plugin_expression_guided_skin_repair_073"))
import run073 as retained
from positive076 import ROOT, checked, pin, put, read
from human_eye_plugin.local_refine_continuous import fold_evidence

host = retained.inherited
SESSION = "same-side-restoration-076"
INPUT = ROOT / "artec_input" / "INPUT.json"


def configure(leaf, owner, support, runtime, source, inputs, method, control):
    native = pin(owner.workspace/"input.blend")
    output = leaf/"delivery"
    output.mkdir()
    edit = {**inputs["expression_repair"], "method": method}
    if control == "wrong_role":
        subject = ROOT/"facecap"/"public"/"build_001"/"historical_neutral"
        edit["references"] = [{"name": "separate known Face Cap role", **pin(subject/"WORLD.npz")}]
        edit["same_side_history"] = {**edit["same_side_history"],
            "historical_blend_sha256": pin(subject/"HISTORICAL.blend")["sha256"]}
    registered = {"workspace": str(ROOT), "session_id": SESSION, "input_blend": native["path"], "input_sha256": native["sha256"],
                  "output_root": str(output), "registration": {}, "expression_repair": edit,
                  "visual": retained.visual_seed({"cameras": edit["observation"]["cameras"]}),
                  "trial_limits": {"strengths": ["moderate"], "attempts": 1},
                  "reopen": {"blender_path": support["blender"]["path"], "blender_sha256": support["blender"]["sha256"]}}
    config = {"schema_version": "1.0", "enabled": True, "observe_on_prompt": False, "project_root": str(source),
              "state_file": str(leaf/"STATE.json"), "audit_file": str(leaf/"AUDIT.jsonl"), "quad_size": 128, "max_sessions": 4,
              "request_budget_s": 110., "blender": {"host": owner.host, "port": owner.port, "timeout_s": 105.},
              "expected_identity": {"source_sha256": runtime["source_sha256"]}, "local_refine": registered}
    return Path(put(leaf/"ARMED.json", config)["path"])


def score(leaf, inputs, rows, anchor):
    data = read(checked(inputs["input_details"]))["real_arrays"]
    historic = inputs["expression_repair"]["references"][0]
    path = checked({k: historic[k] for k in ("path", "sha256", "bytes")})
    with np.load(checked(data), allow_pickle=False) as staged, np.load(path, allow_pickle=False) as ref, np.load(rows, allow_pickle=False) as actual:
        current, truth, final = staged["current_mesh_xyz"]*1000., ref["world_mm"], actual["world_mm"]
        faces = actual["faces"]
        assert np.array_equal(staged["current_faces"], faces) and np.array_equal(ref["faces"], faces)
    changed = np.any(current != final, axis=1)
    injured = np.any(current != truth, axis=1)
    moved = np.linalg.norm(final-current, axis=1)
    allowed = np.zeros(len(current), dtype=bool)
    allowed[inputs["expression_repair"]["licensed"]] = True
    scored = injured[faces].any(axis=1) & allowed[faces].all(axis=1) & ~np.isin(faces, anchor).any(axis=1)
    patch = faces[scored]
    a, b, c = truth[patch].transpose(1, 0, 2)
    area = .5*np.linalg.norm(np.cross(b-a, c-a), axis=1)
    axis = np.array(inputs["expression_repair"]["direction"])
    first, second = ((array-truth)@axis for array in (current, final))

    def rms(residual):
        depths = residual[patch]
        energy = (depths.sum(axis=1)**2 + (depths**2).sum(axis=1))/12.
        return float(np.sqrt(np.average(energy, weights=area)))

    prior, trial = map(rms, (first, second))
    clean = allowed & ~injured
    folds = fold_evidence(current, final, faces, changed)
    measured = {"actual_total_mm": float(moved.sum()), "actual_peak_mm": float(moved.max()),
        "changed_vertices": int(changed.sum()), "unmarked_area_mm2": float(area.sum()), "unmarked_faces": int(len(patch)),
        "unchanged_rms_mm": prior, "trial_rms_mm": trial, "central_unchanged_signed_mm": float(first[anchor].mean()),
        "central_trial_signed_mm": float(second[anchor].mean()), "gain_mm": prior-trial,
        "outside_permitted_changed": int((changed & ~allowed).sum()),
        "clean_allowed_vertices": int(clean.sum()), "clean_allowed_peak_mm": float(moved[clean].max(initial=0.)),
        "new_overrun_points": int(((second>.021) & (first<=.021)).sum()), "adjacent_faces": folds}
    checks = {"unmarked_improvement": prior-trial >= inputs["metric"]["area_rms_min_gain_mm"],
        "center_improvement": abs(measured["central_trial_signed_mm"]) < abs(measured["central_unchanged_signed_mm"]),
        "clean_unchanged": measured["clean_allowed_peak_mm"] <= inputs["metric"]["preserve_clean_licensed_peak_mm"],
        "authorization_boundary": measured["outside_permitted_changed"] == 0, "outward_overrun": not measured["new_overrun_points"],
        "folds": folds["status"] == "pass"}
    result = {**measured, "checks": checks, "geometry_pass": all(checks.values())}
    put(leaf/"ACTUAL_SCORE.json", result)
    return result


def accepts(value, wire, status):
    if wire["isError"] or value["status"] != status:
        raise ValueError(f"Ordinary {status} result did not qualify: {value.get('reason', value.get('error', value['status']))}")


def verify_external_refusal(leaf, owner, slot, subject, preview, review):
    code = f"import bpy\nfrom mathutils import Vector\no=bpy.context.scene.objects[{subject!r}]\n"
    host.base.gui_qa(owner, "EXTERNAL_TRANSFORM", code +
        "assert o.location == Vector((0.,0.,0.))\no.location.x=.0003\nprint(tuple(o.location))\n", leaf)
    try:
        body, wire = slot.ask("EXTERNAL_SAVE_REFUSAL", "commit",
                              **host.base.commit_request(preview, review, "external-edit-control-076"))
        assert wire["isError"] and "local_refine_external_edit_reobserve_or_revert" in str(body), body
        assert not list((leaf/"delivery").glob("*.blend"))
        return body
    finally:
        host.base.gui_qa(owner, "RESTORE_EXTERNAL_TRANSFORM",
                        code+"o.location.x=0.\nprint(tuple(o.location))\n", leaf)


def drive(leaf, owner, rpc, inputs, result, method, revert_only, stage_review_lighting, control):
    subject = inputs["object_name"]
    before = host.base.probe(owner, leaf, "SOURCE_BEFORE", subject)
    tools = rpc.rpc("tools/list", {})["tools"]
    put(leaf/"TOOLS.json", tools)
    assert len(tools) == 7 and any(row["name"] == host.older.TOOL for row in tools)
    slot = host.Slot(leaf, rpc)
    discovered, wire = slot.ask("EXACT_CURRENT_SITE", "diagnose_coarse_eye", pictures="none")
    result["discovery"] = discovered
    accepts(discovered, wire, "source_identified")
    action = discovered["next_read"]
    native = rpc.call(action["tool"], action["arguments"])
    put(leaf/"NORMAL_SOURCE_REGION.json", native)
    bind = native["next_actions"]["bind_reconstruct_eye"]["arguments"]
    bound, wire = slot.ask("CURRENT_BIND", "bind", **{k:v for k,v in bind.items() if k not in ("op","session_id")})
    accepts(bound, wire, "bound")
    scope = bound["scope_ref"]
    assessment, wire = slot.ask("HISTORY_ASSESS", "assess_eye_damage", scope_ref=scope, strength="moderate")
    result["assessment"] = assessment
    accepts(assessment, wire, "assessed")
    args = {"scope_ref": scope, "edit": "reconstruct_eye", "strength": "moderate"}
    proposed, wire = slot.ask("ACTUAL_PREVIEW", "preview", **args)
    result["preview"] = proposed
    if proposed["status"] != "previewed":
        assert before == host.base.probe(owner, leaf, "SOURCE_HELD", subject)
        if control == "wrong_role":
            assert assessment["surface_estimate"]["same_side_history"]["reason"] == "same_side_native_correspondence_changed"
            assert not list((leaf/"delivery").glob("*.blend"))
        result["status"] = "held_native_refusal"
        return
    accepts(proposed, wire, "previewed")
    preview = proposed["preview_ref"]
    kept = False
    try:
        actual = retained.actual_arrays(leaf, owner, subject)
        result["actual_native"] = pin(actual)
        result["score"] = score(leaf, inputs, actual, bound["source_vertices"])
        if control == "wrong_role":
            raise AssertionError("Foreign native reference unexpectedly allowed a preview")
        if revert_only and not stage_review_lighting and control != "external_edit":
            result["status"] = "actual_trial_reverted"
            return
        view, block = slot.ask("ACTUAL_PICTURES", "view_preview", preview_ref=preview,
                              view_set="decision" if method == "same_side_continuous" else "complete")
        accepts(view, block, "preview_view")
        if method == "same_side_baseline":
            result["closeup"] = slot.views(proposed, "closeup")
        images = {}
        for meta in view["images"]:
            png = b64decode(block["content"][meta["content_index"]]["data"], validate=True)
            path = leaf/(meta["role"]+".png")
            with path.open("xb") as out:
                out.write(png)
            assert pin(path)["sha256"] == meta["sha256"]
            images[meta["role"]] = {"file": pin(path), "camera": meta["camera"], "geometry": meta["evaluated_geometry_sha256"]}
        result["pictures"] = images
        review, wire = slot.ask("ACTUAL_REVIEW", "review", preview_ref=preview)
        accepts(review, wire, "reviewed")
        result["review"] = review
        if control == "external_edit":
            result["external_refusal"] = verify_external_refusal(leaf, owner, slot, subject, proposed, review)
        if (revert_only or method == "same_side_baseline" or not result["score"]["geometry_pass"]
                or review["checks"]["status"] != "pass"):
            result["status"] = "actual_trial_reverted"
            return
        editable = host.base.probe(owner, leaf, "PREVIEW_SOURCE", subject)
        saved, wire = slot.ask("ACTUAL_SELECT_AND_SAVE", "commit", **host.base.commit_request(
                                proposed, review, "same-side-artec-076"))
        accepts(saved, wire, "saved")
        result.update(status="saved", save=saved, delivery=pin(saved["path"]), live_native=editable, baseline_native=before)
        kept = True
    finally:
        if not kept:
            revert, wire = slot.ask("REVERT_UNSELECTED", "revert", preview_ref=preview)
            accepts(revert, wire, "reverted")
            assert revert["base_evaluated_geometry_exact"] and before == host.base.probe(owner,leaf,"SOURCE_RESTORED",subject)
            result["revert"] = revert


def execute(generation, product, method, revert_only=False, stage_review_lighting=False, control=None):
    start = perf_counter_ns()
    inputs = read(INPUT)
    retained.ROOT, retained.SESSION = ROOT, SESSION
    host.ROOT, host.SESSION = ROOT, SESSION
    release = read(product)
    source, runtime = Path(release["path"]), release["product"]["identity"]
    host.set_source(source)
    assert host.older.verify_product(release["product"]["commit"]) == release["product"]
    leaf = ROOT/"p"/generation/method.removeprefix("same_side_")
    leaf.mkdir(parents=True, exist_ok=False)
    result = {"status": "initial", "method": method, "product": pin(product), "current": inputs["asset"],
              "fixed_inputs": pin(INPUT), "history": inputs["history_blend"], "control": control}
    owner = config = None
    try:
        launcher = host.base.load_owner()
        launcher.ASSET_SHAS = {inputs["asset"]["sha256"]: "dense-same-side-artec"}
        support = launcher.prepare()
        owner = launcher.Owned(leaf/"native", inputs["asset"], support,
                              {"cycle_id": ROOT.name, "status": "available", "token": generation})
        host.base.gui_qa(owner, "SCENE_ADMISSION", "import bpy\nbpy.context.preferences.filepaths."
            "use_auto_save_temporary_files=False\nprint(bpy.context.scene.frame_current)\n", leaf)
        if stage_review_lighting:
            # Reuse the existing local-refine diagnostic lamp recipe in the
            # private current scene. No mesh, authored material or file is changed.
            host.base.gui_qa(owner, "STAGE_ONLY_REVIEW_LIGHTS", """import bpy
from mathutils import Vector
recipe = (("key", (.52,-.34,.53), 18, .50),
          ("fill", (.42,.46,.16), 9, .58), ("top", (.02,0,.55), 7, .38))
for label, offset, power, size in recipe:
    data = bpy.data.lights.new("Private review " + label, "AREA")
    lamp = bpy.data.objects.new(data.name, data)
    bpy.context.scene.collection.objects.link(lamp)
    lamp.location = Vector(offset)
    lamp.rotation_euler = (-lamp.location).to_track_quat("-Z","Y").to_euler()
    data.energy, data.size = power, size
print("Matched engineering lighting present in this private scene only")
""", leaf)
        config = configure(leaf, owner, support, runtime, source, inputs, method, control)
        with host.r1.client(leaf/"stdio", config, runtime) as rpc:
            drive(leaf, owner, rpc, inputs, result, method, revert_only, stage_review_lighting, control)
    except Exception:
        result.update(status="first_driver_failure", failure=traceback.format_exc())
    finally:
        if owner is not None:
            result["closed"] = host.r1.closed_owner(owner)
        if result["status"] == "saved":
            try:
                result["readback"] = host.reopened(leaf, config, runtime, inputs, result, owner)
                result["status"] = "saved_verified"
            except Exception:
                result.update(status="saved_unverified", reopen_failure=traceback.format_exc())
        result["source_unchanged"] = pin(inputs["asset"]["path"]) == inputs["asset"]
        result["archive_unchanged"] = pin(inputs["history_blend"]["path"]) == inputs["history_blend"]
        result["wall_ns"] = perf_counter_ns()-start
        put(leaf/"RESULT.json", result)
    print(result["status"], result["wall_ns"]/1e9, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("product", type=Path)
    parser.add_argument("method", choices=("same_side_baseline", "same_side_continuous"))
    parser.add_argument("--revert-only", action="store_true")
    parser.add_argument("--stage-review-lighting", action="store_true")
    parser.add_argument("--control", choices=("wrong_role", "external_edit"))
    args = parser.parse_args()
    if args.stage_review_lighting and not args.revert_only:
        parser.error("private diagnostic lighting requires --revert-only")
    if args.control and (not args.revert_only or args.method != "same_side_continuous"):
        parser.error("negative controls use same_side_continuous --revert-only")
    execute(args.generation, args.product, args.method, args.revert_only, args.stage_review_lighting, args.control)
