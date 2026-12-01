"""Same-source Face light and next authorized strength engineering for 025."""
from __future__ import annotations

import argparse
import ast
from pathlib import Path
import secrets
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_measured_refine_and_review_024"))
import face_engineering024 as prior

old, base = prior.old, prior.BASE
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-CHANGE-025").resolve()
CONTRACT = "069e34cfb26fbac5fdf9d28aab7e2f5f302a91c1:docs/M6_PLUGIN_REFINE_VISIBLE_CHANGE_025_TASK.md"
PRODUCT = "dbfdac1f9f860d25fa99e6db851a2a90ead253d7"
SESSION = "refine-025-face"
INTENT = "repair_measured"
STRENGTHS = ("light", "moderate")


def freeze(out):
    prior_product = prior.ROOT / "candidate_recovery"
    old.ROOT, old.SOURCE, old.SESSION = ROOT, prior_product / "src", SESSION
    old.connect_helpers()
    expected = old.read(prior_product / "PRODUCT.json")
    source = old.repair.verify_product(PRODUCT)
    old.need(expected["product"] == source and expected["commit"] == PRODUCT, "Recovery source differs from Git")
    old_plan = prior.ROOT / "intake/FROZEN_PLAN.json"
    row, = [r for r in old.read(old_plan)["formal"] if r["id"] == "face"]
    old.need(row["goal"] == INTENT and row["limits"] == {"strengths": ["light"], "attempts": 1},
             "024 was not the fixed light-only consumer study")
    historical_bound_file = prior.ROOT / "runtime/formal_001/face/REGISTERED_SCOPE.json"
    history = old.read(historical_bound_file)["bound"]
    raw = old.SOURCE / "human_eye_plugin/local_refine_native.py"
    source_ast = ast.parse(raw.read_bytes())
    constants, = [a.value for a in source_ast.body if isinstance(a, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "STRENGTH_FRACTIONS" for t in a.targets)]
    fractions = ast.literal_eval(constants)
    caps = {k: value * history["radius_mm"] for k, value in fractions.items()}
    old.need(caps == history["strength_caps_mm"] and history["goal"] == INTENT
             and fractions == {"subtle": .036, "light": .08, "moderate": .12},
             "Built-in cap did not agree with the native old bind receipt")
    existing = sorted((k for k in caps if caps[k] > caps["light"]), key=caps.__getitem__)
    old.need(existing == ["moderate"], "More than one next strength or no next strength")
    bank = old.read(prior.PRIOR / "measurement_assets_002/QUALIFIED_INPUTS.json")
    row.update(id="face", session=SESSION, intent=INTENT,
               limits={"strengths": list(STRENGTHS), "attempts": 2},
               before_native=bank["face"]["s61"]["reader"],
               scoring_normal_native=bank["face"]["s86"]["reader"])
    registration = old.read(old.repair.checked(row["registration"]))
    old.need(len(registration["hard_regions"]["lower_lid"]) == 66
             and len(registration["hard_regions"]["contralateral_eye"]) == 1160
             and registration["max_radius_m"] * 1000 == history["radius_mm"], "Protection or radius drift")
    audit_file = prior.ROOT / "FACE_PAIR_AUDIT_002.json"
    precedent = old.read(audit_file)["measured"]
    known = old.repair.checked(precedent["result"]["delivery"])
    old.need(known.is_file() and precedent["score"]["before"]["writable_corresponding_vertices"] == 210
             and precedent["score"]["after"]["writable_corresponding_vertices"] == 210, "Prior filed endpoint missing")
    geometry = {k: old.read(Path(precedent["result"]["reopen"]["path"]))["body"]["verification"]["readback"][k]
                for k in ("shape_key_coordinate_sha256", "evaluated_geometry_sha256")}
    before = precedent["score"]["before"]["anchor_mm"]
    light = precedent["score"]["after"]["anchor_mm"]
    cap = caps["moderate"]
    reserve_mm = .002
    old.need(np.min(registration["barycentric"]) >= 0
             and np.isclose(sum(registration["barycentric"]),1.,atol=1e-12,rtol=0),
             "Anchor needs nonnegative affine interpolation for the cap bound")
    plan = {
        "contract": CONTRACT, "product": PRODUCT, "runtime_identity": source["identity"], "row": row,
        "history": {"plan": old.pin(old_plan), "bound": old.pin(historical_bound_file), "audit": old.pin(audit_file),
                    "light_independent_score": precedent["score_record"],
                    "light_geometry": geometry, "light_saved": old.pin(known)},
        "trial_authority": "The old light-only test remains unchanged; the 025 plan takes the next already built-in strength in its own owned editable copy.",
        "same_fixed_radius_mm": history["radius_mm"], "strength_caps_mm": caps,
        "trials": list(STRENGTHS), "distinct_next_alternatives": 1,
        "assignment": "One archival light reproduction and one next-strength candidate, each from exact original.",
        "center_bounds_mm": {"original_measured": before, "light_observed": light,
                            "light_public_min_residual": before - caps["light"],
                            "moderate_public_min_residual": before - cap,
                            "moderate_with_native_reserve_min_residual": before - cap + reserve_mm,
                            "maximum_extra_anchor_improvement_from_light": light - before + cap},
        "normality_condition": "Same approved source reference, frame, direction, masks and 210 corresponding writable vertices.",
        "stop": "Retain the sole moderate result even if no gain or unsafe; keep protected, normal and unmatched points.",
        "extra_model_turns": 0,
    }
    old.put(out / "FROZEN.json", plan)
    return plan


