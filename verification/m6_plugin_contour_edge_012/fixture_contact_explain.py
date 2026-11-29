"""Relate the 012 development stop to actual native pairs and an exact 3D witness."""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
import importlib.util
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

from fixture_holdout import HERE, pin, read, save
from fixture_score import checked
from fixture_truth import overlap_check


def kernel():
    path=HERE.parent/"m6_coupled_probe_001/evaluate.py"
    spec=importlib.util.spec_from_file_location("contour012_contact",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def exact_pair(core, xyz, ids_a, ids_b):
    world=xyz[np.r_[ids_a,ids_b]].tolist()
    scale=core.common_factor(world,[])
    vertices=[core.integer_point(row,scale) for row in world]
    a,b=vertices[:3],vertices[3:]
    work=core.Work()
    hit=core.surface.intersection(a,b,work)
    world_hit=[[Fraction(v)/scale for v in vertex] for vertex in hit]
    return dict(status="intersection" if hit else "empty",
                exact_coordinates_m=[[str(Fraction(v)) for v in p] for p in world_hit],
                approximate_coordinates_m=[[float(v) for v in p] for p in world_hit],
                relation=core.surface.relation(hit,a,b) if hit else None)


def explain(score_record):
    started=perf_counter_ns()
    review=read(score_record)
    truth=read(checked(review["truth"]))
    first=read(checked(review["first_failure"]))
    case=read(checked(first["case"]))
    source=next(s for s in truth["slots"].values() if not s["changed"] and not s["clutter"])
    with np.load(checked(source["fixture_native"])) as regular:
        normal=dict(regular)
    with np.load(checked(case["before"]["geometry"])) as capture:
        before=dict(capture)
    with np.load(checked(case["after"]["geometry"])) as capture:
        after=dict(capture)
    geometry=first["geometry"]
    changed=np.array(geometry["changed_vertex_ids"])
    if len(changed)==0:
        raise ValueError("Expected actual candidate edits.")
    saved=Path(score_record).with_name("HEALTHY_SAME_SCOPE_INTERSECTION.json")
    if saved.exists():
        comparisons=read(saved)
        comparisons_ref=pin(saved)
    else:
        comparisons=overlap_check(normal,after,changed)
        comparisons_ref=save(saved,comparisons)
    before_rows=geometry["contact_proof"]["before"]["intersections"]
    after_rows=geometry["contact_proof"]["after"]["intersections"]
    positive=[r for r in after_rows if r["relation"]=="transverse_crossing"]
    if len(positive)!=23 or before_rows or not comparisons["after"]["scan_complete"]:
        raise ValueError("Frozen stop reason differs from the actual reopened data.")
    clean_keys={tuple(row["pair"]) for row in comparisons["before"]["intersections"]}
    candidate_keys={tuple(row["pair"]) for row in after_rows}
    assert not candidate_keys&clean_keys
    core=kernel()
    pair=positive[0]["pair"]
    ids_a,ids_b=after["triangles"][pair]
    moved=[sorted(int(i) for i in set(ids)&set(changed)) for ids in (ids_a,ids_b)]
    rep={label:exact_pair(core,mesh["world"],ids_a,ids_b)
         for label,mesh in (("healthy",normal),("before",before),("after",after))}
    if tuple(rep[k]["status"] for k in ("healthy","before","after"))!=("empty","empty","intersection"):
        raise ValueError("Representative pair status check did not reproduce.")
    relation_total=dict(Counter(r["relation"] for r in after_rows))
    hierarchy=Counter()
    for row in after_rows:
        left,right=after["triangles"][row["pair"]]
        affected_count=sum(bool(set(verts)&set(changed)) for verts in (left,right))
        hierarchy[affected_count]+=1
    expected_after=checked(case["after"]["geometry"])
    return dict(score=pin(score_record), chosen_case=first["case"], status="verified_contact_counterexample",
        before_count=len(before_rows), after_count=len(after_rows), relations=relation_total,
        healthy_comparison_same_exact_changed_scope=comparisons_ref,
        healthy_extra_matching_pairs=0, newly_affected_triangles_per_pair=dict(hierarchy),
        independent_reopen_geometry=pin(expected_after),
        representative={"source_triangle_rows":pair,"native_polygon_ids":after["polygon_ids"][pair].tolist(),
                        "source_vertex_rows":[ids_a.tolist(),ids_b.tolist()], "vertices_moved_per_face":moved,
                        "candidate_signed_lateral_displacement_m":[float(after["world"][i,1]-before["world"][i,1])
                                                                        for i in sorted(set(moved[0])|set(moved[1]))],
                        "crossing":rep}, wall_ns=perf_counter_ns()-started)


if __name__=="__main__":
    scored=Path(sys.argv[1])
    output=scored.with_name("CONTACT_ATTRIBUTION.json")
    if output.exists():
        output=scored.with_name("CONTACT_ATTRIBUTION_RECHECK.json")
    print(save(output,explain(scored)))
