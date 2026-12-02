"""Fixed-face ordinary-lift controls with real owned Blender and production stdio."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_ordinary_intent_039"))
import run039 as previous
import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OCCLUDED-FACE-040")
CONTRACT_COMMIT = "fe1d81b1df977f0130194f32089d2bb4d21e5835"
CONTRACT = CONTRACT_COMMIT + ":docs/M6_PLUGIN_REFINE_OCCLUDED_FACE_040_TASK.md"
DESIGN = CONTRACT_COMMIT + ":verification/m6_ordinary_intent_039_review/RESULTS.json"
BLOB = "5f9b1cdfbd07fad972f100eccca78edf9fda5a59"
START = "0207d9ed42bba621088ea881fe875386b820dc13"
A = "194ea4812286e86ad79eb484a83a737e4d4c16ea"
SESSION = "local-refine-040"
INTAKE = ROOT / "intake/FROZEN.json"
BOUND_039 = previous.ROOT
OLD_WIND = BOUND_039 / "engineering/ordinary_004/B_midgap"
BASE, REPAIR, TOOL = previous.BASE, previous.REPAIR, previous.TOOL
read, put, pin, checked, need, now = previous.read, previous.put, previous.pin, previous.checked, previous.need, previous.now
SEQUENCE = (("wind","front","subtle"), ("face","front","subtle"), ("wind","open","subtle"),
            ("wind","open","light"), ("face","open","subtle"), ("wind","behind","subtle"),
            ("face","behind","subtle"), ("wind","still","subtle"))
CASE_NAMES = {f"{x}_{y}_{z}":(x,y,z) for x,y,z in SEQUENCE}


def git_data(object_ref):
    return subprocess.check_output(["git","show",object_ref],cwd=HERE.parents[1])


def freeze():
    blob = subprocess.check_output(["git","rev-parse",CONTRACT],cwd=HERE.parents[1],text=True).strip()
    need(blob==BLOB,"Contract differs from frozen planning object")
    data=read(BOUND_039/"intake/FROZEN.json")
    design=json.loads(git_data(DESIGN))
    face=design["prospective_face_control"]
    wind=design["archived_occluded_surface"]
    wings=read(OLD_WIND/"FIRST_HITS.json")
    prior={key:pin(OLD_WIND/name) for key,name in {
        "before":"NATIVE_BEFORE.npz","subtle":"NATIVE_SUBTLE.npz","rays":"FIRST_HITS.json",
        "review":"SUBTLE_LOCAL_REVIEW.json","revert":"SUBTLE_REVERT.json"}.items()}
    INTAKE.parent.mkdir(parents=True,exist_ok=False)
    plan={"cycle":ROOT.name,"contract":CONTRACT,"blob":blob,"implementation_start":START,
          "source_A":A,"planning_geometry":DESIGN,"assets":data["assets"],"previous_actual_wind":prior,
          "test_order":SEQUENCE,"limits":previous.LIMITS,
          "limits_and_accounting":"unchanged request absolute budget and trial limits; report per physical stage, full host lifetime, work and bounded intermediate data",
          "registered_fixture":{
              "wind":{"triangle":wind["hidden_native_face"],"vertices":wind["vertices"],
                      "weights":wind["barycentric_before"],"front":wings["foreground_mesh"]["world_vertices"],
                      "name":wings["foreground_mesh"]["name"],"axis":0,"native_center":wings["anchor_world"][0],
                      "archived_exact_mm":wind["same_material_point_outward_change_mm_exact"]},
              "face":{"triangle":face["moving_face"],"vertices":face["vertices"],"weights":face["material_center_weights"],
                      "front":face["plate_front_world_m_xyz"],"name":"QA · 040 local first-layer plate",
                      "axis":2,"native_center":face["surface_center_world_m_xyz"][2],
                      "archived_motion_mm":face["original_039_same_point_motion_mm"]}},
          "optional_still_fixture":"freeze pure geometry before B; a positive front ray on stationary registered skin with exact projected disjointness from every moved triangle",
          "model_sessions":0,"deployment":False}
    put(INTAKE,plan)


def bind_support():
    previous.ROOT,previous.SESSION,previous.CONTRACT=ROOT,SESSION,CONTRACT
    previous.BASELINE=A
    previous.FOLDERS={"A":"stock","B":"candidate"}
    previous.row=row


def row(case):
    family,condition,strength=CASE_NAMES[case]
    # Panel installation is done after owned original pose admission, before the measured route.
    return {"id":case,"arm":"A","family":family,"condition":"open","strength":strength,
            "session":SESSION,"goal":"lift_dent","limits":previous.LIMITS,**read(INTAKE)["assets"][family]}


def plate(family,condition):
    if condition=="open":
        return None
    if condition=="still":
        return read(ROOT/"intake/STILL_FIXED.json")["fixture"]
    fixture=read(INTAKE)["registered_fixture"][family]
    if condition=="behind":
        fixture["front"]=[[fixture["native_center"]-.004 if i==fixture["axis"] else v
                          for i,v in enumerate(p)] for p in fixture["front"]]
    return fixture


def live_witness_code(reg, fixture, path, install=False):
    return "reg="+repr(reg)+"\nfixture="+repr(fixture)+"\npath="+repr(str(path))+"\ninstall="+repr(install)+"\n"+"""
