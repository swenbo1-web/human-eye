"""Run the 027 engineering gates on the real 026 Blender and stdio harness."""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_plugin_sparse_refine_target_026"))
import run026 as prior

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027")
PRIOR = ROOT.parent/"M6-PLUGIN-SPARSE-REFINE-TARGET-026"
CONTRACT = "1ec58be4e58c77ac650e4b058950f26e6bc610ad:docs/M6_PLUGIN_JOINT_REFINE_TARGET_027_TASK.md"
BASELINE = "dadfd748756df30c27b8bfa80c153effbab3a531"
SOURCE = ROOT/"candidate_recovery/src"
BASE_SOURCE = ROOT/"original/src"
SESSION = "local-refine-027"
SERVICE, OLD, BASE, REPAIR = prior.SERVICE, prior.OLD, prior.BASE, prior.REPAIR
need, read, put, pin, checked, now = prior.need, prior.read, prior.put, prior.pin, prior.checked, prior.now
arm, configure = prior.arm, prior.configure

GUIDE = "guide"
NO_TARGET = "sparse_target_required"
CONFLICT = "local_refine_sparse_target_conflicts_with_registered_axis"
UNCHANGED = "local_refine_sparse_within_specified_target_tolerance"
NAMES = ("face", "holdout", "normal", "conflict", "no_target", "shared_infeasible", "external_edit")


def select(source=SOURCE):
    prior.ROOT, prior.SOURCE, prior.SESSION, prior.CONTRACT = ROOT, source, SESSION, CONTRACT
    return prior.select()


def guide_bank(row):
    bank = row["sparse_targets"]
    return bank if "guides" in bank else read(checked(bank))


def conflict_from_live(holdout):
    """Two individually small target steps that differ too much at near-identical weights."""
    raw = PRIOR/"engineering/live_002/holdout_sparse/STAGE.json"
    stage = read(raw)
    data = stage["before"]["target_evidence"]
    first = data["points"][0]
    original, = guide_bank(holdout)["guides"]
    private = PRIOR/"fixture_026a/truth_private/holdout/PRIVATE.json"
    # Read only the saved current native geometry, excluding the normal array.
    native = read(private)["native_before"]["arrays"]
    with np.load(checked(native),allow_pickle=False) as geometry:
        vertices = geometry["world"][first["vertices"]]
    camera_inputs = data["cameras"]
    anchors = stage["scope"]["anchor_world"]
    direction = np.asarray(stage["scope"]["outward_world"])
    unit_mm = stage["scope"]["metres_per_blender_unit"] * 1000
    weights = np.array(first["barycentric"])
    other = weights.copy()
    other[0] -= .001
    other[1] += .001
    pairs = [(weights,.40),(other,.80)]
    rows = []
    for barycentric, amount in pairs:
        point = barycentric @ vertices + direction * (amount / unit_mm)
        targets = {}
        for name in ("front","target_angle"):
            camera = camera_inputs[name]
            world_camera = np.asarray(camera["world_camera"])
            width,height = camera["full_resolution"]
            local = np.linalg.solve(world_camera[:3,:3],point-world_camera[:3,3])
            xy = np.array([width,height])/2 + local[:2]*np.array([width,-height])/float(np.float32(camera["scale"]))
            xy -= camera["crop"][:2]
            need(np.all(xy>=.5) and np.all(xy<=np.subtract(camera["crop"][2:],camera["crop"][:2])-.5),
                 "No-solution control outside the subscribed camera crop")
            targets[name]=(np.rint(8*xy)/8).tolist()
        rows.append({"triangle":first["triangle"],"barycentric":barycentric.tolist(),"target_pixels":targets})
    impossible = {**original,"target_id":"too-close","points":rows}
    proof = {"archived_projector":pin(raw),"current_only":native,
             "single_point_steps_mm":[a for _,a in pairs],"current_anchor_world":anchors,
             "fixed_peak_mm":1.02,"maximum_possible_difference_mm":.00102,
             "proof":"These two rows differ only by .001 at opposite coefficients of a pair of vertices. "
                     "Their achieved axial difference has magnitude at most .001 times the allowed peak. "
                     "The actual pixel-to-depth intervals are independently checked at runtime."}
    return [original,impossible],proof


