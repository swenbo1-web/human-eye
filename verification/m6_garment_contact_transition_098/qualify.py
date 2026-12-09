"""Measure the start and end of a real crossing and test the fixed clearance against native time resolution."""
from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
from zipfile import ZipFile

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent/"m6_garment_repair_fixed_cloth_097_review"))
from cold import ROOT, read, open_mesh, digest

PIN = "0b7731ed924c2bfec612c9b71688ab5b332e863a"


@contextmanager
def frozen_source():
    archive = subprocess.check_output(["git","-C",str(HERE.parent.parent),"archive","--format=zip",PIN,"human_eye_plugin"])
    with tempfile.TemporaryDirectory(prefix="m6-098-read-") as d:
        with ZipFile(BytesIO(archive)) as bundle:
            bundle.extractall(d)
        pkg = types.ModuleType("human_eye_plugin")
        pkg.__path__ = [str(Path(d)/pkg.__name__)]
        sys.modules[pkg.__name__] = pkg
        yield


def world(mesh):
    m = mesh["matrix"]
    return mesh["points"] @ m[:3,:3].T + m[:3,3]


def take_pose(context, frame):
    from human_eye_plugin import posed_garment_contact_native as native
    scene, subjects, parts, roles, units = context
    scene.frame_set(int(frame),subframe=frame-int(frame))
    bpy.context.view_layer.update()
    meshes, stamp, observed_time = native._pose(subjects,parts)
    inspection = native.inspect_pose(meshes,roles,units,lambda stage:None)
    assert not inspection["reason"] and not inspection["pair_coverage"]["unresolved_degenerate"]
    counts = {k:inspection[k] for k in ("crossing_pairs","marginal_intersection_pairs","boundary_touch_pairs","coplanar_overlap_pairs")}
    geometric = counts["crossing_pairs"] + counts["marginal_intersection_pairs"]
    assert not counts["coplanar_overlap_pairs"] and not counts["boundary_touch_pairs"]
    return dict(requested=frame, observed_time=observed_time, scene_final=scene.frame_current_final,
                pose=stamp, category=inspection["status"], clearance=inspection["clearance"], **counts,
                geometric_crossing=bool(geometric), coordinates=world(meshes["sleeve"]),tri=meshes["sleeve"]["triangles"],
                witnesses=inspection["witnesses"])


def bits(frame):
    return int(np.float32(frame).view(np.uint32))


def time_from_bits(u):
    return float(np.uint32(u).view(np.float32))


def public_row(row):
    return {k:v for k,v in row.items() if k not in ("coordinates","tri","witnesses")}


def isolate(context, left, right):
    left,right=bits(left),bits(right)
    checked={}

    def sample(tick):
        if tick not in checked:
            checked[tick] = take_pose(context,time_from_bits(tick))
        return checked[tick]

    left_crosses = sample(left)["geometric_crossing"]
    assert sample(right)["geometric_crossing"] != left_crosses
    while right-left>1:
        mid=(left+right)//2
        if sample(mid)["geometric_crossing"]==left_crosses:
            left=mid
        else:
            right=mid
    report = [public_row(checked[k]) for k in sorted(checked)]
    return sample(left), sample(right), report


def edge_distances(point, face, normal):
    return [abs(np.dot(np.cross(b-a,point-a),normal))/np.linalg.norm(b-a) for a,b in zip(face,np.roll(face,-1,axis=0))]


