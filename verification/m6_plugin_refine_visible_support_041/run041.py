"""Drive one fixed 041 candidate through real Blender and ordinary production stdio."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from pathlib import Path
import traceback

import numpy as np

import freeze041 as setup
import lifecycle040 as cost

P=setup.prior
PREV=P.previous
ROOT,FROZEN=setup.ROOT,setup.FROZEN
BASE,REPAIR,TOOL=P.BASE,P.REPAIR,P.TOOL
read,put,pin,checked,need,now=P.read,P.put,P.pin,P.checked,P.need,P.now
PLAN="plan_visible_lift"
PLAN_FIELD="visible_lift_plan_ref"
POSITIVE=("wind_open_subtle","wind_open_light")
CLEAR=("face_open_subtle","face_behind_subtle")
FOREIGN=("wind_front_subtle","face_front_subtle")
INCIDENTAL=("wind_behind_subtle","wind_still_subtle")
NEGATIVE=("wind_local_same_object","wind_local_center")


def init():
    P.ROOT,P.INTAKE,P.CONTRACT,P.A,P.SESSION=ROOT,FROZEN,setup.CONTRACT,setup.A,setup.SESSION
    P.CASE_NAMES=setup.SAMPLES.copy()
    for key in NEGATIVE:
        P.CASE_NAMES[key]=("wind","open","subtle")
    P.bind_support()


@contextmanager
def owned(case, leaf):
    with PREV.slot(case,leaf,arm="B") as info:
        family,mode,strength=P.CASE_NAMES[case]
        fixture=P.plate(family,mode)
        if case in NEGATIVE:
            special_fixture(info,leaf,case)
        else:
            w=P.qa_layer(info,leaf,"REGISTERED_FIRST_LAYER",fixture,install=True)
            P.check_setup(w,info["registration"],mode)
        yield info


def edit(rpc, leaf, mark, op, *, status=None, **args):
    return PREV.edit(rpc,leaf,mark,op,status=status,**args)


def refusal(result):
    body, wire=result
    need(wire["isError"] or body.get("status") in ("no_repair","unknown"),
         f"Request escaped native refusal: {body.get('status')}")
    return body


def observed(rpc, leaf, reg):
    return PREV.observed(rpc,leaf,reg,tag="CURRENT_SOURCE")[0]


def bind(rpc, leaf, reg, source, *, status="bound"):
    return edit(rpc,leaf,"NATIVE_BIND","bind",status=status,**BASE.scope_request(source["region_ref"],reg))


def draft_args(scope, strength):
    return {"scope_ref":scope["scope_ref"],"edit":"lift_dent","direction":"surface_outward","strength":strength}


def current(info,leaf,tag):
    return BASE.probe(info["owner"],leaf,tag,info["registration"]["object_name"])


def offer_plan(rpc,leaf,scope,strength,*,status=None,tag="READONLY_PLAN"):
    return edit(rpc,leaf,tag,PLAN,status=status,scope_ref=scope["scope_ref"],strength=strength)


def exact_written(leaf, case, actual):
    old=setup.archived_case(case,"original")/"NATIVE_TRIAL.npz"
    before=leaf/"NATIVE_BEFORE.npz"
    family,_,strength=P.CASE_NAMES[case]
    with np.load(before,allow_pickle=False) as base, np.load(old,allow_pickle=False) as a, np.load(actual,allow_pickle=False) as b:
        need(np.array_equal(base["triangles"],a["triangles"]) and np.array_equal(a["triangles"],b["triangles"])
             and np.array_equal(base["matrix"],b["matrix"]),"Native connectivity or affine frame drifted")
        old_points,new_points,source=(x["local"] for x in (a,b,base))
        changed_a=np.any(old_points!=source,axis=1)
        changed_b=np.any(new_points!=source,axis=1)
        need(np.array_equal(new_points[changed_b],old_points[changed_b]),"A retained point altered authorized dose or direction")
        need(not np.any(changed_b & ~changed_a),"Local action added a moved point")
        suppressed=np.flatnonzero(changed_a & ~changed_b).tolist()
        fixed=np.flatnonzero(~changed_b).tolist()
        changed_faces=int(np.any(changed_b[base["triangles"]],axis=1).sum())
        data={"suppressed":suppressed,"changed_prior":int(changed_a.sum()),"changed_actual":int(changed_b.sum()),
              "changed_face_count":changed_faces,"all_retained_native_equal_prior":True}
        if family=="wind":
            need(suppressed==[27779,27796] and data["changed_actual"]==57 and changed_faces==132,
                 "Actual corrected support differs from independent frozen same-dose array proof")
            oracle=read(ROOT/"intake/ARCHIVE_ORACLE.json")["comparison_oracles_not_product_inputs"][strength]
            locked=oracle["fixed_native_vertices"]
            need(np.array_equal(new_points[locked],source[locked])
                 and np.flatnonzero(changed_b).tolist()==oracle["preserved_original_displacements"],
                 "Fixed faces or exact residual support disagree with independent pre-B archive")
            data["fixed_native_vertices"]=locked
            reg=read(checked(read(FROZEN)["assets"]["wind"]["registration"]))
            need(np.array_equal(new_points[reg["source_vertices"]],old_points[reg["source_vertices"]]),
                 "Native registration center face changed relative to original stroke")
        return data


def negative_code(reg, fixture, case, path):
    return ("reg="+repr(reg)+"\nfixture="+repr(fixture)+"\ncase="+repr(case)+"\npath="+repr(str(path))+"\n")+"""