def freeze(new_case=None):
    dest=ROOT/"intake"
    dest.mkdir(parents=True,exist_ok=False)
    original = PRIOR/"fixture_026a/PUBLIC_INPUTS.json"
    rows = {row["id"]:row for row in read(original)}
    # Preserve one exact current source for the missing-target formal condition.
    rows["no_target"]={**rows["holdout"],"id":"no_target","sparse_targets":{"guides":[]}}
    rows["face"]={**rows["face"],"target_id":GUIDE}
    rows["holdout"]={**rows["holdout"],"target_id":GUIDE}
    rows["normal"]={**rows["normal"],"target_id":GUIDE}
    rows["conflict"]={**rows["face"],"id":"conflict","target_id":"contradictory"}
    constraints, proof=conflict_from_live(rows["holdout"])
    rows["shared_infeasible"]={**rows["holdout"],"id":"shared_infeasible","sparse_targets":{"guides":constraints}}
    rows["external_edit"]={**rows["holdout"],"id":"external_edit"}
    if new_case is not None:
        fresh=read(new_case)
        rows["new_config"]={**fresh,"target_id":fresh.get("target_id",GUIDE)}
    for name,row in rows.items():
        put(dest/(name+".json"),row)
    claims=[{"id":"s01","role":"edit_primary","public":pin(dest/"holdout.json"),"target_id":GUIDE},
            {"id":"s02","role":"stop","public":pin(dest/"no_target.json")}]
    if "new_config" in rows:
        fresh=rows["new_config"]
        claims.append({"id":"s03","role":"edit_independent","public":pin(dest/"new_config.json"),
                       "target_id":fresh["target_id"]})
    put(dest/"MODEL_PLAN.json",{"contract":CONTRACT,"model":"gpt-5.6-sol","effort":"medium",
                                 "session_seconds":540,"tool_cap":30,"formal":claims})
    put(dest/"FROZEN.json",{"contract":CONTRACT,"original_public":pin(original),"original_product":BASELINE,
          "candidate":pin(SOURCE.parent/"PRODUCT.json"),"rows":{key:pin(dest/(key+".json")) for key in rows},
          "new_configuration": pin(new_case) if new_case is not None else "not_qualified",
          "proof_of_infeasible_control":proof,
          "delivery_opportunity":"One moderate change from original per engineering row. Refused requests write zero. "
                                 "The joint failure control follows one successful original-guide preview.",
          "tolerance_mm":{"operator":.105,"reference_motion":.003,"native_write_reserve":.002},
          "limits":{"radius_mm":8.5,"peak_mm":1.02,"native_max_slope":.55,
                    "external_app_turn_s":540,"max_business_calls_per_turn":30,"parallel_owned_gui":1},
          "known_positive_denominators":{"face":3,"holdout":2},
          "field_before_scoring":"Existing source paths verified; complete healthy arrays held by the independent scorer only."})


