"""Read-only A/P equivalence and the observed D48 preparation ceiling."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction
import json
from pathlib import Path

import run
import summarize


def comparable_snapshot(folder):
    data=run.read(folder/"BEFORE.json")
    return {key:data[key] for key in ("geometry","scale","frame","subframe","scene","layer")}


def comparable_result(receipt):
    fact={k:v for k,v in receipt.items() if k not in ("trace_id","binding")}
    copy={k:v for k,v in receipt["binding"].items() if k not in (
        "scene_revision","scene_fingerprint","document_epoch","runtime_source_sha256")}
    fact["binding"]=copy
    return run.binary(fact)


def full_work(folder, trace):
    matches=[row["task_work"] for row in run.lines(folder/"client/AUDIT.jsonl")
             if row.get("event")=="observe" and row["request_id"]==trace["request_id"]]
    assert len(matches)==1
    return matches[0]


def aabb_check():
    source=run.RELEASE/"B_D48/INITIAL.json"
    rows=run.read(source)["objects"]
    bounds={}
    for row in rows:
        vertices=row["vertices_world"]
        used={vertex for triangle in row["triangles"] for vertex in triangle}
        assert len(vertices)==len(used)
        coords=list(zip(*(tuple(map(Fraction,vertices[i])) for i in sorted(used))))
        bounds[row["name"]]=tuple((min(axis),max(axis)) for axis in coords)
    target=bounds.pop("Target")
    gaps={name:[str(max(x1-y2,y1-x2,0)) for (x1,x2),(y1,y2) in zip(target,bound)]
          for name,bound in sorted(bounds.items())}
    assert len(gaps)==47 and all(gap==["0","0","0"] for gap in gaps.values())
    return {"status":"no_strict_exclusion","source":run.pin(source),
            "method":"exact binary64 rationals, only original triangle-referenced vertices, squared Euclidean gap",
            "nonzero_candidates":0,"zero_candidates":len(gaps),"axis_gaps_m_exact":gaps}


def main():
    path=run.RAW/"slots"
    left=path/"d48_A_01/D48"
    right=path/"d48_P_01/D48"
    plan=run.RAW/"preflight/D48_PAIR_PLAN.json"
    pre=run.read(plan)
    assert pre["order"]==["d48_A_01","d48_P_01"]
    install=run.RAW/"diagnostic/DIAGNOSTIC_INSTALL.json"
    probe=run.read(install)
    assert pre["probe_sha256"]==run.pin(install)["sha256"]
    a=summarize.collect(left,"D48")
    p=summarize.collect(right,"D48",probe["source_sha256"])
    assert comparable_snapshot(left)==comparable_snapshot(right)
    assert a["resident_after"]["work"].keys()==p["resident_after"]["work"].keys()
    assert {k:v for k,v in a["resident_after"]["work"].items() if not k.endswith("_ns")}=={
        k:v for k,v in p["resident_after"]["work"].items() if not k.endswith("_ns")}
    gates=[]
    for ar,pr in zip(a["rows"],p["rows"]):
        at,pt=ar["telemetry"],pr["telemetry"]
        assert ar["step"]==pr["step"]
        assert comparable_result(ar["result"])==comparable_result(pr["result"])
        assert full_work(left,at)==full_work(right,pt)
        assert [s["name"] for s in at["spans"]]==[s["name"] for s in pt["spans"]]
        assert ar["result"]["binding"]["directory_sha256"]==pr["result"]["binding"]["directory_sha256"]
        assert ar["image_native_block_count"]==pr["image_native_block_count"]==0
        ab=ar["timing"]["business_ns"]
        pb=pr["timing"]["business_ns"]
        delta=pb-ab
        absolute=pre["max_abs_delta_ms"]*1_000_000
        fraction=ab*pre["max_frac_delta"]
        gates.append({"step":ar["step"],"baseline_business_ns":ab,"diagnostic_business_ns":pb,"difference_ns":delta,
            "relative_difference":delta/ab,"abs_cap_ns":absolute,"five_percent_cap_ns":fraction,
            "perturbation_pass":abs(delta)<=min(absolute,fraction),
            "host_a_ns":ar["exclusive"]["host"],"host_p_ns":pr["exclusive"]["host"],
            "nearest_a_ns":ar["exclusive"]["product_work"],"nearest_p_ns":pr["exclusive"]["product_work"],
            "equivalent_public_facts_route_cache_and_full_work_counters":True})
    phases=p["rows"][0]["telemetry"]["diagnostic_036"]
    assert "diagnostic_036" not in p["rows"][1]["telemetry"]
    pairs=phases["pairs"]
    focal=p["rows"][0]["result"]["focal"]["id"]
    assert len(pairs)==47 and {row["left_id"] for row in pairs}=={focal}
    assert len({row["right_id"] for row in pairs})==len(pairs)
    frames=Counter((tuple(row["frame_origin_exact"]),row["frame_factor_exponent"]) for row in pairs)
    first=pairs[0]["phase_totals"]
    all_phases=phases["phase_totals"]
    def summed(*keys):
        return sum(all_phases[k]["ns"] for k in keys)
    def exclusive(parent,*children):
        time=all_phases[parent]["ns"]-summed(*children)
        assert time>=0
        return time
    side_phases=("admit_side_0","frame_coordinates_side_0","frame_triangles_side_0","root_build_side_0")
    assert all(all_phases[key]["count"]==47 and first[key]["count"]==1 for key in side_phases)
    retained_target=summed(*side_phases)-sum(first[key]["ns"] for key in side_phases)
    phases_exclusive={
        **{name:all_phases[name]["ns"] for name in (
            "admit_side_0","admit_side_1","frame_coordinates_side_0","frame_coordinates_side_1",
            "frame_triangles_side_0","frame_triangles_side_1","root_build_side_0","root_build_side_1",
            "traversal_tree","rounded_distance","witness_reconstruction","point_publication")},
        "admit_other":exclusive("admit_total","admit_side_0","admit_side_1"),
        "frame_other":exclusive("integer_frame_total","frame_coordinates_side_0","frame_coordinates_side_1",
                                "frame_triangles_side_0","frame_triangles_side_1"),
        "roots_other":exclusive("distance_roots_total","root_build_side_0","root_build_side_1"),
        "nearest_other":exclusive("nearest_total","distance_roots_total","traversal_tree"),
        "surface_other":exclusive("surface_total","admit_total","integer_frame_total","nearest_total",
                                   "rounded_distance","witness_reconstruction","point_publication"),
    }
    assert sum(phases_exclusive.values())==all_phases["surface_total"]["ns"]
    proof={"status":"equivalent","perturbation_fully_passed":all(g["perturbation_pass"] for g in gates),
           "stage_role":"diagnostic only; no optimization candidate",
           "proof_scope":"source data and directory equal; identity/session revision change by fresh owned process and declared build",
           "plan":run.pin(plan),"install":run.pin(install),"rows":gates,"phase_totals":all_phases,
           "phase_exclusive_ns":phases_exclusive,
           "frame_groups":[{"origin_exact":o,"factor_exponent":e,"pairs":n} for (o,e),n in frames.items()],
           "target_preparation":{
               "left_rebuilds":len(pairs),"right_unique":len(pairs),"left_potential_reuses":len(pairs)-len(frames),
               "admit_frame_roots_both_sides_ns":summed("admit_total","integer_frame_total","distance_roots_total"),
               "first_left_still_paid_ns":sum(first[k]["ns"] for k in side_phases),
               "observed_ceiling_before_overhead_ns":retained_target,
               "observed_fraction_of_diagnostic_cold":retained_target/gates[0]["diagnostic_business_ns"],
               "status":"low_measured_upper_bound; fully eliminating these repeated slices is an optimistic what-if",
               "added_cost":"request-local keying/identity validation, retained payload and maintenance unimplemented/unmeasured"},
           "strict_object_aabb":aabb_check(),
           "baseline":a,"diagnostic":p}
    dest=run.RAW/"slots/D48_PAIR_COMPARISON.json"
    run.save(dest,proof)
    print(json.dumps(run.pin(dest),ensure_ascii=False))


if __name__=="__main__":
    main()