def protection(body):
    checks = body["checks"]
    if checks["status"] != "pass":
        return False
    physical = checks["contact_and_face_orientation"]
    return (physical["status"] == physical["contacts"]["status"] == physical["flips"]["status"] == "pass"
            and physical["contacts"]["new_penetration_count"] == 0
            and physical["contacts"]["unknown_pair_count"] == 0 and physical["flips"]["fail_count"] == 0)


def frame(draft, reading, scope, light, plan):
    old.need(draft["status"] == "previewed" and draft["base_geometry_sha256"] == scope["base_geometry_sha256"]
             and draft["evaluated_geometry_sha256"] == reading["evaluated_geometry_sha256"]
             and draft["maximum_displacement_mm"] <= plan["strength_caps_mm"][draft["strength"]]
             and reading["statistics"]["permitted_write_region"]["known"] == 210,
             "Stroke escaped fixed cap, measured rows or binding")
    if light:
        old.need(all(draft[k] == p for k, p in plan["history"]["light_geometry"].items()),
                 "Light reproduction differs from independent archived delivery")


def step(client, out, plan, reg):
    def ask(tag, operation, **args):
        return prior.check_call(client,out,tag,operation,**args)

    region=base.observe(client,reg)
    old.put(out/"SOURCE_REGION.json", region)
    scope=ask("BOUND","bind",**{**base.scope_request(region,reg),"goal":INTENT})
    historical=old.read(old.repair.checked(plan["history"]["bound"]))["bound"]
    matching=("radius_mm","strength_caps_mm","vertex_count","anchor_world","outward_world",
              "hard_protected_vertices","core_vertices","transition_vertices","base_geometry_sha256")
    old.need(all(scope[k] == historical[k] for k in matching), "The live 025 trial changed the actual registered Face scope")
    shared={"scope_ref":scope["scope_ref"]}
    original=ask("BEFORE","measure",measurement_detail="points",**shared)
    light=ask("LIGHT","preview",edit=INTENT,strength="light",**shared)
    reading=ask("LIGHT_MEASURE","measure",preview_ref=light["preview_ref"],measurement_detail="points",**shared)
    frame(light,reading,scope,True,plan)
    actual=reading["target_depth_mm"]
    old.need(abs(actual-plan["center_bounds_mm"]["light_observed"])<1e-9, "Light endpoint changed")
    light_review=ask("LIGHT_REVIEW","review",preview_ref=light["preview_ref"])
    old.need(protection(light_review), "Exact existing light stopped passing ordinary endpoint checks")
    light_view=ask("LIGHT_VIEW","view_preview",preview_ref=light["preview_ref"],view_set="complete")
    old.need(len(light_view["images"])==6 and light_view["evaluated_geometry_sha256"]==light["evaluated_geometry_sha256"],
             "Light current pixels did not bind its actual geometry")
    reverted=ask("LIGHT_REVERT","revert",preview_ref=light["preview_ref"])
    old.need(reverted["base_evaluated_geometry_exact"], "Light was not reversible")
    after_revert=ask("REVERTED_MEASURE","measure",measurement_detail="points",**shared)
    old.need(after_revert==original, "Light revert did not restore the original signed and point measurement")
    moderate, err = prior.call(client,out,"MODERATE","preview",edit=INTENT,strength="moderate",**shared)
    if err or moderate["status"] != "previewed":
        old.need(not list((out/"delivery").glob("*.blend")), "A failed alternate produced a delivery")
        return {"status":"no_admissible_next_preview","before":original,"light":light,"light_measure":reading,
                "preview":moderate,"bound":scope}
    new=ask("ACTIVE_MEASURE","measure",preview_ref=moderate["preview_ref"],measurement_detail="points",**shared)
    frame(moderate,new,scope,False,plan)
    forbidden, error=prior.call(client,out,"EXPIRED_LIGHT_READ","measure",preview_ref=light["preview_ref"],**shared)
    old.need(error and "preview_reference_expired" in str(forbidden),"Old light still attached after alternate")
    check=ask("PHYSICAL_REVIEW","review",preview_ref=moderate["preview_ref"])
    if not protection(check):
        _, denied=prior.call(client,out,"DENIED_UNSAFE_SAVE","commit",**base.commit_request(moderate,check,"denied-next"))
        old.need(denied and not list((out/"delivery").glob("*.blend")),"Unsafe alternate was not refused")
        reverted=ask("MODERATE_REVERT","revert",preview_ref=moderate["preview_ref"])
        old.need(reverted["base_evaluated_geometry_exact"],"Alternate did not revert exactly")
        return {"status":"physical_gate_unavailable","before":original,"light":light,"light_measure":reading,
                "preview":moderate,"preview_measure":new,"review":check,"bound":scope}
    view=ask("VIEW","view_preview",preview_ref=moderate["preview_ref"],view_set="complete")
    old.need(len(view["images"])==6 and view["evaluated_geometry_sha256"]==moderate["evaluated_geometry_sha256"],
             "Alternate geometry did not bind its actual six images")
    op="face-next-025"
    saved=ask("SAVE","commit",**base.commit_request(moderate,check,op))
    artifact=old.pin(Path(saved["path"]))
    old.need(artifact["sha256"]==saved["saved_sha256"],"Actual saved file differs from candidate")
    return {"status":"saved","before":original,"light":light,"light_measure":reading,"preview":moderate,
            "preview_measure":new,"review":check,"bound":scope,"delivery":artifact,
            "operation_id":op,"save_receipt":saved,"vertices":scope["vertex_count"]}