def control_stage(rpc, owner, leaf, row, registration, before, name):
    scope = OLD.scope(rpc,row,registration)
    put(leaf/"SCOPE.json",scope)
    scope_ref=scope["bound"]["scope_ref"]
    base={"scope_ref":scope_ref, "edit":"repair_sparse","strength":"moderate"}
    if name=="external_edit":
        # Use the owned test socket to simulate an independent external edit.
        changed=BASE.gui_qa(owner,"EXTERNAL_ONLY",
                            'import bpy\nbpy.context.scene["he_027_external_edit"] = "independent"\n'
                            'bpy.context.view_layer.update()\nprint("owned external change confirmed")',leaf)
        need("owned external change confirmed" in changed,"No real external change")
        error,failed=prior.call(rpc,leaf,"EXTERNAL_PREVIEW","preview",**base,target_id=GUIDE)
        need(failed and "external_edit_reobserve_or_revert" in error.get("error",""),
             "External change did not invalidate the original preview")
        need(BASE.probe(owner,leaf,"AFTER_EXTERNAL",registration["object_name"])==before,
             "Refused external edit altered native mesh/key state")
        return {"status":"denied_external_change","error":error}
    draft = prior.request(rpc,leaf,"COMPATIBLE_PREVIEW","preview",**base,target_id=GUIDE)
    need(draft["status"]=="previewed","The compatible shared-corner guide did not produce a draft")
    accepted = draft["preview_ref"]
    active = BASE.probe(owner,leaf,"BEFORE_INFEASIBLE",registration["object_name"])
    read_args={"scope_ref":scope_ref,"preview_ref":accepted}
    infeasible = prior.request(rpc,leaf,"INFEASIBLE_READ","measure_sparse",**read_args,target_id="too-close")
    e=infeasible["target_evidence"]
    need(infeasible["status"]=="measured" and len(e["points"])==2,
         "Both individual requests must resolve in their native pixel windows")
    a,b=(point["interval_mm"] for point in e["points"])
    need(b[0]-a[1]>.00102 and b[1]<1.02,
         "Frozen same-triangle weights did not prove individual viability and joint conflict")
    denied,error=prior.call(rpc,leaf,"INFEASIBLE_PREVIEW","preview",**base,preview_ref=accepted,target_id="too-close")
    need(not error and denied.get("status")=="no_repair"
          and denied["existing_preview_ref"]==accepted and denied["wrote_shape_key"] is False
          and "joint" in denied.get("reason","") and "infeasible" in denied.get("reason",""),
         "Infeasible requests must preserve the current draft and explain the joint conflict")
    need(BASE.probe(owner,leaf,"AFTER_INFEASIBLE",registration["object_name"])==active,"An infeasible trial wrote native coordinates")
    still=prior.request(rpc,leaf,"SAME_DRAFT_READ","measure_sparse",**read_args,target_id=GUIDE)
    need(still["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],
         "Original shared-corner draft no longer readable after the refusal")
    reverted=prior.request(rpc,leaf,"REVERT_CURRENT","revert",preview_ref=accepted)
    need(reverted["base_evaluated_geometry_exact"] and
         BASE.probe(owner,leaf,"AFTER_REVERT",registration["object_name"])==before,
         "Revert did not restore exact original")
    return {"status":"denied_infeasible_and_original_restored","proof_interval_pair_mm":[a,b],
            "compatible_preview":draft,"denied":denied,"original_restored":reverted}


def controls(parent, name, row, source, gui, support):
    leaf=parent/name
    t0=now()
    owner=None
    record={"lane":name,"status":"failed","model_sessions":0}
    row=arm(row,"repair_sparse")
    row["limits"]={"strengths":["moderate"],"attempts":2}
    try:
        owner=prior.boot(leaf,row,source,support,gui)
        registration=read(checked(row["registration"]))
        REPAIR.prepare_owner(owner,leaf,registration["object_name"])
        cfg=configure(leaf,owner,row,source,support)
        untouched=BASE.probe(owner,leaf,"NATIVE_ORIGINAL",registration["object_name"])
        with REPAIR.r1.client(leaf/"ordinary",cfg,source["identity"]) as rpc:
            put(leaf/"TOOLS.json",rpc.rpc("tools/list",{}))
            control=control_stage(rpc,owner,leaf,row,registration,untouched,name)
        need(not list((leaf/"delivery").glob("*.blend")),"Control produced a saved file")
        put(leaf/"CONTROL.json",control)
        record.update(status=control["status"],proof=pin(leaf/"CONTROL.json"))
    except Exception:
        record["error"]=traceback.format_exc()
        print(record["error"],flush=True)
    finally:
        if owner is not None:
            try:
                record["gui_close"]=REPAIR.r1.closed_owner(owner)
            except Exception:
                record.update(status="cleanup_failed",cleanup_error=traceback.format_exc())
        record["wall_ns"]=now()-t0
        put(leaf/"RESULT.json",record)
    return record


def engineering(plan, cases, generation, source_root):
    source=select(source_root).product()
    manifest=read(plan)
    allowed={BASELINE,read(checked(manifest["candidate"]))["commit"]}
    recovery=ROOT/"intake/RECOVERY.json"
    if recovery.is_file():
        repaired=read(recovery)
        need(repaired["original_candidate"]==manifest["candidate"], "First-version lineage changed")
        allowed.add(read(checked(repaired["final_candidate"]))["commit"])
    need(manifest["contract"]==CONTRACT and source["commit"] in allowed, "Frozen engineering product changed")
    parent=ROOT/"engineering"/generation
    parent.mkdir(parents=True,exist_ok=False)
    put(parent/"RUN.json",{"plan":pin(plan),"cases":cases,"commit":source["commit"]})
    rows={name:read(checked(manifest["rows"][name])) for name in cases}
    gui=BASE.load_owner()
    gui.ASSET_SHAS={row["asset"]["sha256"]:name for name,row in rows.items()}
    support=gui.prepare()
    outcomes=[]
    for name,row in rows.items():
        if name in {"shared_infeasible","external_edit"}:
            outcome=controls(parent,name,row,source,gui,support)
        else:
            outcome=prior.run_lane(row,parent,name,"repair_sparse",source,gui,support,
                                   {"normal":UNCHANGED,"conflict":CONFLICT,"no_target":NO_TARGET}.get(name))
        outcomes.append(outcome)
        if "gui_close" not in outcome or outcome.get("status")=="cleanup_failed":
            break
    put(parent/"RESULT.json",{"plan":pin(plan),"commit":source["commit"],"lanes":outcomes,"model_sessions":0})


if __name__=="__main__":
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument("mode",choices=("export","freeze","engineering"))
    parser.add_argument("--commit")
    parser.add_argument("--new-case",type=Path)
    parser.add_argument("--original",action="store_true")
    parser.add_argument("--generation")
    parser.add_argument("--cases",nargs="+")
    cli=parser.parse_args()
    source=BASE_SOURCE if cli.original else SOURCE
    if cli.mode=="export":
        select(source).stage_source(cli.commit)
    elif cli.mode=="freeze":
        freeze(cli.new_case)
    else:
        engineering(ROOT/"intake/FROZEN.json",cli.cases or list(NAMES),cli.generation,source)
