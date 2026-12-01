"""Ordinary Blender/MCP Face paired endpoint and measured repair controls for 024."""
from __future__ import annotations

import argparse
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import traceback

import numpy as np


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "m6_plugin_dent_measure_and_view_023"))
import run023 as old
from live023 import call
import measure_fixture as fixture


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024").resolve()
PRIOR = old.ROOT
BASE = old.BASE
SESSION = "local-refine-024"
FIXED = "lift_dent"
MEASURED = "repair_measured"
ORDER = (
    ("face_fixed", "face_s61_samepose", FIXED),
    ("face_measured", "face_s61_samepose", MEASURED),
    ("richie_underfill", "richie_s21_samepose", MEASURED),
    ("richie_overfill", "richie_s37_samepose", MEASURED),
    ("richie_normal", "richie_s40_samepose", MEASURED),
    ("face_reference_hidden", "face_s61_score_only_hidden", MEASURED),
)
SOURCE_PARENT = "408537af415fdb6f2d09a61c4bccc55b890a00e5"
VERSIONED_INPUTS = (
    "human_eye_plugin", "human_eye_module1_operators", "pyproject.toml", "README.md",
    "human_eye_foveated_renderer.py", "human_eye_hook.py", "native_3d_spatial_scratchpad.py",
    "module_2_low_token_mcp_scene_bridge.py", "module_3_1_mcp_protocol_ipc_engine.py",
    "module_3_2_vlm_grounding_closed_loop_agent.py", "module_3_3_closed_loop_control_engine.py",
)


def freeze(out, committed=None):
    # Freeze every Python entry loaded by Blender and the MCP host. Engineering
    # can test an immutable copy before the controlled combined source commit.
    archive = out / "product_base.tar"
    subprocess.run(["git", "archive", "--format=tar", f"--output={archive}", committed or SOURCE_PARENT,
                    *VERSIONED_INPUTS], cwd=REPO, check=True)
    product = out / "src"
    product.mkdir()
    subprocess.run(["tar", "-xf", str(archive), "-C", str(product)], check=True)
    if committed is None:
        for directory in ("human_eye_plugin", "human_eye_module1_operators"):
            for source_path in (REPO/directory).rglob("*.py"):
                path = product/source_path.relative_to(REPO)
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source_path, path)
    old.ROOT, old.SOURCE, old.SESSION = ROOT, product, SESSION
    old.connect_helpers()
    identity = BASE.get_identity()
    plan_file = PRIOR/"intake/FINAL_MEASUREMENT_PLAN.json"
    plan = {r["id"]: r for r in old.read(plan_file)["rows"]}
    face_before = ROOT.parent/"M6-PLUGIN-DENT-REPAIR-022/fixture_face/damaged/input.blend"
    old.need(old.pin(face_before)["sha256"] == plan["face_s61_samepose"]["asset"]["sha256"],
             "024 Face initial source differs from the 022 fixed-lift input")
    visual = old.read(PRIOR/"intake/ARCHIVED_INPUTS.json")["underfill"]["visual"]
    richie = old.pin(PRIOR/"intake/RICHIE_VISUAL.json")
    bank = old.read(PRIOR/"measurement_assets_002/QUALIFIED_INPUTS.json")
    rows = []
    for key, original, intent in ORDER:
        unit, case, _ = original.split("_", 2)
        current = bank[unit][case]
        normal_case = "s86" if unit == "face" else "s40"
        normal = bank[unit][normal_case]["reader"]
        visual_pin = visual if unit == "face" else richie
        if key == "face_reference_hidden":
            # No hidden normal files or truth referenced by this tool arm.
            normal = None
        rows.append({**plan[original], "id": key, "family": unit, "intent": intent, "visual": visual_pin,
                     "before_native": current["reader"], "scoring_normal_native": normal})
    old.put(out/"FROZEN_INPUTS.json", {
        "plan_source": old.pin(plan_file), "candidate_source": identity, "archive": old.pin(archive),
        "immutable_src": str(product), "committed_source": committed,
        "grade_before_postponed_read": "Score only exact native source correspondence after ordinary readback.",
        "formula": "One light brush. Clamp positive residual to cap, retain error guard, inherited .55 edge slope with native 2-micron reserve and actual readback limit, preserve support.",
        "strength": "light", "advanced_alternatives": 0, "same_reference_baseline_is_candidate": True,
        "rows": rows})
    return identity, rows


