"""Necessary limits for one 034 center stroke replanned from its selected medium.

Only the two orthonormal, axis-aligned, unit-scale fixtures are supported here.
This reader never runs a brush or changes the native data.
"""
from fractions import Fraction
from hashlib import sha256
from heapq import heapify, heappop, heappush
from math import ceil, floor, isqrt
from pathlib import Path
import json

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034/engineering/candidate_001")
PER_MM = 1_000_000


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def affordable(costs, budget):
    total = 0
    for count,cost in enumerate(sorted(costs)):
        if total+cost > budget:
            return count
        total += cost
    return len(costs)


def outward_edge(source, i, j, gradient):
    squared = sum((Fraction(float(s))-Fraction(float(t)))**2 for s,t in zip(source[i],source[j],strict=True))
    squared = max(squared,Fraction(1,10**24)) * (1000*PER_MM*gradient)**2
    lo = isqrt(squared.numerator // squared.denominator)
    return lo + int(lo*lo*squared.denominator < squared.numerator)


def upper_limits(edges, old, active, cap, total_cap, pad):
    # Only edges incident to a writable vertex are needed. Dropping any other
    # constraint relaxes the feasible set in the direction required by this proof.
    graph = {}
    for i,j,cost in edges:
        graph.setdefault(i,[]).append((j,cost+pad))
        graph.setdefault(j,[]).append((i,cost+pad))
    upper = {i:ceil((min(old[i]+cap,total_cap) if i in active else old[i])*PER_MM)+pad for i in graph}
    queue = [(v,i) for i,v in upper.items()]
    heapify(queue)
    while queue:
        value,i = heappop(queue)
        if value != upper[i]:
            continue
        for j,allowance in graph[i]:
            proposal = value+allowance
            if proposal<upper[j]:
                upper[j]=proposal
                heappush(queue,(proposal,j))
    return upper


def evaluate(name, inventory):
    p = ROOT/(name+"_open")
    files = ["LIVE_CENTER_TRANSITION_032.json","ACTUAL_TRANSITION_PREVIEW.json","READ_DETECTION_POINTS.json",
             "ORIGINAL_NATIVE_ARRAYS.npz","SELECTED_MEDIUM_ARRAYS.npz","ACTUAL_TRIAL_ARRAYS.npz"]
    pins = {fn:digest(p/fn) for fn in files}
    assert all(inventory[(p/fn).resolve()] == pins[fn] for fn in files)
    config = read(p/files[0])["local_refine"]
    transition = read(p/files[1])["result"]["transition"]
    detection = read(p/files[2])["result"]["transition_detection"]
    scale = config["registration"]["units_m"]
    outward = np.asarray(config["registration"]["view_direction_outward"])
    dim = np.flatnonzero(outward)
    assert scale == 1 and len(dim)==1 and abs(outward[dim[0]])==1
    axis = int(dim[0])
    sign = int(outward[axis])
    with np.load(p/files[3]) as base, np.load(p/files[4]) as selected, np.load(p/files[5]) as trial:
        source,medium,after,tri = base["world"],selected["world"],trial["world"],base["triangles"]
        assert np.array_equal(tri,selected["triangles"]) and np.array_equal(tri,trial["triangles"])
    ref = config["measurement"]["reference"]
    refpath = Path(ref["path"])
    assert digest(refpath)==ref["sha256"]
    target = np.array(read(refpath)["positions_world"])
    active = set(transition["writable_vertices"])
    spatial = config["center_permission"]
    assert active <= set(spatial["vertices"])
    hard = set(sum(config["registration"]["hard_regions"].values(),[]))
    assert active.isdisjoint(hard)
    moved = set(np.flatnonzero(np.any(after!=medium,axis=1)).tolist())
    assert moved <= active
    cap = Fraction(transition["extra_peak_cap_mm"])
    total_cap = Fraction(transition["cumulative_peak_cap_mm"])
    budget = Fraction(transition["extra_total_limit_mm"])
    assert budget == spatial["extra_total_mm"]
    cutoff = Fraction(detection["thresholds_mm"]["confirmed_outside"])
    points = {row["source_vertex"]:row for row in detection["points"]}
    assert set(points)==set(spatial["inspection_vertices"])
    valid = {i for i,r in points.items() if r["before_signed_residual_mm"] is not None and r["signed_residual_mm"] is not None}
    assert len(valid)==len(points)  # This planning probe supports these two clear captures.
    def depth(x,y,i):
        return (Fraction(float(x[i,axis]))-Fraction(float(y[i,axis]))) * (1000*sign)
    before_depth = {i:depth(target,medium,i) for i in valid}
    after_depth = {i:depth(target,after,i) for i in valid}
    for i in valid:
        row = points[i]
        assert abs(float(before_depth[i])-row["before_signed_residual_mm"]) < 1e-8
        assert abs(float(after_depth[i])-row["signed_residual_mm"]) < 1e-8
        assert row["before_source_face_witness"] and row["source_face_witness"]
    bad = {i for i in valid if before_depth[i]>cutoff}
    after_bad = {i for i in valid if after_depth[i]>cutoff}
    assert len(after_bad) == detection["residual_counts"]["remaining_dent"]
    # The actual envelope uses the original triangulation, with lengths in metres.
    edges=np.unique(np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    incident = edges[np.isin(edges,list(active)).any(axis=1)].tolist()
    gradient = Fraction(transition["native_edge_gradient_limit"])
    arcs = [(i,j,outward_edge(source,i,j,gradient)) for i,j in incident]
    old = {i:depth(medium,source,i) for i in {v for a in incident for v in a}|bad}
    checks = {}
    for pad in (1,2000):
        # Round necessary motion down, available budget and ceilings up, and give
        # every comparison extra room (also repeated at 0.002 mm rather than 1 grid unit).
        costs = {i:max(0,floor((before_depth[i]-cutoff)*PER_MM)-pad) for i in bad}
        relaxed_budget = ceil(budget*PER_MM)+pad
        upper = upper_limits(arcs,old,active,cap,total_cap,pad)
        fixed = bad-active
        individually_blocked = {i for i in bad & active if floor((old[i]+before_depth[i]-cutoff)*PER_MM)-pad>upper[i]}
        assert (fixed|individually_blocked) <= after_bad
        possible = bad-fixed-individually_blocked
        affordable_count = affordable([costs[i] for i in possible],relaxed_budget)
        lower_bound = len(bad)-affordable_count
        assert lower_bound<=len(after_bad)
        checks[str(pad/PER_MM)] = {
            "sum_limit_only_min_still_above":len(bad)-affordable(list(costs.values()),relaxed_budget),
            "sum_and_fixed_only_min_still_above":len(bad)-affordable([costs[i] for i in bad-fixed],relaxed_budget),
            "already_excluded_by_current_stroke":len(fixed), "further_individual_edge_or_peak_exclusions":len(individually_blocked),
            "additional_unavoidable_count_from_sum":len(possible)-affordable_count,
            "min_still_above_with_all_three_bounds":lower_bound,
            "possible_count_upper_bound_not_a_feasible_plan":affordable_count}
    return {"sampled":len(valid), "baseline_above":len(bad), "actual_trial_above":len(after_bad),
            "writable_for_this_operation":len(active), "actual_moved":len(moved),
            "prior_stroke_total_allowance_mm":float(budget),"actual_sum_motion_mm":transition["actual_extra_mm"],
            "sum_minimum_axial_motion_to_fix_all_observed_deficits_mm":float(sum(before_depth[i]-cutoff for i in bad)),
            "actual_center_depth_mm":[detection["center"]["before_target_depth_mm"],detection["center"]["target_depth_mm"]],
            "no_other_vertex_moved":not bool(moved-active), "threshold_mm":float(cutoff),"grid_units_per_mm":PER_MM,
            "conservative_padding_mm":checks, "files":pins, "reference_sha256":ref["sha256"]}


if __name__ == "__main__":
    index = ROOT.parents[1]/"RAW_INVENTORY.json"
    assert digest(index) == "c7026ddf1a31316d80c48d0ae3063e83f3d73c3bba36426739624bfd5fae80d2"
    recorded = {Path(row["path"]).resolve():row["sha256"] for row in read(index)["files"]}
    result = {name:evaluate(name,recorded) for name in ("face","richie")}
    (HERE/"LIMITS.json").write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
    for name,r in result.items():
        print(name,r["baseline_above"],r["actual_trial_above"],r["conservative_padding_mm"])
