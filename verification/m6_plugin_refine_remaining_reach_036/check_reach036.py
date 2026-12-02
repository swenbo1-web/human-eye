"""Independent finite cases and verified 034 native archive replay for the 036 bound."""
from __future__ import annotations

import argparse
from hashlib import file_digest
from itertools import product
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.local_refine_reach import prove_remaining_reach


RUNS = Path("D:/HumanEye/runs")
OLD = RUNS/"M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034"
FAMILIES = ("face","richie")


def read(path):
    return json.loads(Path(path).read_bytes())


def pin(path):
    resolved = Path(path).resolve(strict=True)
    with resolved.open("rb") as stream:
        sha = file_digest(stream,"sha256").hexdigest()
    return {"path":str(resolved),"bytes":resolved.stat().st_size,"sha256":sha}


def witness_case(gaps, possible, old, edges, lengths, extra, total, budget, *, threshold=0, known=None, scope=None,
                 gap_error=0, geometry_error=0):
    n = len(gaps)
    known = np.ones(n,bool) if known is None else np.asarray(known,bool)
    scope = np.ones(n,bool) if scope is None else np.asarray(scope,bool)
    pairs = np.asarray(edges,dtype=np.int32).reshape(-1,2)
    tested = prove_remaining_reach(gaps,scope,known,np.asarray(possible,bool),old,pairs,lengths,
        maximum_extra_mm=extra,maximum_cumulative_mm=total,maximum_gradient=1,extra_total_mm=budget,
        threshold_mm=threshold,gap_error_mm=gap_error,geometry_error_mm=geometry_error)
    finite = [i for i in range(n) if scope[i] and known[i] and np.isfinite(gaps[i])]
    obligations = [range(extra+1) if can else (0,) for can in possible]
    optimum = n+1
    choice = None
    for moves in product(*obligations):
        cumulative = [a+b for a,b in zip(old,moves,strict=True)]
        if (sum(moves)>budget or any(abs(d)>total for d in cumulative)
                or any(abs(cumulative[i]-cumulative[j])>cap for (i,j),cap in zip(edges,lengths,strict=True))):
            continue
        remaining = sum(gaps[i]-moves[i]>threshold for i in finite)
        if remaining < optimum:
            optimum,choice = remaining,moves
    assert choice is not None
    count = tested.get("at_least_known_points_still_above_tolerance")
    assert count is None or count <= optimum
    return {"certificate":tested,"enumerated_minimum_remaining":optimum,"attaining_assignment":list(choice)}


def synthetic():
    """Flooring a real solution preserves integer thresholds, caps and difference bounds."""
    cases = {
        "exact_equality_at_threshold_and_budget": witness_case([2],[True],[0],[],[],1,1,1,threshold=1),
        "same_point_impossible_by_multiple_limits_count_once": witness_case(
            [2,0],[True,False],[0,0],[(0,1),(0,1)],[0,0],1,1,1),
        "each_fits_alone_but_shared_total_does_not": witness_case([1,1],[True,True],[0,0],[],[],1,1,1),
        "actual_known_complete_feasible": witness_case([1,2],[True,True],[0,0],[(0,1)],[1],2,2,3),
        "larger_unknown_scope_not_a_defect_count": witness_case(
            [2,98,47,-2,np.nan],[False,True,True,False,False],[0]*5,[],[],2,2,2,
            known=[True,False,False,True,True]),
        "known_normal_is_not_a_suggested_repair": witness_case([0,-2],[False,False],[0,0],[],[],0,0,0),
        "uncertainty_cannot_promote_near_boundary": witness_case([.001],[False],[0],[],[],0,0,0,gap_error=.002),
        "negative_existing_signed_offset": witness_case([3,2,0],[True,True,False],[-1,0,0],
                                                       [(0,1),(1,2)],[3,1],2,2,3),
        "briefly_unavailable": witness_case([7], [True],[0],[],[],2,2,2,known=[False]),
    }
    expected = {"exact_equality_at_threshold_and_budget":0,"same_point_impossible_by_multiple_limits_count_once":1,
                "each_fits_alone_but_shared_total_does_not":1,"actual_known_complete_feasible":0,
                "larger_unknown_scope_not_a_defect_count":1,"known_normal_is_not_a_suggested_repair":0,
                "uncertainty_cannot_promote_near_boundary":0,"negative_existing_signed_offset":2}
    for key, number in expected.items():
        assert cases[key]["certificate"]["at_least_known_points_still_above_tolerance"]==number, key
    assert cases["briefly_unavailable"]["certificate"]["status"]=="insufficient_evidence"
    checked = weaker = 0
    for values in product(range(3),repeat=3):
        for caps in ((0,1),(1,1),(0,2),(2,2)):
            for permissions in ((True,True,True),(False,True,True),(True,False,True)):
                for budget in range(4):
                    pair=witness_case(values,permissions,[0,0,0],[(0,1),(1,2)],caps,2,2,budget)
                    value=pair["certificate"]["at_least_known_points_still_above_tolerance"]
                    weaker+=int(value<pair["enumerated_minimum_remaining"])
                    checked+=1
    return {"named":cases,"bounded_against_exact_integer_optimum":checked,"deliberately_weaker_than_exact":weaker}


