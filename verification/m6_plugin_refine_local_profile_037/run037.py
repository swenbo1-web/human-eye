"""Freeze comparison rules and verify a narrow mid-section blocker in the ordinary GUI."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import traceback

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_remaining_reach_036"))
import run036 as prior

ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037")
SESSION="local-refine-037"
DESIGN="697dd89581ebf12ee2d54aa697ee12ad1cbfd404"
CONTRACT=DESIGN+":docs/M6_PLUGIN_REFINE_LOCAL_PROFILE_037_TASK.md"
ORIGIN="eaa71a0bd3aee380b85c873566f6d07e17ef338c"
PRODUCT="4b9beb74dbd242d13b062c4d668a4da2336df4c5"
WIND=ROOT.with_name("M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024")/"wind_assets_001/PLAN.json"
READBACK=ROOT.with_name("M6-PLUGIN-REFINE-REMAINING-REACH-036")/"secondary/ordinary_001/fengchi/LIVE_EDITABLE.json"
FREEZE=ROOT/"intake/FROZEN.json"
old,live=prior.old,prior.live
need,read,pin,put,checked=prior.need,prior.read,prior.pin,prior.put,prior.checked


def select(directory):
    old.ROOT,old.SESSION,old.CONTRACT=ROOT,SESSION,CONTRACT
    return old.select(directory)


def freeze():
    blob=subprocess.check_output(["git","rev-parse",CONTRACT],cwd=HERE.parents[1],text=True).strip()
    need(blob=="339a6a4f18dbff7a6b9146fe07f3902631070f90","Wrong frozen 037 contract")
    FREEZE.parent.mkdir(exist_ok=False,parents=True)
    reg=read(READBACK)["local_refine"]["registration"]
    need(reg["source_triangle"]==50570 and reg["view_direction_outward"]==[1,0,0],
         "Wind prepared source is not the frozen frontal frame")
    put(FREEZE,{"cycle":ROOT.name,"contract":CONTRACT,"contract_blob":blob,"implementation_start":ORIGIN,
          "baseline_product":PRODUCT,"wind_incumbent":pin(WIND),"wind_registration_verified_reference_free":pin(READBACK),
          "axes":{"wind":{"horizontal":[0,1,0],"vertical":[0,0,1],"outward":[1,0,0]},
                  "face":{"horizontal":[1,0,0],"vertical":[0,1,0],"outward":[0,0,1]}},
          "half_width_fraction_of_original_radius":[.25,.5],"signed_measurement":"Each own endpoint chord, signed sag below it",
          "native_first_surface_match_mm":.002,"minimum_unrelated_layer_separation_mm":.002,
          "maximum_material_tangent_drift_mm":.002,"maximum_independent_result_error_mm":.005,
          "native_tie_shared_only_at_proven_seams":True,
          "physical_host_control":{"family":"wind","horizontal_offset_mm":.87,"half_horizontal_mm":.020,
            "half_vertical_mm":.035,"foreground_outward_offset_mm":4.,
            "unchanged_between_ordinary_observe_bind_measure":True},
          "cost":{"max_extra_reply_bytes":5120,"max_additional_proof_ns":500000000,
                  "max_additional_first_opt_in_wall_ns":2000000000,"max_additional_repeat_wall_ns":1500000000,
                  "new_renders":0,"new_writes":0,"new_strokes_from_probe":0},
          "rule":"Both genuine families need at least one safe continuous section, with no false passes on wrong layer, scope, or blocker before optional integration."})


def fixture_code(reg, panel, path):
    return "proof="+repr(reg)+"\npanel="+repr(panel)+"\nmanifest="+repr(str(path))+"\n"+"""
import bpy,json
from pathlib import Path
from mathutils import Vector
scene=bpy.context.scene
obj=scene.objects[proof["object_name"]]
dg=bpy.context.evaluated_depsgraph_get()
evaluated=obj.evaluated_get(dg)
m=evaluated.data
m.calc_loop_triangles()
triangle=m.loop_triangles[proof["source_triangle"]]
assert list(triangle.vertices)==proof["source_vertices"] and triangle.polygon_index==proof["source_polygon"]
anchor=sum((float(w)*(evaluated.matrix_world@m.vertices[i].co) for w,i in
            zip(proof["barycentric"],proof["source_vertices"])),Vector((0,0,0)))
marker="QA · 037 narrow intervening plane"
assert scene.objects.get(marker) is None
new_mesh=None
if panel is not None:
    payload=anchor+Vector((panel["foreground_outward_offset_mm"],panel["horizontal_offset_mm"],0))*.001/proof["units_m"]
    h,v=panel["half_horizontal_mm"]*.001/proof["units_m"],panel["half_vertical_mm"]*.001/proof["units_m"]
    corners=[payload+Vector((0,x,y)) for x,y in ((-h,-v),(h,-v),(h,v),(-h,v))]
    new_mesh=bpy.data.meshes.new(marker)
    new_mesh.from_pydata(corners,[],[(0,1,2,3)])
    new_mesh.update()
    screen=bpy.data.objects.new(marker,new_mesh)
    scene.collection.objects.link(screen)
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
rays=[]
for offset_mm in (-3.5,-1.75,0.,.87,1.75,3.5):
    point=anchor+Vector((0,offset_mm*.001/proof["units_m"],0))
    start=Vector((proof["visibility_ray"]["origin_world"][0],point.y,point.z))
    hit,location,n,polygon,owner,matrix=scene.ray_cast(dg,start,Vector((-1,0,0)),
                                                    distance=proof["visibility_ray"]["max_distance_world"])
    rays.append({"offset_mm":offset_mm,"visible_top":owner.original.name if hit else None,"polygon":int(polygon) if hit else None,
                 "hit_world":list(location) if hit else None,"expected_skin":obj.name,
                 "material":int(owner.evaluated_get(dg).data.polygons[polygon].material_index)
                   if hit and 0 <= polygon < len(owner.evaluated_get(dg).data.polygons) else None})
