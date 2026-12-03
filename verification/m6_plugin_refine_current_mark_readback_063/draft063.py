"""Create one established live stroke, prove native identities, read it and revert normally."""
from pathlib import Path
import argparse
from unittest.mock import patch

import numpy as np

import run063 as run


ROOT, OLD, prior = run.ROOT, run.OLD, run.previous
need, read, put, pin, checked = run.need, run.read, run.put, run.pin, run.checked
KINDS={"light":("light","half"),"moderate":("moderate","full")}
STRENGTHS=("light","moderate")


def approved(kind):
    if kind=="light":
        path=run.HISTORY_HALF/"EXPLICIT_HALF_PREVIEW.json"
        saved=read(path)
        args=saved["args"]
    else:
        path=run.HISTORY_FULL/"TRUE_QUALIFIED_TRIAL.json"
        saved=read(path)
        args=saved["arguments"]
    historical=saved["body"]
    need(historical["status"]=="previewed" and historical["strength"]==kind, "Untrusted source draft operation")
    return args, historical, pin(path)


def configure(leaf, owner, row, source, support, original):
    common=run.options(leaf,owner,row,source,support,original,strengths=STRENGTHS)
    options=read(common)
    options["local_refine"]["partial_light"]=True
    path=leaf/"LIVE_TRUSTED_DRAFT_063.json"
    put(path,options)
    return path


def native_check(before, active, registration, guide, approved_draft):
    with np.load(before,allow_pickle=False) as a, np.load(active,allow_pickle=False) as b:
        need(np.array_equal(a["triangles"],b["triangles"]) and np.array_equal(a["matrix"],b["matrix"]),
             "Trial changed native row identity or pose")
        delta=(b["world"]-a["world"])*registration["units_m"]*1000.
        origin=np.asarray(registration["view_direction_outward"],dtype=np.float64)
        origin/=np.linalg.norm(origin)
        scope=set(registration["transition_vertices"])
        hard=set().union(*registration["hard_regions"].values())
        changes=set(np.flatnonzero(np.any(delta!=0.,axis=1)).tolist())
        need(changes and changes<=scope and not changes & hard,"Actual native trial changed a hard or out-of-scope row")
        marks=[]
        for row in guide["points"]:
            face=row["triangle"]
            triangle=a["triangles"][face]
            vector=np.array(row["barycentric"])@delta[triangle]
            axial=float(vector@origin)
            marks.append({"triangle":face,"vertices":triangle.tolist(),"actual_world_delta_mm":vector.tolist(),
                          "actual_outward_mm":axial,"actual_lateral_mm":float(np.linalg.norm(vector-axial*origin))})
    return {"base":pin(before),"active":pin(active),"actual_marks":marks,"moved_vertices":len(changes),
            "hard_coordinates_unchanged":True,"out_of_scope_coordinates_unchanged":True,
            "evaluated_geometry_sha256":approved_draft["evaluated_geometry_sha256"]}


def create(ask, info, kind):
    reg, row=info["registration"],info["row"]
    leaf=info["leaf"]
    observation, denied=ask("OPERATOR_SOURCE","human_eye_scene_observe",{
        "session_id":run.SESSION,"response_detail":"full","include_image":False,"query":{
            "mode":"source_region","region":{"object":{"name":reg["object_name"]},"source_triangle_indices":[reg["source_triangle"]]},
            "reference":{"name":reg["object_name"]},"requested_facts":["surface_proximity"]}})
    need(not denied,"Operator could not read the approved source")
    region=observation["region_ref"]
    b=OLD.prior.OLD.service.BASE.scope_request(region,reg)
    bound,error=ask("OPERATOR_BIND",OLD.tool,{**b,"op":"bind","session_id":run.SESSION,"goal":"repair_sparse"})
    need(not error and bound["status"]=="bound" and bound["goal"]=="repair_sparse","Real same-provider sparse binding failed")
    args, expected, historical=approved(kind)
    request={**args,"session_id":run.SESSION,"scope_ref":bound["scope_ref"]}
    preview,error=ask("OPERATOR_PREVIEW",OLD.tool,request)
    need(not error and preview["status"]=="previewed","The original permitted brush did not make a true draft")
    info["draft_created"]=preview
    need(preview["evaluated_geometry_sha256"]==expected["evaluated_geometry_sha256"]
         and preview["shape_key_coordinate_sha256"]==expected["shape_key_coordinate_sha256"],
         "Fresh actual draft differs from the independently sealed expected geometry")
    active=OLD.native.capture_native(info["owner"],leaf,"active_draft",reg)
    active_probe=OLD.BASE.probe(info["owner"],leaf,"ACTIVE_KEY_STATE",reg["object_name"])
    bank=row["sparse_targets"]
    bank=bank if "guides" in bank else read(checked(bank))
    guide,=[g for g in bank["guides"] if g["target_id"]==row["target_id"]]
    points=native_check(info["before"],active,reg,guide,expected)
    info.update(bound=bound,active=active,active_probe=active_probe,native_points=points,
                refs={"scope_ref":bound["scope_ref"],"preview_ref":preview["preview_ref"],"target_id":row["target_id"]})
    put(leaf/"REAL_ACTIVE_DRAFT.json",{"preview":preview,"scoped_current_identity":info["refs"],
                                      "original_truth_receipt":historical,"actual_native":points})
    return info


