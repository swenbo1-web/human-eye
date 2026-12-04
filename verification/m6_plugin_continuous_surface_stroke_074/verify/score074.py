"""Private Smile geometry qualification from actual Blender world coordinates."""
import argparse
import sys
from pathlib import Path
from time import perf_counter_ns

import numpy as np


HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1]/"m6_plugin_expression_guided_skin_repair_073"/"fixture"
sys.path.insert(0,str(PREVIOUS))
from fixture073 import ROOT as GEOMETRY, need, pin, put, read
from score073 import angles, normals, score


ROOT = GEOMETRY.parent.with_name("M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074")/"verify"
BASE = GEOMETRY/"current_native_001/NATIVE.npz"
TRUTH = GEOMETRY/"fixture_001/private_score/SCORE_ONLY.npz"
APPROVED = GEOMETRY/"fixture_001/public/CURRENT.json"
OLD = GEOMETRY.parent/"ordinary_geometry/live_001/smile/local_geometry"
LIMIT_DEG = 8.


def incidence(faces):
    edges = {}
    for row,face in enumerate(faces):
        for a,b in ((face[0],face[1]),(face[1],face[2]),(face[2],face[0])):
            key = tuple(sorted((int(a),int(b))))
            edges.setdefault(key,[]).append((row,1 if int(a)==key[0] else -1))
    return edges


def distribution(values):
    if not len(values):
        return {"median":None,"p90":None,"max":None}
    return {"median":float(np.quantile(values,.5)),"p90":float(np.quantile(values,.9)),"max":float(np.max(values))}


def affected_hinges(before,after,faces,reference,*,repeat):
    """Scan both faces of every shared edge incident to any changed native face."""
    movement = np.linalg.norm(after-before,axis=1)
    affected = (movement[faces] > 0).any(axis=1)
    old,new,truth = (normals(vertices,faces) for vertices in (before,after,reference))
    pairs,ids,outside,unknown = [],[],[],[]
    for key,rows in sorted(incidence(faces).items()):
        if not any(affected[row] for row,_ in rows):
            continue
        if len(rows)==2 and rows[0][1]!=rows[1][1]:
            pair = tuple(row for row,_ in rows)
            pairs.append(pair)
            ids.append(key)
            outside.append(sum(bool(affected[row]) for row in pair)==1)
        elif len(rows)==1:
            outside.append(None)
        else:
            unknown.append({"edge":list(key),"faces":[row for row,_ in rows],
                            "incident_or_winding_unqualified":True})
    possible = np.asarray(pairs,dtype=int).reshape(-1,2)
    vertices = np.asarray(ids,dtype=int).reshape(-1,2)
    fixed = (movement[vertices] == 0).all(axis=1)
    growth = np.zeros(len(pairs))
    dual = np.zeros(len(pairs),dtype=bool)
    fold_records = []
    one_fixed_face = np.asarray([v for v in outside if v is not None],dtype=bool)
    if len(pairs):
        pre = angles(old[possible[:,0]],old[possible[:,1]])
        post = angles(new[possible[:,0]],new[possible[:,1]])
        healthy = angles(truth[possible[:,0]],truth[possible[:,1]])
        growth = post-pre
        dual = (growth>LIMIT_DEG)&(post-healthy>LIMIT_DEG)
        # Preserve every measured row, including all stationary shared edges.
        for i,identity in enumerate(ids):
            fold_records.append({"edge":list(identity),"faces":possible[i].tolist(),
                "affected_faces":[bool(affected[r]) for r in possible[i]],"endpoints_move_mm":movement[vertices[i]].tolist(),
                "endpoint_fixed_exactly":bool(fixed[i]),"endpoint_fixed_to_repeat":bool((movement[vertices[i]]<=repeat).all()),
                "before_deg":float(pre[i]),"trial_deg":float(post[i]),"healthy_private_deg":float(healthy[i]),
                "increase_from_current_deg":float(growth[i]),"over_current_8":bool(growth[i]>LIMIT_DEG),
                "over_both_8":bool(dual[i])})
    return {"affected_faces_exact_deltas":int(affected.sum()),"shared_hinges":len(pairs),
            "boundary_edges_with_no_neighbor":outside.count(None),"nonmanifold_or_winding_unknown":unknown,
            "adjacent_fixed_faces_hinges":int(one_fixed_face.sum()),"fixed_endpoint_hinges":int(fixed.sum()),
            "affected_normal_rotation_deg":distribution(angles(old[affected],new[affected])),
            "adjacent_hinge_positive_growth_deg":distribution(growth),"new_over_current_8_deg":int((growth>LIMIT_DEG).sum()),
            "new_over_current_8_fixed_endpoints":int(((growth>LIMIT_DEG)&fixed).sum()),
            "new_over_current_and_healthy_8_deg":int(dual.sum()),"rows":fold_records}


def evaluate(candidate, output, *, proof=None, tolerance_pins=True):
    start=perf_counter_ns()
    target = output.parent
    target.mkdir(parents=True,exist_ok=True)
    with np.load(BASE,allow_pickle=False) as first,np.load(TRUTH,allow_pickle=False) as truth,np.load(candidate,allow_pickle=False) as result:
        prior,final = first["world_mm"],result["world_mm"]
        native,healthy = first["faces"],truth["healthy_world"]*1000
        need(np.array_equal(native,truth["faces"]) and np.array_equal(native,result["faces"]) and prior.shape==final.shape,
             "Private score requires the same native topology")
        repeat=read(GEOMETRY/"DESIGN_fixture_001.json")["frozen_acceptance"]["repeat_mm"]
        measured = affected_hinges(prior,final,native,healthy,repeat=repeat)
        movement=np.linalg.norm(final-prior,axis=1)
        bad=truth["nominal_inward_mm"]>0
        licensed=truth["permitted"]
        normal_rows=np.flatnonzero(licensed & ~bad & (movement>repeat))
        true_signed=(final-healthy)@truth["axis"][:,2]
    ordinary = score(APPROVED,TRUTH,BASE,candidate,proof=proof)
    strict = ordinary["frozen_coordinate_gates"].copy()
    strict["center_closer_than_before"] = abs(ordinary["center"]["after_mean_signed_mm"]) < abs(ordinary["center"]["prior_mean_signed_mm"])
    strict["all_current_adjacent_edges_within_8_degrees"] = not measured["new_over_current_8_deg"] and not measured["nonmanifold_or_winding_unknown"]
    # Face keys and tool transport are joined by the caller; this is deliberately a geometry gate.
    joined = {**ordinary,"all_affected_hinges":measured,"new_current_and_073_gates":strict,
             "geometry_only_gate_074":all(strict.values()),"healthy_points_shifted_over_repeat":[
                 {"vertex":int(vertex),"actual_move_mm":float(movement[vertex]),
                  "final_signed_relation_to_healthy_mm":float(true_signed[vertex])} for vertex in normal_rows],
             "private_score_read_only":True,"score_wall_ns":perf_counter_ns()-start}
    if tolerance_pins:
        joined["records"] = {"candidate":pin(candidate),"after":None if proof is None else pin(proof)}
    return put(output,joined)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("name")
    cli.add_argument("candidate",type=Path,nargs="?",default=OLD/"ACTUAL_NATIVE_PREVIEW.npz")
    cli.add_argument("--proof",type=Path)
    args=cli.parse_args()
    print(evaluate(args.candidate,ROOT/args.name/"SCORE.json",proof=args.proof))