def execute(name):
    folder=ROOT/name
    folder.mkdir(parents=True,exist_ok=False)
    t0=old.now()
    plan=freeze(folder)
    row=plan["row"]
    identity=plan["runtime_identity"]
    reg=old.read(old.repair.checked(row["registration"]))
    gui=base.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:"face"}
    support=gui.prepare()
    result={"status":"fail","product":PRODUCT,"frozen":old.pin(folder/"FROZEN.json"),"model_sessions":0}
    owner=None
    try:
        owner=gui.Owned(folder/"native",row["asset"],support,
                        {"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        old.repair.prepare_owner(owner,folder,reg["object_name"])
        normal=old.make_config(folder,owner,row,{"identity":identity},support)
        settings=old.read(normal)
        settings["local_refine"]["trial_limits"]=row["limits"]
        config=folder/"TRIAL_SERVICE.json"
        old.put(config,settings)
        untouched=base.probe(owner,folder,"ACTUAL_BEFORE",reg["object_name"])
        with old.repair.r1.client(folder/"ordinary",config,identity) as client:
            old.put(folder/"TOOLS.json",client.rpc("tools/list",{}))
            lane=step(client,folder,plan,reg)
            if lane["status"]!="saved":
                old.need(base.probe(owner,folder,"ACTUAL_AFTER_STOP",reg["object_name"])==untouched,
                         "No-write decision did not preserve native source")
        old.put(folder/"STAGED_RESULT.json",lane)
        pid=owner.pid
        result["gui_close"]=old.repair.r1.closed_owner(owner)
        owner=None
        result["status"]=lane["status"]
        result["staged"]=old.pin(folder/"STAGED_RESULT.json")
        if lane["status"]=="saved":
            actual=prior.post_close(config,folder,lane,identity,reg,pid)
            reference=old.read(Path(row["scoring_normal_native"]["proof"]["path"]))
            reopened=prior.fixture.run(folder/"independent_native_scoring",lane["delivery"],reference["same_source_identity"])
            score=prior.numerical_score(row,reg,lane,reopened)
            old.need(actual["verification"]["process"]["pid"] != old.read(Path(reopened["proof"]["path"]))["pid"],
                     "Independent raw native scoring and product reopen shared a process")
            before=old.read(old.repair.checked(plan["history"]["light_independent_score"]))
            old.need(score["before"]==before["before"] and score["after"]["writable_corresponding_vertices"]==210
                     and score["originally_normal_moved"]==score["unmatched_or_unwritable_changed"]==0
                     and not any(score["hard_moved"].values()) and score["after"]["writable_overfill_area_mm2"]==0
                     and score["actual_edge_gradient"]<=.55
                     and score["maximum_step_mm"]<=plan["strength_caps_mm"]["moderate"],
                     "Source-independent geometry, overfill, gradient or protection check failed")
            delta={k:before["after"][k]-score["after"][k] for k in
                   ("anchor_mm","writable_rms_3d_mm","writable_dent_area_mm2","writable_overfill_area_mm2")}
            old.put(folder/"INDEPENDENT_SCORE.json",{"scope_unchanged":True,"archived_light":before,
                    "moderate":score,"improvement_over_light":delta,"product_reopen":old.pin(folder/"VERIFICATION_FIRST.json"),
                    "scoring_reopen":reopened})
            result.update(status="candidate_saved_verified",delivery=lane["delivery"],
                          independent_score=old.pin(folder/"INDEPENDENT_SCORE.json"),
                          model_gate=(delta["anchor_mm"]>.005 and delta["writable_rms_3d_mm"]>.005))
    except Exception:
        result.update(status="fail",error=traceback.format_exc())
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            try:
                result["gui_close"]=old.repair.r1.closed_owner(owner)
            except Exception:
                result.update(status="fail_custody",cleanup_error=traceback.format_exc())
        result["wall_ns"]=old.now()-t0
        old.put(folder/"RESULT.json",result)
    print(result["status"],round(result["wall_ns"]/1e9,3),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    execute(cli.parse_args().generation)