def check_call(rpc, folder, tag, operation, **arguments):
    response, failed = call(rpc, folder, tag, operation, **arguments)
    old.need(not failed, f"{tag} returned a true ordinary client error: {response}")
    return response


def build_lane(rpc, folder, row, registration):
    region = BASE.observe(rpc, registration)
    old.put(folder/"SOURCE_REGION.json", region)
    request = {**BASE.scope_request(region, registration), "goal": row["intent"]}
    bound = check_call(rpc, folder, "BOUND", "bind", **request)
    scope = bound["scope_ref"]
    prior = check_call(rpc, folder, "BEFORE", "measure", scope_ref=scope, measurement_detail="points")
    args = {"scope_ref": scope, "edit": row["intent"], "strength": "light"}
    if row["intent"] == FIXED:
        args["direction"] = "surface_outward"
    draft = check_call(rpc, folder, "PREVIEW", "preview", **args)
    if draft["status"] == "no_repair":
        return {"status": "kept_original", "before": prior, "preview": draft, "bound": bound}
    old.need(draft["status"] == "previewed", "Unexpected preview result")
    selected = draft["preview_ref"]
    reading = check_call(rpc, folder, "ACTIVE_MEASURE", "measure", scope_ref=scope, preview_ref=selected,
                         measurement_detail="points")
    review = check_call(rpc, folder, "PHYSICAL_REVIEW", "review", preview_ref=selected)
    if review["checks"]["status"] != "pass":
        denial, error = call(rpc, folder, "UNSAFE_SAVE_REFUSAL", "commit",
                             **BASE.commit_request(draft, review, "blocked-physical"))
        old.need(error and "required_checks" in str(denial), "Ordinary unsafe save did not refuse")
        reverted = check_call(rpc, folder, "SAFE_REVERT", "revert", preview_ref=selected)
        old.need(reverted["base_evaluated_geometry_exact"], "Failed preview did not restore baseline")
        outcome = {"status": "kept_after_physical_check", "review": review, "before": prior,
                   "preview": draft, "preview_measure": reading, "bound": bound}
        return outcome
    if row["family"] != "face":
        if row["id"] != "richie_underfill":
            reverted = check_call(rpc, folder, "CONTROL_REVERT", "revert", preview_ref=selected)
            old.need(reverted["base_evaluated_geometry_exact"], "Control revert did not restore baseline")
            return {"status": "unexpected_preview_reverted", "bound": bound, "preview": draft,
                    "before": prior, "preview_measure": reading, "review": review}
        old.need(reading["target_depth_mm"] < prior["target_depth_mm"], "Actual underfill did not improve")
    shown = check_call(rpc, folder, "VIEW", "view_preview", preview_ref=selected, view_set="complete")
    old.need(len(shown["images"]) == 6 and shown["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"],
             "Displayed PNGs did not bind the exact preview")
    op = "reference-024-" + row["id"]
    saved = check_call(rpc, folder, "SAVE", "commit", **BASE.commit_request(draft, review, op))
    artifact = old.pin(Path(saved["path"]))
    old.need(artifact["sha256"] == saved["saved_sha256"], "Saved target differs from selected draft")
    return {"status": "saved", "before": prior, "bound": bound, "preview": draft, "review": review,
            "preview_measure": reading, "delivery": artifact, "operation_id": op, "save_receipt": saved,
            "vertices": bound["vertex_count"], "view_images": shown["images"]}


