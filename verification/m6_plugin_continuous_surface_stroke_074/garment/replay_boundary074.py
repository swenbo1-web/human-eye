"""Reproduce the garment capacity limit before independently scoring the fixed source."""
from collections import defaultdict, deque
from importlib import import_module
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

from run_readonly074 import BODY, HERE, PRODUCT, ROOT, SCENES, checked, need, pin, put, read

sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_expression_guided_skin_repair_073"/"fixture"))
from fixture073 import owned


def boolean_mask(values,size):
    result=np.zeros(size,dtype=bool)
    result[values]=True
    return result


def exact_ring(frozen,current,product):
    parent=Path(read(product)["path"])
    sys.path.insert(0,str(parent))
    solver=import_module("human_eye_plugin.local_refine_expression_fit")
    mask=read(checked(frozen["read_only_domain"]))
    need(mask["permission"]=="inspect_only","This fixture only allows observation.")
    with np.load(checked(current["real_meshes"][BODY]["reading"]),allow_pickle=False) as native:
        points=native["world_mm"]
        fit=solver.expression_repair(
            points,native["faces"],mask["center_world_mm"],[[0,0,1],[1,0,0],[0,1,0]],
            boolean_mask(mask["provisional_points"],len(points)),
            boolean_mask(mask["readonly_ring_points"],len(points)),[],
            aperture_mm=frozen["design"]["aperture_mm"],ring_mm=frozen["design"]["ring_mm"],
            amount_mm=frozen["design"]["total_mm"],peak_mm=frozen["design"]["peak_mm"])
    need(fit["status"]=="insufficient_evidence" and not np.any(fit["A_mm"]) and fit["B_mm"] is None,
         "The isolated numerical replay did not preserve the no-write condition.")
    return {"solver":pin(Path(solver.__file__)),"candidate_values":"zero_A_no_B",
            **{k:fit[k] for k in ("status","reason","meta")}}


def clip(vertices,values,level):
    inside=[]
    for i, (a,da) in enumerate(zip(vertices,values)):
        b,db=vertices[i-1],values[i-1]
        if (da>level)!=(db>level):
            inside.append(a+(b-a)*(da-level)/(da-db))
        if da>level:
            inside.append(a)
    return inside


def polygon_area(points):
    if len(points)<3:
        return 0.
    a=np.asarray(points)
    return float(np.linalg.norm(np.cross(a[1:-1]-a[0],a[2:]-a[0]),axis=1).sum()/2)


def components(mask,edges):
    neighbors=defaultdict(list)
    for a,b in edges[mask[edges].all(axis=1)]:
        neighbors[int(a)].append(int(b)); neighbors[int(b)].append(int(a))
    left=set(np.flatnonzero(mask).tolist())
    groups=[]
    while left:
        queue=deque([min(left)])
        selected=[]
        while queue:
            point=queue.popleft()
            if point in left:
                left.remove(point)
                selected.append(point)
                queue.extend(neighbors[point])
        groups.append(selected)
    return groups


def unit_normals(triangles):
    vectors=np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0])
    return vectors/np.maximum(1e-30,np.linalg.norm(vectors,axis=1))[:,None]


def angle(a,b):
    return float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(a,b)),np.dot(a,b))))