def points(ask, info, tag, **kwargs):
    return ask(tag,OLD.tool,{"session_id":run.SESSION,"op":"measure_sparse",
                              **info["refs"],"measurement_detail":"points",**kwargs})


def revert(ask, info):
    leaf=info["leaf"]
    active=info["draft_created"]["preview_ref"]
    back,error=ask("OPERATOR_REVERT",OLD.tool,{"op":"revert","session_id":run.SESSION,"preview_ref":active})
    need(not error and back["status"]=="reverted" and back["base_evaluated_geometry_exact"],"Standard rollback failed")
    after=prior.unchanged(leaf,info["owner"],info["registration"],info["before"],info["before_probe"],"after_revert")
    return back,after


def same_live_state(info, stage):
    return prior.unchanged(info["leaf"],info["owner"],info["registration"],info["active"],info["active_probe"],stage)


def engineering(generation, kind, source, commit):
    path=ROOT/"ordinary"/generation
    path.mkdir(parents=True,exist_ok=False)
    row,manifest=prior.case_input("yunhex")
    product=run.selected_product(source,commit)
    put(path/"PLAN.json",{"contract":run.CONTRACT,"product":product,"fixture":pin(manifest),"kind":kind,
                          "original":approved(kind)[2],"common_strengths":list(STRENGTHS),"max_explicit_trials":1,"models":0})
    configuration=OLD.scope_config

    def owner_settings(leaf,owner,row,source,support,arm,guide):
        return configure(leaf,owner,row,source,support,configuration)

    def stage(rpc, leaf, owner, row, registration, before, before_probe, *, mode, audit, external_change=False):
        def ask(tag, tool, args):
            body, wire=OLD.native.tool(rpc,leaf,tag,tool,args)
            return body,wire["isError"]
        info={"leaf":leaf,"owner":owner,"row":row,"registration":registration,"before":before,"before_probe":before_probe}
        try:
            create(ask,info,kind)
            report,error=points(ask,info,"CURRENT_MARK_POINTS")
            explicit,explicit_error=points(ask,info,"CURRENT_AFTER_CAP_WITH_STRENGTH",strength=kind,target_completion="full_only")
            old,old_error=ask("CURRENT_LEGACY_MEASURE",OLD.tool,{"session_id":run.SESSION,"op":"measure_sparse",**info["refs"]})
            review,review_error=ask("CURRENT_PROTECTION_REVIEW",OLD.tool,{"session_id":run.SESSION,"op":"review",
                                                                       "preview_ref":info["refs"]["preview_ref"]})
            wrong,wrong_error=points(ask,info,"WRONG_DRAFT",preview_ref="local-refine-preview:"+("0"*32))
            invalid,invalid_error=points(ask,info,"UNKNOWN_STRENGTH",strength="maximum")
            half_conflict,conflict_error=points(ask,info,"CONFLICTING_PLAN",strength=kind,target_completion="allow_half")
            audit.update(report=report,explicit=explicit,legacy=old,review=review,wrong=wrong,invalid=invalid,half_conflict=half_conflict,
                         same_native=same_live_state(info,"after_mark_read"))
            identity=info["draft_created"]["evaluated_geometry_sha256"]
            need(not error and not explicit_error and not old_error and not review_error
                 and all(p["evaluated_geometry_sha256"]==identity for p in (report,explicit,old,review))
                 and len(report["current_mark_readback"]["marks"])==2 and "current_mark_readback" not in old
                 and wrong_error and invalid_error and conflict_error, "Live same-draft evidence, legacy or fail-closed controls differ")
        finally:
            if info.get("draft_created"):
                back,after=revert(ask,info)
                audit.update(revert=back,after_revert=after)
        stale,stale_error=points(ask,info,"REVERTED_DRAFT",preview_ref=info["refs"]["preview_ref"])
        need(stale_error and "current_mark_readback" not in stale, "Old reverted ref acquired current point evidence")
        without_ref={key:value for key,value in info["refs"].items() if key!="preview_ref"}
        original,original_error=ask("ORIGINAL_AFTER_REVERT",OLD.tool,{"op":"measure_sparse","session_id":run.SESSION,
                                             **without_ref,"measurement_detail":"points"})
        need(not original_error and original["preview_ref"] is None and
             original["evaluated_geometry_sha256"]==info["draft_created"]["base_geometry_sha256"] and
             len(original["current_mark_readback"]["marks"])==2, "Legitimate no-preview read after revert did not identify original")
        audit.update(status="live_read_and_true_revert_verified",refusal_for_reverted_ref=stale,
                     restored_original_marks=original,
                     after_expired_check=prior.unchanged(leaf,owner,registration,before,before_probe,"after_stale_read"))

    with patch.object(OLD,"scope_config",owner_settings),patch.object(OLD,"stage",stage):
        actual=OLD.run_case(path/"A",row,arm="A",source_dir=source,expected_commit=commit,mode="read_only")
    ok=actual["status"]=="live_read_and_true_revert_verified" and actual.get("gui_close",{}).get("status")=="pass"
    put(path/"RESULT.json",{"status":"pass" if ok else "failed","kind":kind,"models":0,"ordinary":pin(path/"A/RESULT.json")})
    return ok


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("kind",choices=tuple(KINDS))
    cli.add_argument("--source",type=Path,required=True)
    cli.add_argument("--commit",required=True)
    args=cli.parse_args()
    raise SystemExit(0 if engineering(args.generation,args.kind,args.source,args.commit) else 1)