import bpy,json
from mathutils import Vector
from pathlib import Path
s=bpy.context.scene
obj=s.objects[reg["object_name"]]
if fixture is not None and install:
    assert fixture["name"] not in s.objects
    mesh=bpy.data.meshes.new(fixture["name"])
    mesh.from_pydata(fixture["front"],[],[(0,1,2,3)])
    mesh.update()
    screen=bpy.data.objects.new(fixture["name"],mesh)
    s.collection.objects.link(screen)
    bpy.context.view_layer.update()
dg=bpy.context.evaluated_depsgraph_get()
ev=obj.evaluated_get(dg); mesh=ev.data; mesh.calc_loop_triangles()
q=mesh.loop_triangles[reg["source_triangle"]]
a=sum((float(w)*(ev.matrix_world@mesh.vertices[i].co) for i,w in zip(q.vertices,reg["barycentric"])),Vector())
eye=Vector(reg["visibility_ray"]["origin_world"])
out=Vector(reg["view_direction_outward"]); axis=max(range(3),key=lambda i:abs(out[i]))
witnesses=[("anchor",a)]
target=None; corners=None
if fixture is not None:
    t=mesh.loop_triangles[fixture["triangle"]]
    assert list(t.vertices)==fixture["vertices"]
    target={"native_row":int(t.index),"polygon":int(t.polygon_index),"vertex_ids":list(t.vertices),
            "corners_world":[list(ev.matrix_world@mesh.vertices[i].co) for i in t.vertices],
            "material_index":int(mesh.polygons[t.polygon_index].material_index)}
    corners=[list(v.co) for v in s.objects[fixture["name"]].data.vertices]
    c=sum((Vector(v) for v in corners),Vector())/4
    witnesses.extend(("native_corner_"+str(i),Vector(co)) for i,co in enumerate(target["corners_world"]))
    witnesses.extend(("panel_corner_"+str(i),Vector(v)) for i,v in enumerate(corners))
    witnesses.append(("panel_midpoint",c))
rays={}
for name,pos in witnesses:
    start=pos.copy(); start[axis]=eye[axis]
    hit,location,normal,raw,owner,matrix=s.ray_cast(dg,start,-out,distance=reg["visibility_ray"]["max_distance_world"])
    ray={"starts":list(start),"tested":list(pos),"outward":list(out),"hit_owner":owner.original.name if hit else None,
         "hit_native_polygon":int(raw) if hit else None,"hit_world":list(location) if hit else None}
    rays[name]=ray
with Path(path).open("x",encoding="utf-8") as dst:
    json.dump({"rays":rays,"plate_world":corners,"plate_name":fixture["name"] if fixture else None,
               "target":target,"frame":[s.frame_current,s.frame_subframe],"source_object":obj.name},
              dst,ensure_ascii=False,indent=2)