def scoring(frozen,current,normal):
    """Compare material coordinates in the already fixed 135-triangle read-only patch."""
    started=perf_counter_ns()
    dent_record=current["real_meshes"][BODY]["reading"]
    truth_record=normal["real_meshes"][BODY]["reading"]
    with np.load(checked(dent_record),allow_pickle=False) as dent, np.load(checked(truth_record),allow_pickle=False) as truth:
        for key in ("faces","polygon","loops","material","edges","uv_0"):
            need(np.array_equal(dent[key],truth[key]),f"Source order mismatch: {key}")
        current_mm=dent["world_mm"]
        normal_mm=truth["world_mm"]
        faces=dent["faces"]
        edges=dent["edges"]
    displacement=normal_mm-current_mm
    size=np.linalg.norm(displacement,axis=1)
    direction=(normal_mm-current_mm)[:,0]
    tolerance=frozen["design"]["score_precision_mm"]
    repeat=frozen["design"]["motion_precision_mm"]
    rows=np.asarray(frozen["subset_face_triangles"])
    patch=faces[rows]
    expected=normal_mm[patch]
    measured=direction[patch]
    parts={name:[] for name in ("dent_above_tolerance","opposite_sign_above_tolerance","above_repeat","whole","squared")}
    samples=[]
    for source,v,d in zip(rows,expected,measured):
        area=polygon_area(v)
        high=polygon_area(clip(v,d,tolerance))
        low=polygon_area(clip(v,-d,tolerance))
        resolved=polygon_area(clip(v,d,repeat))+polygon_area(clip(v,-d,repeat))
        sq=float(area*((d@d)+d.sum()**2)/12.)
        for key,value in zip(parts,(high,low,resolved,area,sq)):
            parts[key].append(value)
        samples.append({"source_triangle":int(source),"signed_deficit_mm_at_native_corners":d.tolist(),
                        "native_scoring_area_mm2":area,"above_tolerance_area_mm2":high})
    sums={k:sum(v) for k,v in parts.items()}
    affected=size>repeat
    groups=components(affected,edges)
    domain=set(patch.ravel().tolist())
    populations=[{"changed_source_points":len(g),"in_frozen_patch":len(domain.intersection(g)),
                  "z_range_mm":[float(normal_mm[g,2].min()),float(normal_mm[g,2].max())],
                  "peak_native_change_mm":float(size[g].max())} for g in sorted(groups,key=len,reverse=True)]
    local=set(int(row) for row in rows)
    edges_in_mesh=defaultdict(list)
    for face,(a,b,c) in enumerate(faces):
        for e in ((a,b),(b,c),(c,a)):
            edges_in_mesh[tuple(sorted(int(n) for n in e))].append(face)
    before=unit_normals(current_mm[faces])
    after=unit_normals(normal_mm[faces])
    boundary=[]
    for e,pair in edges_in_mesh.items():
        if (len(pair)!=2 or len(local.intersection(pair))!=1 or not np.any(affected[faces[pair]])):
            continue
        i,j=pair
        first,second=angle(before[i],before[j]),angle(after[i],after[j])
        boundary.append({"edge":list(e),"source_triangles":pair,
                         "both_endpoints_under_repeat":not affected[list(e)].any().item(),
                         "dent_dihedral_deg":first,"original_dihedral_deg":second,
                         "difference_dent_minus_original_deg":first-second,
                         "face_turn_deg":[angle(before[k],after[k]) for k in pair]})
    return {"source_dent":dent_record,"source_independent_normal":truth_record,
            "scoring_limits":{"native_change_repeat_mm":repeat,"area_cutoff_with_sign_mm":tolerance,
                              "mask":"same public frozen 135 source triangles only; signs project on +world X"},
            "exact_topology_uv_and_material":True,"area_mm2":{k:v for k,v in sums.items() if k!="squared"},
            "rms_along_positive_x_mm":float(np.sqrt(sums["squared"]/sums["whole"])),
            "faces_total":len(rows),"piecewise_face_areas":samples,"adjacent_face_turns_deg":boundary,
            "connected_native_changes_over_repeat":populations,"wall_ns":perf_counter_ns()-started}


def conduct():
    intake=ROOT/f"intake_{SCENES['dent']}"/"RESULT.json"
    original=read(ROOT/"public_enrollment_001/RESULT.json")
    grant=ROOT/"public_enrollment_002"
    owned(grant,checked(original["source"]),HERE/"enroll_garment074.py",{"intake":pin(intake)})
    frozen=read(grant/"RESULT.json")
    need(all(original[k]==frozen[k] for k in original if k!="wall_ns"),"Read-only replay changed the original frozen scope")
    current=read(intake)
    raw=ROOT/"post_freeze_replay_001"
    raw.mkdir(exist_ok=False)
    put(raw/"INPUT.json",{"frozen_scope":pin(grant/"RESULT.json"),"original_scope":pin(ROOT/"public_enrollment_001/RESULT.json"),
                          "current":pin(intake),"product":pin(PRODUCT)})
    fit=put(raw/"RING_RESULT.json",exact_ring(frozen,current,PRODUCT))
    normal=read(ROOT/f"intake_{SCENES['normal']}"/"RESULT.json")
    score=put(raw/"INDEPENDENT_SCORE.json",scoring(frozen,current,normal))
    print(fit,score,flush=True)


if __name__=="__main__":
    conduct()
