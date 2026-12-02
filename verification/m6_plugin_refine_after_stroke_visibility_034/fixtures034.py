"""Freeze stationary 034 panels and inspect the actual registered rays independently."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_point_visibility_033"))
from fixtures033 import checked, pin, read, require, write

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034")
PREVIOUS = ROOT.with_name("M6-PLUGIN-REFINE-POINT-VISIBILITY-033")
OUT = ROOT/"fixtures_001"
FROZEN = OUT/"FROZEN.json"
CONTRACT = "426e9705a:docs/M6_PLUGIN_REFINE_AFTER_STROKE_VISIBILITY_034_TASK.md"
GIT = "426e9705a"
CASES = ("face","richie")
TARGET = {"face":7310,"richie":19021}
FOREGROUND = "QA · 034 stationary foreground"
VARIANTS = ("open","fixed_on_trial_ray","fixed_beyond_both_rays")
ALIASES = {"fixed": "fixed_on_trial_ray","offset": "fixed_beyond_both_rays"}


def read_git(name):
    blob = f"{GIT}:verification/m6_point_visibility_033_review/{name}"
    raw = subprocess.run(["git","show",blob],cwd=HERE.parents[1],check=True,stdout=subprocess.PIPE).stdout
    return json.loads(raw), {"git_object":blob,"sha256":sha256(raw).hexdigest(),"bytes":len(raw)}


def kit(case):
    frozen, archive = read_git(case+"_endpoint.json")
    leaf = PREVIOUS/"engineering/candidate_verified"/(case+"_open")
    proof = leaf/"LIVE_CENTER_TRANSITION_032.json"
    registered = read(proof)["local_refine"]
    reg = registered["registration"]
    path = PREVIOUS/"scoring/cold_final_001"/case/"REQUEST.json"
    endpoint = read(path)
    checked(endpoint["delivery"])
    require(endpoint["delivery"]["sha256"]==frozen["actual_file_sha256"] and frozen["vertex"]==TARGET[case]
         and frozen["source_checked_states"]==3 and endpoint["source_object"]==reg["object_name"],
         "The historical ray diagnostics must be bound to the actual verified 033 native endpoint")
    material = {label:np.load(checked(stamp),allow_pickle=False)
                for label,stamp in endpoint["whole_native_arrays_from_032"].items()}
    try:
        world = {label:value["world"] for label,value in material.items()}
        geometry = {field:material["1/0"][field] for field in ("triangles","loops","polygons","matrix")}
        require(all(np.array_equal(archive[field],value) for archive in material.values()
                    for field,value in geometry.items()), "Frozen three-state native topology or transforms changed")
    finally:
        for item in material.values():
            item.close()
    vertices = reg["source_vertices"]
    triangle = reg["source_triangle"]
    require(vertices==geometry["triangles"][triangle].tolist()
        and reg["source_polygon"]==int(geometry["polygons"][triangle])
        and reg["source_corner_loops"]==geometry["loops"][triangle].tolist(), "Frozen center native face differs")
    bary = np.asarray(reg["barycentric"])
    reach = frozen["ray"]["max_distance_world"]
    ray = np.asarray(frozen["ray"]["direction_world"],dtype=float)
    outward = np.asarray(frozen["outward"],dtype=float)
    registered_outward = np.asarray(reg["view_direction_outward"],dtype=float)
    unit = lambda x:x/np.linalg.norm(x)
    require(np.array_equal(outward,unit(registered_outward))
         and np.allclose(ray,unit(-outward+np.array([.5,0.,0.])),atol=1e-14,rtol=0)
         and reach==reg["visibility_ray"]["max_distance_world"]
         and np.allclose(np.asarray(reg["point_world"])-.8*reach*ray,frozen["ray"]["origin_world"],
                         atol=1e-14,rtol=0), "The sanctioned oblique ray must be registered at the old native anchor")
    units=reg["units_m"]
    before=world["1/0"][TARGET[case]]
    after=world["1/1"][TARGET[case]]
    displacement=after-before
    orthogonal=displacement-(displacement@ray)*ray
    gap=float(np.linalg.norm(orthogonal))
    u=np.asarray(frozen["panel_u"],dtype=float)
    v=np.asarray(frozen["panel_v"],dtype=float)
    radius=frozen["panel_half_width_mm"]/(1000*units)
    mid=np.asarray(frozen["panel_center"],dtype=float)
    require(abs(frozen["trial_to_medium_transverse_mm"]-gap*1000*units)<1e-12
         and np.allclose(u,unit(orthogonal),atol=1e-14,rtol=0)
         and np.allclose(v,unit(np.cross(ray,u)),atol=1e-14,rtol=0)
         and abs(radius-gap/4)<1e-15
         and np.allclose(mid,after-.004/units*ray,atol=1e-14,rtol=0),
         "The stationary four-millimetre foreground is not the frozen reviewed geometry")
    archive_rows={row["case"]:row for row in frozen["cases"]}
    rows={}
    for variant, offset in zip(VARIANTS,(None,0,2),strict=True):
        panel=None
        if offset is not None:
            center=mid+offset*gap*u
            panel={"name":FOREGROUND,"center_world":center.tolist(),"half_width_world":radius,
                   "u_world":u.tolist(),"v_world":v.tolist(),"shift_in_projected_endpoint_separations":offset,
                   "corners_world":[(center+radius*(a*u+b*v)).tolist()
                                        for a,b in ((-1,-1),(-1,1),(1,1),(1,-1))]}
        expected={}
        for label,coords in world.items():
            target=coords[TARGET[case]]
            center=bary@coords[vertices]
            exact={"target_world":target.tolist(),"center_world":center.tolist()}
            for point_type, xyz in (("target",target),("center",center)):
                edge_clearance=None
                if panel:
                    q=xyz-np.asarray(panel["center_world"])
                    edge_clearance=float((max(abs(q@u),abs(q@v))-radius)*1000*units)
                exact[point_type+"_signed_clearance_mm"]=edge_clearance
                exact[point_type+"_projection_covered"]=bool(edge_clearance is not None and edge_clearance<=0)
            expected[label]=exact
        require(all(not x["center_projection_covered"] for x in expected.values())
              and not expected["0/0"]["target_projection_covered"] and not expected["1/0"]["target_projection_covered"]
              and expected["1/1"]["target_projection_covered"]==(variant=="fixed_on_trial_ray"),
              "The frozen stationary panel does not isolate only the trial target")
        rows[variant]={"family":case,"variant":variant,"object":reg["object_name"],"target_vertex":TARGET[case],
            "foreground_name":FOREGROUND if panel else None,"panel":panel,"ray":frozen["ray"],"units_m":units,
            "registered_center":{"native_vertices":vertices,"triangle":triangle,"polygon":reg["source_polygon"],
                                 "corner_loops":reg["source_corner_loops"],"barycentric":reg["barycentric"]},
            "approved_original_ray":reg["visibility_ray"],"registered_outward":frozen["outward"],
            "accepted_to_trial_projected_separation_mm":frozen["trial_to_medium_transverse_mm"],
            "frozen_endpoint_projection":expected,"earlier_actual_native_reads":archive_rows[variant]}
    return {"cases":rows,"source":{"review_pin":archive,"current_open_033_verification_request":pin(path),
        "actual_previously_saved_file":endpoint["delivery"],"ordinary_033_config":pin(proof),
        "three_native_states":endpoint["whole_native_arrays_from_032"],
        "approved_reference":registered["measurement"]["reference"]}}


def freeze(output=OUT):
    families={case:kit(case) for case in CASES}
    output=output.resolve()
    output.mkdir(parents=True,exist_ok=False)
    write(output/"FROZEN.json",{"contract":CONTRACT,"families":families,"variant_order":list(VARIANTS),
        "rule":"Use identical stationary panel bytes and one sanctioned tilted registration throughout an ordinary lane.",
        "panel_projection_is_not_a_visible_surface_proof":True,"writes":0,"models":0})


def plan(path=FROZEN):
    blocks=read(path)["families"]
    return {name:{**item["cases"],**{short:item["cases"][key] for short,key in ALIASES.items()}}
            for name,item in blocks.items()}


def registration_for(row, approved):
    result=deepcopy(approved)
    center=row["registered_center"]
    require(approved["visibility_ray"] in (row["approved_original_ray"],row["ray"])
         and approved["source_triangle"]==center["triangle"] and approved["source_polygon"]==center["polygon"]
         and approved["source_vertices"]==center["native_vertices"]
         and approved["source_corner_loops"]==center["corner_loops"]
         and approved["barycentric"]==center["barycentric"] and approved["units_m"]==row["units_m"]
         and approved["object_name"]==row["object"],"Actual ordinary registration changed a frozen native identity")
    result["visibility_ray"]=deepcopy(row["ray"])
    return result


def decode(output, prefix="RAYS_034="):
    if isinstance(output,dict):
        output=output["response"]["result"]["result"]
    rows=[line[len(prefix):] for line in output.splitlines() if line.startswith(prefix)]
    require(len(rows)==1,"The independent 034 native receipt is missing or duplicated")
    return json.loads(rows[0])


def setup_code(row):
    return "import bpy,json\nfixture="+repr(row)+"\n" + """