def post_close(config, out, lane, identity, registration, owner_pid):
    with old.repair.r1.client(out/"ordinary_reopened", config, identity) as client:
        reopened = old.repair.verify_after_close(client, out, lane, registration, owner_pid)
        rec = check_call(client, out, "REOPENED_MEASURE", "measure", operation_id=lane["operation_id"])
        compare = ("statistics","reference","coverage","coverage_points","target_depth_mm")
        old.need(rec["status"] == "measured" and all(rec[k] == lane["preview_measure"][k] for k in compare),
                 "Independent reopen measurement differs from the actual chosen preview")
    return reopened


def native_array(stamp):
    actual = old.repair.checked(stamp)
    with np.load(actual, allow_pickle=False) as handles:
        return dict(handles)


def numerical_score(row, reg, lane, reopened):
    before, target, current = [
        native_array(item["arrays"]) for item in
        (row["before_native"], row["scoring_normal_native"], reopened)
    ]
    fields = ("triangles","loops","polygons","matrix")
    old.need(all(np.array_equal(before[k], candidate[k]) for candidate in (target, current) for k in fields),
             "Independent native pose, transform, or topology differs")
    b, t, c = (d["world"] for d in (before,target,current))
    scale = reg["units_m"]*1000
    direction = np.asarray(reg["view_direction_outward"],dtype=np.float64)
    direction /= np.linalg.norm(direction)
    threshold = lane["before"]["classification_threshold_mm"]
    matched = np.zeros(len(b), dtype=bool)
    for item in lane["before"]["points"]:
        if item["zone"] == "permitted_write_region" and item["classification"] != "unmatched":
            matched[item["vertex"]] = True
    residual_base = (t-b)*scale
    residual_after = (t-c)*scale
    old.need(np.count_nonzero(matched) > 0, "Missing independent comparable writable sample")
    area = np.zeros(len(t))
    region = np.zeros(len(t), dtype=bool)
    region[[p["vertex"] for p in lane["before"]["points"]]] = True
    tris = target["triangles"][np.all(region[target["triangles"]], axis=1)]
    scaled = t[tris]*scale
    face_area = np.linalg.norm(np.cross(scaled[:,1]-scaled[:,0],scaled[:,2]-scaled[:,0]),axis=1)*.5
    np.add.at(area,tris.ravel(),np.repeat(face_area/3,3))

    def stats(delta):
        signed = delta @ direction
        sampled = delta[matched]
        ba = np.asarray(reg["barycentric"])
        face = reg["source_vertices"]
        return {"anchor_mm":float(ba @ signed[face]),
                "writable_corresponding_vertices":int(matched.sum()),
                "writable_rms_3d_mm":float(np.sqrt(np.mean(np.sum(sampled**2,axis=1)))),
                "writable_rms_signed_mm":float(np.sqrt(np.mean(signed[matched]**2))),
                "writable_dent_area_mm2":float(area[matched & (signed>threshold)].sum()),
                "writable_overfill_area_mm2":float(area[matched & (signed<-threshold)].sum())}

    moved = np.any(c!=b,axis=1)
    faces = before["triangles"]
    edges = np.unique(np.sort(faces[:, [[0,1],[1,2],[2,0]]].reshape(-1,2), axis=1),axis=0)
    i, j = edges.T
    shift = (c-b) * reg["units_m"]
    original_lengths = np.linalg.norm((b[i]-b[j]) * reg["units_m"], axis=1)
    actual_slope = float(np.max(np.linalg.norm(shift[i]-shift[j], axis=1) / np.maximum(original_lengths,1e-12)))
    if row["intent"] == MEASURED:
        old.need(actual_slope <= .55, "Independently opened mesh exceeds the inherited 0.55 gradient limit")
    still_normal = np.all(t==b,axis=1)
    return {"before": stats(residual_base), "after": stats(residual_after),
            "unmatched_or_unwritable_changed":int(np.count_nonzero(moved & ~matched)),
            "normal_points":int(still_normal.sum()),
            "originally_normal_moved":int(np.count_nonzero(moved & still_normal)),
            "hard_moved":{k:int(np.count_nonzero(moved[indices])) for k,indices in reg["hard_regions"].items()},
            "maximum_step_mm":float(np.max(np.linalg.norm((c-b)*scale,axis=1))),
            "movements":int(moved.sum()),"threshold_mm":threshold,"actual_edge_gradient":actual_slope}