import bpy,json
from fractions import Fraction
from mathutils import Vector
from pathlib import Path
s=bpy.context.scene
obj=s.objects[reg["object_name"]]; mesh=obj.data
def topology(m):
    m.calc_loop_triangles()
    return [tuple(t.vertices) for t in m.loop_triangles]
old=topology(mesh)
vold=len(mesh.vertices)
coords=[tuple(v.co) for v in mesh.vertices]
inv=obj.matrix_world.inverted()
if case=="wind_local_same_object":
    import bmesh
    pack=bmesh.new()
    pack.from_mesh(mesh)
    plate=pack.faces.new([pack.verts.new(inv@Vector(v)) for v in fixture["front"]])
    plate.material_index=4
    pack.to_mesh(mesh); pack.free(); mesh.update()
    native=topology(mesh)
    assert native[:len(old)]==old and [tuple(v.co) for v in mesh.vertices[:vold]]==coords
    assert len(native)==len(old)+2 and len(mesh.vertices)==vold+4
    assert all(v>=vold for t in native[-2:] for v in t)
    expected_owner=obj.name
    appended={"actual_vertices":list(range(vold,vold+4)),"actual_triangle_rows":list(range(len(old),len(old)+2)),
              "actual_polygon":len(mesh.polygons)-1,"material_slot":mesh.polygons[-1].material_index,
              "unchanged_original_points_and_rows":True}
else:
    plate_mesh=bpy.data.meshes.new("QA · 041 center first hit")
    plate_mesh.from_pydata(fixture["front"],[],[(0,1,2,3)])
    plate_mesh.update()
    plate=bpy.data.objects.new("QA · 041 center first hit",plate_mesh)
    s.collection.objects.link(plate)
    expected_owner=plate.name
    appended=None
bpy.context.view_layer.update()
eye=Vector(reg["visibility_ray"]["origin_world"])
d=Vector(reg["visibility_ray"]["direction_world"]).normalized()
axis=max(range(3), key=lambda i:abs(d[i]))
p=sum((Vector(v) for v in fixture["front"]),Vector())/4
start=p+(eye[axis]-p[axis])/d[axis]*d
hit,xyz,n,poly,ob,tr=s.ray_cast(bpy.context.evaluated_depsgraph_get(),start,d,
                distance=reg["visibility_ray"]["max_distance_world"])
assert hit and ob.original.name==expected_owner
if appended: assert poly==appended["actual_polygon"]
with Path(path).open("x",encoding="utf-8") as o:
    json.dump({"plate_world":fixture["front"],"actual_top_owner":ob.original.name,"actual_top_polyg":int(poly),
               "actual_top_world":list(xyz),"synthetic_source":appended},o,ensure_ascii=False,indent=2)
