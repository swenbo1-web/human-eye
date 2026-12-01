"""Post-run source-face and support attribution for the sealed Face comparison."""
from __future__ import annotations

from heapq import heappop, heappush
from pathlib import Path

import numpy as np

from face_freeze import RAW, ROOT, get, pin, require, save
from face_score import LOCK, PRIVATE, load, world


def main():
    case = RAW/"runtime/face_repair_001/RESULT.json"
    adaptive = get(case)
    require(adaptive["status"] == "no_repair", "Expected sealed observable Face no-repair outcome")
    basis = get(LOCK)
    reg_file = ROOT/"damaged/REGISTRATION.json"
    reg = get(reg_file)
    pt = load(basis["private_targets"])
    before, reference = (world(load(basis["native_reads"][k]["arrays"])) for k in ("damaged","reference"))
    native = load(basis["native_reads"]["damaged"]["arrays"])
    marked = np.asarray(reg["source_vertices"],np.int32)
    r = reg["max_radius_m"]
    anchor = np.asarray(reg["point_world"],np.float64)
    z = np.asarray(reg["view_direction_outward"],np.float64)
    bary = np.asarray(reg["barycentric"],np.float64)
    true_dent = bary @ (reference[marked]-before[marked])
    axial = np.dot(true_dent,z)
    require(np.array_equal(native["faces"][reg["source_triangle"]],marked)
            and np.linalg.norm(bary@before[marked]-anchor) <= 2e-6,
            "Current barycentric marks are not independently bound to the native patch")
    off = (before-anchor) / r
    rproj = np.linalg.norm(off-(off@z)[:,None]*z,axis=1)
    possible = pt["registered_allowed"] & (rproj<=1.12)
    nearest = int(np.argmin(np.where(possible,np.linalg.norm(off,axis=1),np.inf)))
    require(nearest in marked and np.linalg.norm(off[nearest]) < 0.5,
            "Cannot independently locate the connected variant seed")
    possible_edges = np.unique(np.sort(native["faces"][:,[[0,1],[1,2],[0,2]]].reshape(-1,2),axis=1),axis=0)
    g={}
    for i,j in possible_edges[possible[possible_edges].all(axis=1)]:
        weight=float(np.linalg.norm(off[i]-off[j]))
        g.setdefault(i,[]).append((j,weight))
        g.setdefault(j,[]).append((i,weight))
    present={nearest:float(np.linalg.norm(off[nearest]))}
    pending=[(present[nearest],nearest)]
    while pending:
        length, i=heappop(pending)
        if length!=present[i]:
            continue
        for j, edge in g.get(i,[]):
            trial = length + edge
            if trial<present.get(j,1.60):
                present[j] = trial
                heappush(pending,(trial,j))
    ring=np.asarray(sorted(i for i in present if .62<=rproj[i]<=1.12))
    declared=adaptive["preview"]["surface_estimate"]
    require(len(ring)==declared["shoulder_samples"] and len(present)==declared["connected_vertices"],
            "Independent reconstruction did not account for the same fit-input membership")
    changed=pt["native_damage_mask"][ring]
    recess_at_ring=np.linalg.norm((reference-before)[ring],axis=1)*1000
    record={"status":"posthoc_observation","plan_unchanged":True,"not_provided_to_product":True,
            "actual_run":pin(case),"marked_source":pin(reg_file),"score_lock":pin(LOCK),
            "anchor_true_delta_mm":(true_dent*1000).tolist(),"anchor_true_axial_mm":float(axial*1000),
            "anchor_true_lateral_mm":float(np.linalg.norm(true_dent-axial*z)*1000),
            "anchor_live_estimated_gap_mm":declared["anchor_gap_mm"],
            "independently_recovered_fit_ring_count":len(ring),
            "fit_ring_exactly_changed_by_historical_damage_count":int(changed.sum()),
            "fit_ring_shift_over_0_001_mm_count":int((recess_at_ring>.001).sum()),
            "fit_ring_historical_shift_peak_mm":float(recess_at_ring.max()),
            "fit_ring_historical_shift_median_mm":float(np.median(recess_at_ring)),
            "scope":"Known-truth fixture only; fit sample overlap does not establish unique error causation."}
    print(save(PRIVATE/"POSTHOC_SUPPORT.json",record))
    print({k:v for k,v in record.items() if k.startswith(("anchor","fit_ring"))})


if __name__=="__main__":
    main()