def attempt(out, row, identity, gui, support):
    out.mkdir()
    started = old.now()
    item, owner = {"id":row["id"],"status":"fail","started_ns":started,"model_turns":0}, None
    try:
        registration = old.read(old.repair.checked(row["registration"]))
        owner = gui.Owned(out/"native", row["asset"], support,
            {"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        old.repair.prepare_owner(owner,out,registration["object_name"])
        config = old.make_config(out,owner,row,{"identity":identity},support)
        base = BASE.probe(owner,out,"ACTUAL_BEFORE",registration["object_name"])
        with old.repair.r1.client(out/"ordinary",config,identity) as client:
            catalog = client.rpc("tools/list",{})
            old.put(out/"TOOLS.json",catalog)
            actual = build_lane(client,out,row,registration)
            if actual["status"] != "saved":
                untouched = BASE.probe(owner,out,"ACTUAL_AFTER",registration["object_name"])
                old.need(untouched == base and not list((out/"delivery").glob("*.blend")),
                         "Control or refused trial changed native scene")
        old.put(out/"STAGED_RESULT.json", actual)
        owner_pid = owner.pid
        item["owner_close"] = old.repair.r1.closed_owner(owner)
        owner = None
        item.update(status=actual["status"], native_gui_pid=owner_pid)
        if actual["status"] == "saved":
            proof = post_close(config,out,actual,identity,registration,owner_pid)
            reference = old.read(Path(row["scoring_normal_native"]["proof"]["path"]))
            reopened = fixture.run(out/"independent_native_scoring",actual["delivery"],reference["same_source_identity"])
            evidence = numerical_score(row,registration,actual,reopened)
            old.put(out/"SCORE.json",evidence)
            old.need(proof["verification"]["process"]["pid"] !=
                     old.read(Path(reopened["proof"]["path"]))["pid"], "Two readback roles shared one process")
            item.update(status="saved_verified",reopen=old.pin(out/"VERIFICATION_FIRST.json"),
                        score=old.pin(out/"SCORE.json"),independent_native_read=reopened,
                        preview=actual["preview"]["preview_ref"],delivery=actual["delivery"])
        else:
            item.update(reason=actual["preview"].get("reason"),target_depth_mm=actual["before"]["target_depth_mm"],
                        staged=old.pin(out/"STAGED_RESULT.json"))
    except Exception:
        item.update(status="fail", error=traceback.format_exc())
        print(item["error"],flush=True)
    finally:
        if owner is not None:
            try:
                item["owner_close"] = old.repair.r1.closed_owner(owner)
            except Exception:
                item.update(status="fail_custody",cleanup_error=traceback.format_exc())
        item["wall_ns"] = old.now()-started
        old.put(out/"RESULT.json",item)
    print(row["id"],item["status"],round(item["wall_ns"]/1e9,3),flush=True)
    return item


def main(generation, committed=None, case_ids=None):
    out = ROOT/generation
    out.mkdir(parents=True,exist_ok=False)
    identity, rows = freeze(out,committed)
    if case_ids:
        rows = [r for r in rows if r["id"] in case_ids]
    gui = BASE.load_owner()
    gui.ASSET_SHAS = {r["asset"]["sha256"]:r["id"] for r in rows}
    support = gui.prepare()
    time0 = old.now()
    receipts = []
    for row in rows:
        result = attempt(out/row["id"],row,identity,gui,support)
        receipts.append(result)
        if result["status"] == "fail_custody":
            break
    old.put(out/"RESULT.json", {"gates":old.pin(out/"FROZEN_INPUTS.json"),"receipts":receipts,
        "actual_trial_wall_ns":old.now()-time0,"model_sessions":0})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--commit")
    cli.add_argument("--cases",nargs="+")
    args=cli.parse_args()
    main(args.generation,args.commit,args.cases)