name = "QA · 034 stationary foreground"
assert bpy.context.scene.objects.get(name) is None
box=fixture["panel"]
if box is not None:
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(box["corners_world"],[],[(0,1,2,3)])
    mesh.update()
    foreground=bpy.data.objects.new(name,mesh)
    bpy.context.scene.collection.objects.link(foreground)
    bpy.context.view_layer.update()
print("FIXTURE_034="+json.dumps({"variant":fixture["variant"],"foreground":name if box else None,
       "corner_positions_world":box["corners_world"] if box else [],"created_before_binding":True},
       ensure_ascii=False,allow_nan=False))
"""


def witness_code(row, proposed_world=None):
    """Read actual evaluated coordinates; optional proposals are strictly separate read-only ray queries."""
    if proposed_world is not None:
        require(type(proposed_world) is dict and set(proposed_world)<= {"target","center"}
                and all(np.asarray(a).shape==(3,) and np.isfinite(a).all() for a in proposed_world.values()),
                "Proposed rays require finite 3D world coordinates and explicit roles")
        proposed_world={k:list(map(float,a)) for k,a in proposed_world.items()}
    return ("import bpy,json,numpy as np\nfrom hashlib import sha256\nfrom mathutils import Vector\nfixture="+repr(row)
            +"\nproposal="+repr(proposed_world)+"\n") + """