print("040_FIRST_LAYER_WITNESSES")
"""


def qa_layer(info, leaf, tag, fixture, *, install=False):
    path=leaf/(tag+".json")
    BASE.gui_qa(info["owner"],tag+"_RPC",live_witness_code(info["registration"],fixture,path,install),leaf)
    return read(path)


def check_setup(w,reg,mode):
    rays=w["rays"]
    need(rays["anchor"]["hit_owner"]==reg["object_name"],"Frozen foreground moved registration anchor")
    if mode=="open":
        return
    for name,r in rays.items():
        if name.startswith("native_corner_"):
            need(r["hit_owner"]!=w["plate_name"],"Foreground extends to original corner")
    center=rays["panel_midpoint"]
    if mode in ("front","still"):
        need(center["hit_owner"]==w["plate_name"],"Frozen foreground does not first-hit actual ray")
    else:
        need(center["hit_owner"]==reg["object_name"] and center["hit_native_polygon"]==w["target"]["polygon"],
             "Behind fixture does not show the original target polygon first")


def measure_case(draft,review):
    profile=review["local_profile"]
    need(profile["binding"]["preview_ref"]==draft["preview_ref"] and
         profile["binding"]["current_geometry_sha256"]==draft["evaluated_geometry_sha256"],"Wrong draft measurement")
    return {k:{"status":v["status"],"sag_mm":v.get("after",{}).get("center_sag_mm")}
            for k,v in profile["sections"].items()}


def read_and_save(rpc, leaf, info, draft, strength):
    ref=draft["preview_ref"]
    observed,media=previous.edit(rpc,leaf,"FULL_PNG","view_preview",preview_ref=ref,
                                 view_set="complete",status="preview_view")
    images=previous.prior.capture(media,leaf/"official_png",observed,draft)
    review,raw=previous.edit(rpc,leaf,"ORDINARY_REVIEW","review",preview_ref=ref,
                             profile_detail="summary",status="reviewed")
    need(previous.prior.protected(review["checks"]),"Current actual draft did not pass native checks")
    need(review["preview_ref"]==ref,"Review did not attest actual current draft")
    readings=measure_case(draft,review)
    action=BASE.commit_request(draft,review,"040-"+strength)
    # Call the supported normal commit, independently of any menu/hint.
    saved,body=previous.edit(rpc,leaf,"ACTUAL_DIRECT_COMMIT","commit",**action)
    return images,review,readings,saved,body


def inspect_saved(leaf,info,saved,preview):
    connector=previous.prior.verify_delivery(leaf,info,saved)
    artifact=pin(Path(saved["path"]))
    _,native,state=previous.cold_snapshot(leaf/"cold_scene",artifact,info,saved["layer"],render=False)
    ref=previous.audit.product_wire_geometry(native)
    checked_geometry=ref==preview["evaluated_geometry_sha256"]
    reuse=native["key_exercise"]
    need(checked_geometry and reuse["restored_geometry_exact"] and
         all(connector["verification"]["readback"]["checks"].values()),"Independent reopened appeared inexact")
    with np.load(leaf/"NATIVE_TRIAL.npz",allow_pickle=False) as trial:
        need(np.array_equal(trial["world"],state["world"]) and np.array_equal(trial["triangles"],state["triangles"]),
             "Actual independent scene geometry differs from offered preview")
    return {"connector":pin(leaf/"INDEPENDENT_REOPEN.json"),"artifact":artifact,
            "new_blender":pin(leaf/"cold_scene/NATIVE_REOPEN.json"),"native":pin(leaf/"cold_scene/NATIVE.npz"),
            "relative_key_reversible":reuse}


def ordinary_case(key,folder,arm):
    family,mode,strength=CASE_NAMES[key]
    leaf=folder/key
    began=now()
    result={"status":"failed","case":key,"arm":arm,"section":family,"condition":mode,"dose":strength}
    saved=info=None
    try:
        with previous.slot(key,leaf,arm=arm) as info:
            reg=info["registration"]
            fx=plate(family,mode)
            before=qa_layer(info,leaf,"FIRST_LAYER_BEFORE",fx,install=True)
            check_setup(before,reg,mode)
            native=previous.capture_native(info["owner"],leaf,"fixture_base",reg)
            need(not previous.geometry(leaf,reg,native)["moved_vertices"],"Fixture altered the target")
            with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
                source,_=previous.observed(rpc,leaf,reg,tag="ACTUAL_SOURCE_REGION")
                request=BASE.scope_request(source["region_ref"],reg)
                bound,_=previous.edit(rpc,leaf,"ACTUAL_BIND","bind",status="bound",**request)
                draft,wire=previous.edit(rpc,leaf,"ACTUAL_PREVIEW","preview",scope_ref=bound["scope_ref"],
                         edit="lift_dent",direction="surface_outward",strength=strength)
                result.update(preview=draft,preview_error=wire["isError"])
                native=previous.capture_native(info["owner"],leaf,"trial",reg)
                change=previous.geometry(leaf,reg,native)
                result["motion"]=change
                result["native"]=pin(native)
                qa_layer(info,leaf,"FIRST_LAYER_AFTER",fx)
                should_stop=arm=="B" and mode=="front"
                if should_stop:
                    need(draft.get("status")!="previewed" and change["moved_vertices"]==0,
                         "Protected region received an accepted or real occluded draft")
                    evidence=draft.get("deformation_visibility")
                    need(evidence and evidence["status"] in {"occluded","unknown"},"No independent deformation-area veto")
                    result["visibility"]=evidence
                    # Neither this trial request, nor direct guessed identities can write a delivery.
                    absent_ref="local-refine-preview:not-issued-040"
                    for op,extra in (("view_preview",{"preview_ref":absent_ref,"view_set":"complete"}),
                                     ("review",{"preview_ref":absent_ref}),
                                     ("commit",{"preview_ref":absent_ref,"review_ref":"never-reviewed",
                                      "operation_id":"blocked-040","delivery":"save_copy_and_reopen"})):
                        rejected,error=previous.edit(rpc,leaf,"REJECTED_"+op.upper(),op,**extra)
                        need(error["isError"],f"Unissued occluded draft accepted {op}")
                    repeat,_=previous.edit(rpc,leaf,"REPEAT_REFUSAL","preview",scope_ref=bound["scope_ref"],
                         edit="lift_dent",direction="surface_outward",strength=strength)
                    need(repeat.get("status")!="previewed","Repeat created a draft")
                    absent,_=previous.edit(rpc,leaf,"REJECTED_OPERATION_LOOKUP","verify_delivery",
                                           operation_id="blocked-040")
                    need(absent.get("saved") is False and not list((leaf/"delivery").glob("*.blend")),
                         "Denied occlusion unexpectedly wrote a file")
                    state=BASE.probe(info["owner"],leaf,"AFTER_REFUSED_PATH",reg["object_name"])
                    need(state==info["before"],"Failed new trial did not leave unchanged original")
                else:
                    need(draft.get("status")=="previewed" and not wire["isError"] and change["moved_vertices"]>0
                         and not change["protection_broken"],"Expected accepted and safe ordinary trial")
                    images,review,readings,saved,envelope=read_and_save(rpc,leaf,info,draft,strength)
                    result.update(photos=images,review=review,measurements=readings,save=saved)
                    if mode=="front" and arm=="A" and family=="wind":
                        need(readings["horizontal_radius_div_2"]["status"]=="unknown","Archival line unknown not reproduced")
                    if saved.get("status")!="saved" or envelope["isError"]:
                        result["ordinary_commit_status"]=saved.get("status")
                        saved=None
                    else:
                        result["ordinary_commit_status"]="saved"
            result["source_unchanged"]=pin(Path(info["row"]["asset"]["path"]))==info["row"]["asset"]
        if saved is not None:
            result["cold"]=inspect_saved(leaf,info,saved,draft)
        result["status"]="pass"
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        result["wall_ns"]=now()-began
        leaf.mkdir(parents=True,exist_ok=True)
        put(leaf/"CASE.json",result)
        print(arm,key,result["status"],result.get("ordinary_commit_status"),flush=True)
    return result


def drive(generation,arm,requested):
    parent=ROOT/"engineering"/generation
    parent.mkdir(parents=True,exist_ok=False)
    outcomes={}
    for key in requested:
        result=ordinary_case(key,parent,arm)
        outcomes[key]=pin(parent/key/"CASE.json")
        if result.get("motion",{}).get("protection_broken"):
            break
    result={"status":"pass" if len(outcomes)==len(requested) and
            all(read(checked(path))["status"]=="pass" for path in outcomes.values()) else "fail",
            "arm":arm,"results":outcomes,"requested":requested}
    put(parent/"RESULT.json",result)
    if result["status"]!="pass":
        raise SystemExit(1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    sub.add_parser("freeze")
    stage=sub.add_parser("export")
    stage.add_argument("arm",choices=("A","B")); stage.add_argument("commit")
    trial=sub.add_parser("run")
    trial.add_argument("arm",choices=("A","B"));trial.add_argument("generation")
    trial.add_argument("cases",nargs="+",choices=tuple(CASE_NAMES))
    args=parser.parse_args()
    bind_support()
    if args.mode=="freeze":
        freeze()
    elif args.mode=="export":
        previous.export(args.arm,args.commit)
    else:
        drive(args.generation,args.arm,args.cases)


if __name__=="__main__":
    main()