print("041_NEGATIVE_DERIVED")
"""


def special_fixture(info,leaf,case):
    raw=read(ROOT/"intake/NEGATIVES.json")
    item=raw["same_object_same_material"] if case=="wind_local_same_object" else raw["physical_center"]
    path=leaf/"INDEPENDENT_SPECIAL_FIRST_HIT.json"
    BASE.gui_qa(info["owner"],"INSTALL_NEGATIVE",
                negative_code(info["registration"],item,path=path,case=case),leaf)


def no_publish(rpc,leaf,tag,preview_ref,operation_id):
    rejected=refusal(edit(rpc,leaf,tag,"commit",preview_ref=preview_ref,review_ref="no-reviewed-draft",
                               operation_id=operation_id,delivery="save_copy_and_reopen"))
    proof,_=edit(rpc,leaf,tag+"_LOOKUP","verify_delivery",operation_id=operation_id)
    need(proof.get("saved") is False and not list((leaf/"delivery").glob("*.blend")),
         "A refused plan or preview published a file")
    return rejected


def accepted(rpc,leaf,info,case,trial,actual):
    strict=case in CLEAR
    photos,review,measure,saved,wire=P.read_and_save(rpc,leaf,info,trial,P.CASE_NAMES[case][2])
    need(saved.get("status")=="saved" and not wire["isError"],"Ordinary review did not lead to actual save")
    if strict:
        baseline=read(setup.archived_case(case,"A")/"CASE.json")
        need(measure==baseline["measurements"] and all(photos[k]["sha256"]==v["sha256"]
              for k,v in baseline["photos"].items()),"Clear Face input changed existing PNG or profile semantics")
     # Independent archived dose comparison is only a scorer for ordinary local candidates.
    if not strict:
        old=read(setup.archived_case(case,"original")/"CASE.json")["measurements"]
        for name,entry in measure.items():
            need(entry["status"]==old[name]["status"],"Same-draft profile lost coverage or invented unknown measurement")
            if name.startswith("horizontal"):
                need(abs(entry["sag_mm"]-old[name]["sag_mm"])<=.008,"Local trial exceeded original measurement tolerance")
    data={"photos":photos,"review":review,"measurements":measure,"save":saved,
          "actual_shape":exact_written(leaf,case,actual),"native":pin(actual)}
    return data


def one(case, root):
    leaf=root/case
    family,mode,strength=P.CASE_NAMES[case]
    result={"status":"fail","case":case,"family":family,"mode":mode,"strength":strength}
    started=now()
    info,saved,trial=None,None,None
    try:
        with owned(case,leaf) as info:
            reg=info["registration"]
            with REPAIR.r1.client(leaf/"production",info["cfg"],info["source"]["identity"]) as rpc:
                source=observed(rpc,leaf,reg)
                scope,bind_wire=bind(rpc,leaf,reg,source,status=None if case=="wind_local_center" else "bound")
                if case=="wind_local_center":
                    need(bind_wire["isError"],"Actual center behind a plate granted binding")
                    no_publish(rpc,leaf,"CENTER_NO_WRITE","local-refine-preview:never-041","041-center-refusal")
                    need(current(info,leaf,"STATE_CENTER_REFUSED")==info["before"],"Center refusal moved asset")
                    result["refusal_stage"]="source_bind"
                elif case in CLEAR:
                    trial,_=edit(rpc,leaf,"STRICT_CLEAR_PREVIEW","preview",status="previewed",**draft_args(scope,strength))
                    actual=PREV.capture_native(info["owner"],leaf,"trial",reg)
                    result.update(accepted(rpc,leaf,info,case,trial,actual))
                    saved=result["save"]
                else:
                    reference=current(info,leaf,"ACTUAL_BEFORE_PLAN")
                    refused=refusal(edit(rpc,leaf,"STRICT_FULL_PREVIEW","preview",**draft_args(scope,strength)))
                    need(refused.get("status")=="no_repair","The full ordinary stroke did not retain strict refusal")
                    passport=offer_plan(rpc,leaf,scope,strength,status="visible_lift_plan" if case in POSITIVE+INCIDENTAL else None)
                    need(current(info,leaf,"STATE_AFTER_READONLY_PLAN")==reference,"Read-only plan changed native state")
                    packet=passport[0]
                    result["plan"]=packet
                    if case in FOREIGN+NEGATIVE:
                        refusal(passport)
                        need(not packet.get("plan_ref"),"A nonprotected foreground received a scoped plan")
                        forged=refusal(edit(rpc,leaf,"IGNORE_REFUSAL_HINT","preview",
                                    **{**draft_args(scope,strength),PLAN_FIELD:"visible-lift-plan:forged"}))
                        no_publish(rpc,leaf,"DIRECT_SAVE_WITHOUT_DRAFT","local-refine-preview:never-041","041-refused")
                        need(current(info,leaf,"STATE_STRICT_REFUSALS")==reference,"Refused opt-in path altered the actual source")
                        result["refusal_stage"]="read_only_plan"
                    else:
                        token=packet["plan_ref"]
                        need("next_actions" in packet,"Read-only plan omitted its explicit permissible next request")
                        no_publish(rpc,leaf,"PROPOSAL_CANNOT_SAVE",token,"041-plan-is-not-a-draft")
                        chosen={**draft_args(scope,strength),PLAN_FIELD:token}
                        approved=[v for v in packet["next_actions"].values()
                                  if v.get("arguments",{}).get(PLAN_FIELD)==token]
                        need(len(approved)==1 and approved[0]["tool"]==TOOL and
                             approved[0]["arguments"]=={"op":"preview","session_id":setup.SESSION,**chosen},
                             "Product offered a confirmation for a different scope, token or strength")
                        trial,_=PREV.tool(rpc,leaf,"EXPLICIT_PARTIAL_PREVIEW",TOOL,
                                              approved[0]["arguments"],status="previewed")
                        actual=PREV.capture_native(info["owner"],leaf,"trial",reg)
                        motion=PREV.geometry(leaf,reg,actual)
                        need(not motion["protection_broken"] and not motion["nonpositive_orientation_triangles"] and
                             not motion["degenerate_orientation_triangles"],"Selected trial changed protected geometry or flipped")
                        result["motion"]=motion
                        result["trial"]=trial
                        result["actual_shape"]=exact_written(leaf,case,actual)
                        if case in POSITIVE:
                            detail,_=edit(rpc,leaf,"SAME_DRAFT_FACE_EVIDENCE","review",
                                           preview_ref=trial["preview_ref"],support_detail="faces",status="reviewed")
                            result["face_evidence"]=detail.get("visible_support")
                            replay=refusal(edit(rpc,leaf,"PLAN_CANNOT_REPLAY","preview",**chosen))
                            need(replay.get("status")!="previewed","One plan authorized two previews")
                            result.update(accepted(rpc,leaf,info,case,trial,actual))
                            saved=result["save"]
                        else:
                            undone,_=edit(rpc,leaf,"AUTHORIZED_TRIAL_REVERT","revert",preview_ref=trial["preview_ref"],status="reverted")
                            need(undone["base_evaluated_geometry_exact"] and current(info,leaf,"REVERTED_ACTUAL")==reference,
                                 "Incidental fixture local trial did not revert exactly")
                            no_publish(rpc,leaf,"REVERTED_DRAFT_CANNOT_SAVE",trial["preview_ref"],"041-stale-draft")
        if saved:
            result["cold"]=P.inspect_saved(leaf,info,saved,trial)
        result["status"]="pass"
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        result["wall_ns"]=now()-started
        leaf.mkdir(parents=True,exist_ok=True)
        put(leaf/"CASE.json",result)
        print(case,result["status"],flush=True)
    return result


def run(generation,cases):
    root=ROOT/"engineering"/generation
    root.mkdir(parents=True,exist_ok=False)
    results={}
    for case in cases:
        observed=one(case,root)
        results[case]={"status":observed["status"],"raw":pin(root/case/"CASE.json")}
        if observed.get("motion",{}).get("protection_broken"):
            break
    put(root/"RESULT.json",{"status":"pass" if len(results)==len(cases) and
        all(v["status"]=="pass" for v in results.values()) else "fail","model_sessions":0,"cases":results})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    export=sub.add_parser("export");export.add_argument("arm",choices=("A","B"));export.add_argument("commit")
    actual=sub.add_parser("run");actual.add_argument("generation");actual.add_argument("cases",nargs="+",choices=tuple(setup.SAMPLES)+NEGATIVE)
    opt=parser.parse_args()
    init()
    if opt.mode=="export":
        PREV.export(opt.arm,opt.commit)
    else:
        run(opt.generation,opt.cases)
