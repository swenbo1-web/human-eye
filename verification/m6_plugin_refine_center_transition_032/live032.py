"""Ordinary product/Blender paths for the registered center transition."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback

import run032 as run
import live031 as last
import live030 as prior
import baseline030 as baseline

TOOL, ROOT, SESSION=run.SERVICE.TOOL,run.ROOT,run.SESSION
BASE, REPAIR, STD=run.BASE,run.REPAIR,run.STD
checked, need, now, pin, put, read=run.checked,run.need,run.now,run.pin,run.put,run.read


def ask(client, leaf, tag, op, **args):
    return last.call(client,leaf,tag,{"session_id":SESSION,"op":op,**args})


def ok(pair,status):
    return baseline.good(pair,status)


def offered(client, leaf, tag, packet, key):
    action=packet["next_actions"][key]
    need(action["tool"]==TOOL and action["arguments"]["session_id"]==SESSION,
         "Public action escaped the declared session")
    return last.call(client,leaf,tag,action["arguments"])


def medium(client,leaf,row,reg):
    baseline.SESSION=SESSION
    active=baseline.ordinary_medium(client,leaf,reg,row.get("goal","repair_measured"))
    if row["variant"]!="no_reference":
        need(all(active["preview"][key]==value for key,value in row["expected"]["medium"].items()),
             "032 medium differs from the actually reverted 031 medium")
    return active


def parameters(active,row):
    return {"scope_ref":active["scope"]["scope_ref"],"preview_ref":active["preview"]["preview_ref"],
            "permission_id":row["center_permission"]["permission_id"],"target_fraction":.5}


def measure(client,leaf,active,row,completion,tag):
    return ok(ask(client,leaf,tag,"measure_transition",**parameters(active,row),completion=completion),"measured")


def check_detected(trial):
    detector=trial["transition_detection"]
    need(detector["read_only"] is True and detector["writes"]==0 and detector["status"]=="measured",
         "First real preview hid its actual scoped measurement")
    return detector


def look(client,leaf,draft,row):
    views={}
    for view in row["view_sets"]:
        tag=view.upper()
        pair=ask(client,leaf,tag+"_WIRE","view_preview",preview_ref=draft["preview_ref"],view_set=view)
        value=ok(pair,"preview_view")
        proof=STD.previous.publication(pair[1],leaf/tag,draft["preview_ref"])
        need(set(proof["images"])==last.ROLES[view] and
             value["base_geometry_sha256"]==draft["comparison_before_geometry_sha256"] and
             value["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],
             "Fresh view does not depict the certified trial and actual selected medium")
        put(leaf/(tag+".json"),proof)
        views[view]=proof
    return views


def attempt_with_wrong_layer(client,leaf,reg):
    region=run.previous.old.public_capture(client,reg)["region_ref"]
    request={**BASE.scope_request(region,reg),"goal":"repair_measured","layer":"not_registered_skin"}
    refusal=ask(client,leaf,"WRONG_LAYER","bind",**request)
    need(refusal[1]["isError"],"An actual wrong-layer request bound to the editable main skin")
    return refusal[0]


def outlying_vertex(row):
    prior=read(checked(row["expected"]["baseline_full_measure"]))["selected_measure"]["points"]
    eligible=set(row["center_permission"]["inspection_vertices"])
    options=[p for p in prior if p["zone"]=="other_read_only_skin" and
             p["vertex"] not in eligible and p["classification"]=="remaining_dent"]
    return max(options,key=lambda p:(p["signed_target_mm"],-p["vertex"]))


def external_motion(owner,leaf,reg,point):
    obj=repr(reg["object_name"])
    vertex=point["vertex"]
    code=(f"import bpy\nobj=bpy.context.scene.objects[{obj}]\n"
          f"k=obj.data.shape_keys.key_blocks['Human Eye · Local Lift']\nv=k.data[{vertex}]\n"
          "print('BEFORE='+repr(tuple(v.co)))\nv.co.x+=0.00025\n"
          "obj.data.update()\nbpy.context.view_layer.update()\nprint('AFTER='+repr(tuple(v.co)))")
    result=BASE.gui_qa(owner,"QA_REAL_UNPERMITTED_COORDINATE_CHANGE",code,leaf)
    need("BEFORE=" in result and "AFTER=" in result,"The required real out-of-scope control edit did not execute")
    put(leaf/"EXTERNAL_VERTEX.json",{"public_bound":point,"observed_control":result})


def snapshot_control(owner,leaf,reg,tag):
    output=leaf/(tag+".npz")
    code=(f"import bpy,numpy as np\no=bpy.context.scene.objects[{reg['object_name']!r}]\n"
          "def co(rows):\n a=np.empty((len(rows),3),np.float32); rows.foreach_get('co',a.ravel()); return a\n"
          "dg=bpy.context.evaluated_depsgraph_get()\ne=o.evaluated_get(dg)\n"
          "k=o.data.shape_keys.key_blocks['Human Eye · Local Lift']\n"
          f"np.savez_compressed({str(output)!r}, evaluated=co(e.data.vertices), source=co(o.data.vertices), key=co(k.data))\n"
          "print('success')")
    need(not output.exists(),"Control native points must be captured once per stage")
    BASE.gui_qa(owner,tag,code,leaf)
    return pin(output)


def install_occlusion(owner,leaf,row,reg):
    prior_points=read(checked(row["expected"]["baseline_full_measure"]))["selected_measure"]["points"]
    # Freeze a point near the edge of the declared disk, so its occlusion does
    # not occlude the independently registered center or enlarge the edit area.
    center=[float(x)*reg["units_m"]*1000 for x in reg["point_world"]]
    scope=set(row["center_permission"]["inspection_vertices"])
    points=[p for p in prior_points if p["vertex"] in scope and p["classification"]=="remaining_dent"
            and p["vertex"] not in reg["source_vertices"]]
    def distance(p):
        return sum((a-b)**2 for a,b in zip(p["point_world_mm"],center,strict=True))
    target=max(points,key=lambda p:(distance(p),-p["vertex"]))
    value=reg["units_m"]*1000
    point=[float(x)/value for x in target["point_world_mm"]]
    direction=reg["visibility_ray"]["direction_world"]
    code=(f"import bpy\nfrom mathutils import Vector\np=Vector({point!r}); d=Vector({direction!r}).normalized()\n"
          f"q=p-d*{3./value!r}; a=d.orthogonal().normalized()*{0.85/value!r}; b=d.cross(a)\n"
          "name='QA 032 occlusion control'\nmesh=bpy.data.meshes.new(name)\n"
          "mesh.from_pydata([q-a-b,q+a-b,q+a+b,q-a+b],[],[(0,1,2,3)]); mesh.update()\n"
          "o=bpy.data.objects.new(name,mesh); bpy.context.scene.collection.objects.link(o)\n"
          "bpy.context.view_layer.update()\n"
          f"hit,loc,n,face,saw,mat=bpy.context.scene.ray_cast(bpy.context.evaluated_depsgraph_get(),p-d*{20./value!r},d,distance={25./value!r})\n"
          "print('ACTUAL_RAY='+repr(bool(hit and saw.original == o)))")
    receipt=BASE.gui_qa(owner,"INSTALL_SCOPED_OPTICAL_OCCLUDER",code,leaf)
    need("ACTUAL_RAY=True" in receipt,"Real visibility-ray witness did not see the private occluder")
    put(leaf/"OCCLUDED_NATIVE_VERTEX.json",{"target":target,"ray":receipt})
    return target


def flow(client,leaf,owner,row,reg):
    variant=row["variant"]
    if variant=="wrong_layer":
        native=BASE.probe(owner,leaf,"ORIGINAL_NATIVE",reg["object_name"])
        proof=attempt_with_wrong_layer(client,leaf,reg)
        prior.assert_retained(owner,leaf,reg,native,"WRONG_LAYER_RETAINED")
        return {"status":"wrong_layer_refused","result":proof}
    occluded=install_occlusion(owner,leaf,row,reg) if variant=="occluded" else None
    active=medium(client,leaf,row,reg)
    original=BASE.probe(owner,leaf,"SELECTED_MEDIUM_NATIVE",reg["object_name"])
    if variant=="no_reference":
        unknown=measure(client,leaf,active,row,"center_and_transition","WITHOUT_REFERENCE")
        need(unknown["transition"]["status"]=="insufficient_evidence"
             and "preview_transition" not in unknown.get("next_actions",{}),"Unknown reference offered a write")
        trial=ok(ask(client,leaf,"TRY_WITHOUT_REFERENCE","preview_transition",**parameters(active,row)),"no_repair")
        prior.assert_retained(owner,leaf,reg,original,"NO_REFERENCE_RETAINED")
        return {"status":"missing_reference_preserved","measure":unknown,"trial":trial}
    if row["case"]=="face":
        strict=measure(client,leaf,active,row,"every_inner_half","STRICT_READ")
        need(strict["transition"]["status"]!="proposed" and
             "preview_transition" not in strict.get("next_actions",{}),"Unattainable every-point request offered a write")
        strict_trial=ok(ask(client,leaf,"STRICT_WRITE_ATTEMPT","preview_transition",**parameters(active,row),
                            completion="every_inner_half"),"no_repair")
        need(strict_trial["wrote_shape_key"] is False,"Strict impossible request wrote")
        prior.assert_retained(owner,leaf,reg,original,"STRICT_NATIVE_RETAINED")
    proposal=measure(client,leaf,active,row,"center_and_transition","TRANSITION_READ")
    prior.assert_retained(owner,leaf,reg,original,"READ_ONLY_RETAINED")
    need(proposal["transition"]["status"]=="proposed",
         "Locked regional solve refused: "+proposal["transition"].get("reason","missing option"))
    returned=offered(client,leaf,"ACTUAL_TRANSITION_PREVIEW",proposal,"preview_transition")
    if not returned[1]["isError"] and returned[0]["status"]=="no_repair":
        prior.assert_retained(owner,leaf,reg,original,"ROLLBACK_AFTER_PREVIEW_REFUSAL")
        return {"status":"preview_refused_preserved","preview":returned[0]}
    draft=ok(returned,"previewed")
    detector=check_detected(draft)
    need(draft["base_geometry_sha256"]==active["preview"]["base_geometry_sha256"] and
         draft["comparison_before_geometry_sha256"]==active["preview"]["evaluated_geometry_sha256"] and
         draft["evaluated_geometry_sha256"]!=draft["comparison_before_geometry_sha256"] and
         draft["shape_key_coordinate_sha256"]==proposal["transition"]["projected_key_sha256"],
         "Real native output differs from the typed bounded offer")
    native=BASE.probe(owner,leaf,"REAL_PREVIEW_BEFORE_READ",reg["object_name"])
    review=ok(ask(client,leaf,"READ_DETECTION_POINTS","review",preview_ref=draft["preview_ref"],
                  detection_detail="points"),"reviewed")
    need(review["transition_detection"]["writes"]==0 and
         review["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],
         "Point detail is not the same actual draft or performed a geometry write")
    prior.assert_retained(owner,leaf,reg,native,"POINT_READ_NATIVE_RETAINED")
    choice={"preview_ref":draft["preview_ref"],"review_ref":review["review_ref"],
            "operation_id":row["case"]+"-"+variant+"-032","delivery":"save_copy_and_reopen"}
    if variant=="external":
        mark=outlying_vertex(row)
        before=snapshot_control(owner,leaf,reg,"NATIVE_VALID_TRIAL_FOR_EXTERNAL_CONTROL")
        external_motion(owner,leaf,reg,mark)
        after=snapshot_control(owner,leaf,reg,"NATIVE_CHANGED_TRIAL_FOR_EXTERNAL_CONTROL")
        changed=BASE.probe(owner,leaf,"ACTUAL_INVALID_DRAFT",reg["object_name"])
        need(changed!=native,"Outside-native alteration was empty")
        blocked_review=ask(client,leaf,"STALE_SCOPE_DETECTION","review",preview_ref=draft["preview_ref"])
        blocked_save=ask(client,leaf,"UNPERMITTED_EXTERNAL_SAVE","commit",**choice)
        for pair in (blocked_review,blocked_save):
            prior.refused(pair,"external")
        prior.assert_retained(owner,leaf,reg,changed,"EXTERNAL_EDIT_RETAINED")
        return {"status":"external_edit_refused","preview":draft,"external_native_vertex":mark,
                "actual_native_before":before,"actual_native_after":after}
    if occluded is not None:
        unknown,=[point for point in review["transition_detection"]["points"]
                  if point["source_vertex"]==occluded["vertex"]]
        need(unknown["classification"]=="unknown" and unknown["signed_residual_mm"] is None
             and unknown["within_authorized_write_support"] is False,
             "Visibility-hidden point was asserted as a defect or included for motion")
        put(leaf/"OCCLUSION_DETECTOR_RESULT.json",unknown)
    if variant in {"revert","occluded"} or review["checks"]["status"]!="pass":
        if variant not in {"revert","occluded"}:
            prior.refused(ask(client,leaf,"REJECT_UNSAFE_DRAFT","commit",**choice),"required_checks")
        reverted=ok(ask(client,leaf,"RESTORE_SELECTED_MEDIUM","revert",preview_ref=draft["preview_ref"]),"reverted")
        need(reverted["restored_selected_preview_ref"]==active["preview"]["preview_ref"] and
             reverted["evaluated_geometry_sha256"]==active["preview"]["evaluated_geometry_sha256"],
             "Trial rollback did not restore the real accepted preview")
        prior.assert_retained(owner,leaf,reg,original,"REVERT_NATIVE_RETAINED")
        prior.refused(ask(client,leaf,"OLD_TRIAL_STALE","review",preview_ref=draft["preview_ref"]),
                      "preview_reference_expired")
        return {"status":({"revert":"reverted_qualified","occluded":"occluded_point_unknown"}.get(variant)
                          or "unsafe_reverted"),
                "preview":draft,"review":review,"revert":reverted}
    no_saved=ok(ask(client,leaf,"DIRECT_COMMIT_WITHOUT_PHOTOS","commit",**choice),"awaiting_visual_review")
    need(no_saved["saved"] is False,"An unpictured actual draft was delivered")
    last.proof_no_write(leaf)
    views=look(client,leaf,draft,row)
    after_view=ok(ask(client,leaf,"SAME_DRAFT_AFTER_PHOTOS","review",preview_ref=draft["preview_ref"]),"reviewed")
    need(after_view["transition_detection"]["status"]==detector["status"] and
         after_view["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],
         "Reading actual images changed the detector state or source")
    choice["review_ref"]=after_view["review_ref"]
    saved=ok(ask(client,leaf,"SELECTED_AND_SAVED","commit",**choice),"saved")
    need(BASE.probe(owner,leaf,"LIVE_AFTER_SAVE",reg["object_name"])==native,
         "Native staging modified the live accepted draft")
    return {"status":"saved","source_medium":active["preview"],"preview":draft,"review":review,
            "views":views,"save":saved,"operation_id":choice["operation_id"]}


def experiment(root,name,variant,gui,support,source):
    began=now()
    leaf=root/(name if variant=="positive" else name+"_"+variant)
    owner=None
    report={"case":name,"variant":variant,"status":"failed"}
    try:
        row=run.row(name,variant)
        owner=STD.boot(leaf,row,source,support,gui)
        reg=read(checked(row["registration"]))
        REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        cfg=run.configure(leaf,owner,row,source,support)
        with REPAIR.r1.client(leaf/"ordinary",cfg,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            stage=flow(client,leaf,owner,row,reg)
        put(leaf/"STAGE.json",stage)
        pid=owner.pid
        report["gui_close"]=REPAIR.r1.closed_owner(owner)
        owner=None
        need(report["gui_close"]["status"]=="pass","Ordinary Blender ownership is not clean")
        report.update(status=stage["status"],stage=pin(leaf/"STAGE.json"))
        if stage["status"]=="saved":
            last.SESSION=SESSION
            with REPAIR.r1.client(leaf/"independent_product_reopen",cfg,source["identity"]) as client:
                observed=last.verify(client,leaf,stage,pid,name,variant)
            report.update(status="saved_verified",reopen=observed,delivery=pin(Path(stage["save"]["path"])))
    except Exception:
        report.update(status="failed",error=traceback.format_exc())
        print(report["error"],flush=True)
    finally:
        if owner is not None:
            try:
                report["gui_close"]=REPAIR.r1.closed_owner(owner)
            except Exception:
                report.update(status="cleanup_failed",cleanup_error=traceback.format_exc())
        leaf.mkdir(exist_ok=True,parents=True)
        report["wall_ns"]=now()-began
        put(leaf/"RESULT.json",report)
        print(name,variant,report["status"],round(report["wall_ns"]/1e9,3),flush=True)
    return report


def execute(generation,cases):
    source=run.select("B").product()
    root=ROOT/"engineering"/generation
    root.mkdir(exist_ok=False,parents=True)
    gui=BASE.load_owner()
    gui.ASSET_SHAS={run.row(name)["asset"]["sha256"]:name for name in run.CASES}
    support=gui.prepare()
    results=[]
    for token in cases:
        name,_,variant=token.partition(":")
        report=experiment(root,name,variant or "positive",gui,support,source)
        results.append(report)
        if report.get("gui_close",{}).get("status")!="pass":
            break
    put(root/"RESULT.json",{"candidate":run.product_pin("B"),"intake":pin(run.INPUTS),"cases":results})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation",required=True)
    parser.add_argument("cases",nargs="+",choices=(*run.CASES,"face:wrong_layer","face:no_reference",
                                               "face:external","face:revert","face:occluded"))
    args=parser.parse_args()
    execute(args.generation,args.cases)