with Path(manifest).open("x",encoding="utf-8") as file:
    json.dump({"rays":rays,"anchor_world":list(anchor),"foreground_mesh":None if new_mesh is None else {
      "name":marker,"world_vertices":[list(v.co) for v in new_mesh.vertices],"polygon":[0,1,2,3]},
      "registered_polygon":proof["source_polygon"],"registered_material":int(m.polygons[triangle.polygon_index].material_index),
      "same_topology_before_bind":True},file,ensure_ascii=False,indent=2,allow_nan=False)
print("RAY_GEOMETRY_CAPTURED")
"""


def one_control(leaf, blocked, source, gui, support):
    fixture=read(FREEZE)
    row={key:read(WIND)[key] for key in ("asset","registration","visual")}
    row.update(session=SESSION,id=leaf.name,goal="lift_dent")
    reg=read(checked(row["registration"]))
    cfgreg=read(READBACK)["local_refine"]["registration"]
    need(reg==cfgreg,"Wind caller provenance differs from the previously bound source")
    for item in ("asset","visual"):
        checked(row[item])
    owner=None
    began=old.now()
    result={"status":"failed","blocked":blocked}
    try:
        owner=old.STD.boot(leaf,row,source,support,gui)
        old.REPAIR.prepare_owner(owner,leaf,reg["object_name"])
        panel=fixture["physical_host_control"] if blocked else None
        old.BASE.gui_qa(owner,"INSTALL_AND_EXACT_RAYS",fixture_code(reg,panel,leaf/"REAL_FIRST_HITS.json"),leaf)
        proof=read(leaf/"REAL_FIRST_HITS.json")
        target=reg["object_name"]
        rays=proof["rays"]
        need(all(r["visible_top"]==target for r in rays if r["offset_mm"]!=.87),"Malformed ordinary mid-gap blocker")
        need((rays[3]["visible_top"]==proof["foreground_mesh"]["name"]) if blocked else rays[3]["visible_top"]==target,
             "No real foreground at the frozen unsampled position")
        native=old.BASE.probe(owner,leaf,"SOURCE_BEFORE",target)
        cfg=old.previous.OLD.config(leaf,owner,row,source,support)
        with old.REPAIR.r1.client(leaf/"ordinary",cfg,source["identity"]) as client:
            put(leaf/"TOOLS.json",client.rpc("tools/list",{}))
            current=old.BASE.observe(client,reg)
            bind=live.ok(old.ask(client,leaf,"BOUND","bind",**{**old.BASE.scope_request(current,reg),"goal":"lift_dent"}),"bound")
            measured=live.ok(old.ask(client,leaf,"READ_NO_REFERENCE","measure",scope_ref=bind["scope_ref"]),"target_depth_unknown")
            need(measured["target_depth_mm"] is None,"A missing ideal reference yielded absolute depth")
        need(native==old.BASE.probe(owner,leaf,"SOURCE_AFTER",target),"Ordinary read changed the actual asset")
        live.last.proof_no_write(leaf)
        result.update(status="verified",ordinary_geometry=pin(leaf/"READ_NO_REFERENCE.json"),rays=pin(leaf/"REAL_FIRST_HITS.json"))
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            result["shutdown"]=old.REPAIR.r1.closed_owner(owner)
        result["wall_ns"]=old.now()-began
        leaf.mkdir(exist_ok=True,parents=True)
        put(leaf/"RESULT.json",result)
        print(leaf.name,result["status"],flush=True)
    return result


def control(generation,directory):
    source=select(directory).product()
    out=ROOT/"ordinary_host"/generation
    out.mkdir(parents=True,exist_ok=False)
    gui=old.BASE.load_owner()
    data=read(WIND)["asset"]
    gui.ASSET_SHAS={data["sha256"]:"wind_037"}
    support=gui.prepare()
    outcomes={}
    for case in ("open","midgap"):
        outcome=one_control(out/case,case=="midgap",source,gui,support)
        outcomes[case]=pin(out/case/"RESULT.json")
        if outcome.get("shutdown",{}).get("status")!="pass":
            break
    put(out/"RESULT.json",{"family":"wind","ordinary_product":source,"cases":outcomes,"model_sessions":0})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("freeze","export","control"))
    parser.add_argument("--generation",default="stock_001")
    parser.add_argument("--directory",default="stock")
    parser.add_argument("--commit",default=PRODUCT)
    options=parser.parse_args()
    if options.action=="freeze":
        freeze()
    elif options.action=="export":
        checked(pin(FREEZE))
        select(options.directory).stage_source(options.commit)
    else:
        control(options.generation,options.directory)