view=bpy.context.scene
owner=view.objects[fixture["object"]]
graph=bpy.context.evaluated_depsgraph_get()
subject=owner.evaluated_get(graph)
mesh=subject.data
mesh.calc_loop_triangles()
dtype=np.float32
local=np.empty((len(mesh.vertices),3),dtype=dtype)
mesh.vertices.foreach_get("co", local.ravel())
matrix=np.asarray(subject.matrix_world,dtype=float)
world=local@matrix[:3,:3].T+matrix[:3,3]
tris=np.empty((len(mesh.loop_triangles),3),dtype=np.int32)
mesh.loop_triangles.foreach_get("vertices",tris.ravel())
polys=np.empty(len(tris),dtype=np.int32)
mesh.loop_triangles.foreach_get("polygon_index",polys)
loops=np.empty_like(tris)
mesh.loop_triangles.foreach_get("loops",loops.ravel())
rc=fixture["registered_center"]
assert tris[rc["triangle"]].tolist()==rc["native_vertices"]
assert loops[rc["triangle"]].tolist()==rc["corner_loops"] and int(polys[rc["triangle"]])==rc["polygon"]
point=fixture["target_vertex"]
scale=fixture["units_m"]*1000
ray=np.asarray(fixture["ray"]["direction_world"],dtype=float)
reach=fixture["ray"]["max_distance_world"]
actual_foreground=view.objects.get("QA · 034 stationary foreground")
box=fixture["panel"]
panel_actual=None
if box is None:
    assert actual_foreground is None
else:
    assert actual_foreground is not None and actual_foreground.name==fixture["foreground_name"]
    panel_vertices=np.asarray([tuple(actual_foreground.matrix_world@v.co) for v in actual_foreground.data.vertices])
    panel_polys=[list(v.vertices) for v in actual_foreground.data.polygons]
    assert panel_vertices.shape==(4,3) and panel_polys==[[0,1,2,3]]
    assert np.linalg.norm(panel_vertices-np.asarray(box["corners_world"]),axis=1).max()*scale<=.001
    panel_actual={"name":actual_foreground.name,"matrix_world":np.asarray(actual_foreground.matrix_world).tolist(),
                 "vertices_world":panel_vertices.tolist(),"polygons":panel_polys}
def first(query,wanted):
    hit,loc,normal,face,obj,_=view.ray_cast(graph,Vector(query-ray*reach),Vector(ray),distance=reach+.00001/fixture["units_m"])
    delta=(query-np.asarray(loc,dtype=float))*scale if hit else None
    row={"point_world":query.tolist(),"owner":obj.original.name if hit else None,
        "polygon":int(face) if hit else None,"expected_native_polygons":wanted,
        "front_gap_mm":float(delta@ray) if hit else None,
        "position_mismatch_mm":float(np.linalg.norm(delta)) if hit else None,
        "normal_toward_viewer":float(np.asarray(normal,dtype=float)@-ray) if hit else None,
        "location_world":list(loc) if hit else None}
    if not hit: status="unknown_no_first_hit"
    elif row["front_gap_mm"]>.002: status="foreground_native_surface"
    elif (row["owner"]==owner.name and row["polygon"] in wanted and row["position_mismatch_mm"]<=.002
          and row["normal_toward_viewer"]>.25): status="visible_exact_native_position"
    else: status="unknown_owner_face_or_depth"
    return {**row,"independent_classification":status}
incident=sorted(set(int(x) for x in polys[np.any(tris==point,axis=1)]))
centerside=[rc["polygon"]]
centroid=np.asarray(rc["barycentric"])@world[rc["native_vertices"]]
main={"target":first(world[point],incident),"center":first(centroid,centerside)}
probes={}
if proposal:
    probes={key:first(np.asarray(value),incident if key=="target" else centerside) for key,value in proposal.items()}
print("RAYS_034="+json.dumps({**main,"family":fixture["family"],"variant":fixture["variant"],"target_vertex":point,
      "ray":fixture["ray"],"units_m":fixture["units_m"],"native_vertices":len(world),
      "actual_frame":[view.frame_current,view.frame_subframe],"actual_local_f32_sha256":sha256(local.tobytes()).hexdigest(),
      "actual_world_f64_sha256":sha256(world.tobytes()).hexdigest(),"actual_foreground":panel_actual,
      "proposed_ray_queries":probes,"proposal_is_not_an_observed_edit":bool(proposal)},
      ensure_ascii=False,allow_nan=False))
"""


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=OUT)
    args=parser.parse_args()
    freeze(args.output)