def archived(case, inventory):
    lane = OLD/"engineering/candidate_001"/(case+"_open")
    names = ("LIVE_CENTER_TRANSITION_032.json","ACTUAL_TRANSITION_PREVIEW.json","READ_DETECTION_POINTS.json",
             "ORIGINAL_NATIVE_ARRAYS.npz","SELECTED_MEDIUM_ARRAYS.npz","ACTUAL_TRIAL_ARRAYS.npz","PRODUCT_REOPEN.json")
    refs = {name:pin(lane/name) for name in names}
    assert all(inventory[Path(row["path"])]==row["sha256"] for row in refs.values())
    config, proposal, detection = (read(lane/name) for name in names[:3])
    conf = config["local_refine"]
    proof, permit = (conf[key] for key in ("registration","center_permission"))
    transition = proposal["result"]["transition"]
    probe = detection["result"]["transition_detection"]
    visual = read(lane/"PRODUCT_REOPEN.json")
    assert proposal["result"]["evaluated_geometry_sha256"] == probe["binding"]["evaluated_geometry_sha256"]
    assert probe["binding"]["selected_geometry_sha256"] == permit["selected_geometry_sha256"]
    assert visual["verified"] and visual["save_receipt"]["evaluated_geometry_sha256"] == probe[
        "binding"]["evaluated_geometry_sha256"]
    assert visual["verification"]["readback"]["last_stroke"]["geometry_by_weight"]["1/0"] == permit[
        "selected_geometry_sha256"]
    ref = conf["measurement"]["reference"]
    target = np.asarray(read(ref["path"])["positions_world"])
    assert pin(ref["path"])["sha256"] == ref["sha256"] == probe["binding"]["approved_reference_sha256"]
    loaded = [np.load(lane/f,allow_pickle=False) for f in names[3:6]]
    try:
        original, displaced, revised = (x["world"] for x in loaded)
        triangles = loaded[0]["triangles"]
        assert all(np.array_equal(item["triangles"],triangles) for item in loaded)
    finally:
        for item in loaded:
            item.close()
    axis = np.array(proof["view_direction_outward"],dtype=np.float64)
    axis /= np.linalg.norm(axis)
    scale = proof["units_m"]*1000
    gap_mm, after_mm = ((target-v)@axis*scale for v in (displaced,revised))
    old_mm = (displaced-original)@axis*scale
    all_points = np.arange(len(original))
    scope = np.isin(all_points,permit["inspection_vertices"])
    possible = np.isin(all_points,transition["writable_vertices"])
    known = np.zeros(len(original),dtype=bool)
    current_moved = np.any(revised != displaced,axis=1)
    assert int(current_moved.sum()) in (68,3) and not (current_moved & ~possible).any()
    hard = set().union(*proof["hard_regions"].values())
    assert not hard.intersection(transition["writable_vertices"]) and set(transition["writable_vertices"])<=set(
        permit["vertices"])
    for point in probe["points"]:
        i=point["source_vertex"]
        measured = point["before_signed_residual_mm"]
        finished = point["signed_residual_mm"]
        if measured is not None and finished is not None:
            assert point["source_face_witness"] and point["before_source_face_witness"]
            assert abs(measured-gap_mm[i])<1.e-8 and abs(finished-after_mm[i])<1.e-8
            known[i]=True
    edges = np.unique(np.sort(triangles[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    length_mm = np.linalg.norm(original[edges[:,0]]-original[edges[:,1]],axis=1)*scale
    threshold = probe["thresholds_mm"]["confirmed_outside"]
    margin = conf["measurement"]["evidence_error_mm"]+.002
    controls = {"maximum_extra_mm":transition["extra_peak_cap_mm"],
                "maximum_cumulative_mm":transition["cumulative_peak_cap_mm"],
                "maximum_gradient":transition["native_edge_gradient_limit"],
                "extra_total_mm":permit["extra_total_mm"],"threshold_mm":threshold,
                "gap_error_mm":margin,"geometry_error_mm":.002}
    full = prove_remaining_reach(gap_mm,scope,known,possible,old_mm,edges,length_mm,**controls)
    narrow = prove_remaining_reach(gap_mm,scope,known & possible,possible,old_mm,edges,length_mm,**controls)
    for proof, sample in ((full,known),(narrow,known & possible)):
        assert 0 < proof["at_least_known_points_still_above_tolerance"] <= int((scope & sample & (after_mm>threshold)).sum())
    return {"source_files":refs,"reference":ref,"parameters":controls,
            "actual":{"before_above":int((scope & known & (gap_mm>threshold)).sum()),
                      "after_above":int((scope & known & (after_mm>threshold)).sum()),
                      "moved":int(current_moved.sum()),"preserved_outside_and_hard":True},
            "full_reused_paired_observations":full,"only_verified_writable_baseline_sample":narrow}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument("--out",type=Path,required=True)
    opts=parser.parse_args()
    started=perf_counter_ns()
    source=pin(OLD/"RAW_INVENTORY.json")
    assert source["sha256"]=="c7026ddf1a31316d80c48d0ae3063e83f3d73c3bba36426739624bfd5fae80d2"
    frozen={Path(row["path"]).resolve():row["sha256"] for row in read(source["path"])["files"]}
    book={"prior_ordinary_inventory":source,"numerical":synthetic(),
          "native_ordinary_replay":{fam:archived(fam,frozen) for fam in FAMILIES},
          "model_calls":0,"render_calls":0,"blender_starts":0,"wall_ns":perf_counter_ns()-started}
    opts.out.parent.mkdir(exist_ok=True,parents=True)
    with opts.out.open("x",encoding="utf8") as stream:
        json.dump(book,stream,indent=2,allow_nan=False)
    for case,data in book["native_ordinary_replay"].items():
        print(case, "full", data["full_reused_paired_observations"]["at_least_known_points_still_above_tolerance"],
              "support only",data["only_verified_writable_baseline_sample"]["at_least_known_points_still_above_tolerance"])
    print(pin(opts.out))