def lower_bound(context, crossed, separated, vertex, delta_world, fps):
    dt=abs(crossed["scene_final"]-separated["scene_final"])/fps
    new=crossed["coordinates"]
    old=separated["coordinates"]
    arm_rows={w["arm"]["triangle"] for w in crossed["witnesses"] if w["relation"] in ("transverse_crossing","numerically_marginal_intersection") and vertex in w["sleeve"]["vertices"]}
    results=[]
    for row in sorted(arm_rows):
        face=new[crossed["tri"][row]]
        n=np.cross(face[1]-face[0],face[2]-face[0])
        n/=np.linalg.norm(n)
        if n@delta_world<0:
            n=-n
        signed_mm=float((new[vertex]-face[0])@n*1000)
        fixed_at_other_time_mm=float((old[vertex]-face[0])@n*1000)
        q=new[vertex]-signed_mm*.001*n
        coef=np.linalg.lstsq(np.stack((face[1]-face[0],face[2]-face[0]),axis=1),q-face[0],rcond=None)[0]
        bary=[1-coef.sum(),*coef]
        if signed_mm>=0 or min(bary)<=0:
            continue
        edge_room=1000*min(edge_distances(q,face,n))
        results.append(dict(arm_triangle=row, projected_barycentric=list(map(float,bary)),
                            inside_edge_clearance_mm=float(edge_room), source_signed_mm=signed_mm,
                            unchanged_other_time_against_contact_plane_mm=fixed_at_other_time_mm,
                            minimum_speed_for_005mm_plane_margin_m_s=max(0.,.005-fixed_at_other_time_mm)*.001/dt,
                            minimum_speed_for_zero_plane_margin_m_s=max(0.,-fixed_at_other_time_mm)*.001/dt))
    assert results
    all_sleeve=np.unique(crossed["tri"][context[3]["sleeve"]])
    return dict(interval_s=dt, bounds=results,
                same_tick_original_vertex_speed_m_s=float(np.linalg.norm(new[vertex]-old[vertex])/dt),
                same_tick_max_original_sleeve_speed_m_s=float(np.linalg.norm(new[all_sleeve]-old[all_sleeve],axis=1).max()/dt))


def run():
    from human_eye_plugin import posed_garment_contact_native as native
    from human_eye_plugin.posed_garment_repair_skin import world_maps
    spec=read(ROOT/"fixture/release_001/PUBLIC.json")["cases"]["midpose"]
    packet=read(ROOT/"engineering/b_physical_001/midpose/PREVIEW.json")["value"]
    scene,_=open_mesh(spec["blend"],spec["object_name"])
    scene,subjects,rig=native._parts(spec)
    parts=native._registration(spec)
    roles={k:v["rows"].tolist() for k,v in parts.items()}
    ctx=(scene,subjects,parts,roles,spec["units_m"])
    vertex,=map(int,packet["proposal"]["displacements"])
    native_delta=np.array(packet["proposal"]["displacements"][str(vertex)])
    frames,=packet["temporal_support"]["windows"]
    edges={}
    for name,(start,stop) in dict(entry=(frames["start_clear"],frames["first_crossing"]),exit=(frames["last_crossing"],frames["end_clear"])).items():
        left,right,path=isolate(ctx,start,stop)
        crossed,separate=(left,right) if left["geometric_crossing"] else (right,left)
        f=crossed["requested"]
        scene.frame_set(int(f),subframe=f-int(f))
        bpy.context.view_layer.update()
        d=world_maps(subjects["sleeve"],rig,{vertex})[vertex]@native_delta
        fps=scene.render.fps/scene.render.fps_base
        bounds=lower_bound(ctx,crossed,separate,vertex,d,fps)
        first_tick,last_tick=bits(left["requested"]),bits(right["requested"])
        local=[take_pose(ctx,time_from_bits(tick)) for tick in range(first_tick-12,last_tick+13)]
        definite=[p for p in local if p["category"]=="observed" and p["crossing_pairs"]]
        nearest=min(definite,key=lambda p:abs(p["requested"]-separate["requested"]))
        certified_bound=lower_bound(ctx,nearest,separate,vertex,d,fps)
        subs=[]
        for fraction in (.25,.5,.75):
            t=left["requested"]+(right["requested"]-left["requested"])*fraction
            test=take_pose(ctx,t)
            subs.append(dict(requested=t, native_time=test["scene_final"],
                             identical_to_left=np.array_equal(test["coordinates"],left["coordinates"]),
                             identical_to_right=np.array_equal(test["coordinates"],right["coordinates"])))
        edges[name]=dict(coarse_interval=[start,stop], probes=path, crossing=public_row(crossed),clear=public_row(separate),
                         immediate_native_neighbourhood=[public_row(p) for p in local],
                         nearest_fully_certified_crossing=public_row(nearest),
                         certified_crossing_to_known_separation=certified_bound,
                         native_quarter_steps=subs, fixed_margin=bounds)
    digest(spec["blend"])
    return dict(source=spec["blend"],product=PIN,vertex=vertex,units="metres in world, scene frames with native subframes",
                edges=edges,detail="The time bisections certify local brackets on this native input. Bounds condition on the original fitted normal-side margin, fixed separated pose and its actual frame interval.")


if __name__=="__main__":
    with frozen_source():
        result=run()
    (HERE/"BOUNDARY.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
