"""Seal the authorized private baseline after the immutable 061 public plan."""
from __future__ import annotations

from fractions import Fraction as Q
from math import fsum, isclose
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from material061 import Child, SIMPLEX, flat, pair_tiles, require, strict_parent_exclusion
from metrics061 import summarize
from lineage061 import normalize, zero_source_error
from adapter060 import changed_qualified_polygon, native_capture, stage
from score046 import pin, put, read, verified

HERE=Path(__file__).resolve().parent
RUNS=Path("D:/HumanEye/runs")
ROOT=RUNS/"M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061"
PRIVATE=ROOT.with_name(ROOT.name+"-PRIVATE-SCORE")
PREVIOUS=RUNS/"M6-PLUGIN-REFINE-YANYITE-PATCH-060-PRIVATE-SCORE"/"diagnostic_001"
PLAN=ROOT/"planning/PUBLIC_PLAN_001.json"
REQUIRED="55b15ddc86a4e7be8309992b0e5f127990c83d57f3c62892f04216fe32a71b57"
PREVIOUS_PROOF="f6b2a2f828da3bba9b50b9f831924898fe399a246fc3c5d4730c28f71d59902d"
SOURCE_CURRENT="afcd55c6cfcfbe8d316417d0aa47e45628742d2dd478499c1c9b2c811414cb00"
SOURCE_REFERENCE="3345bce2f270058293df9259b5743f4f25a702814b864185f631859a6315dd98"


def arrays(path):
    with np.load(verified(path),allow_pickle=False) as data:
        return {key:data[key] for key in data.files}


def authorities():
    stamp=pin(PLAN)
    require(stamp["sha256"]==REQUIRED,"Formal public score/domain and algorithm freeze changed")
    plan=read(PLAN)
    require(plan["before_private_health_read"] and plan["no_candidate_generated"],
            "Private score source read would precede the real method freeze")
    public=read(verified(plan["frozen_public_060"]))
    require(plan["units_m"]==1. and public["saw_private_health_coordinates"] is False,
            "The frozen physical source registration changed")
    baseline_receipt=PREVIOUS/"GEOMETRY_DIAGNOSTIC.json"
    custody=pin(baseline_receipt)
    require(custody["sha256"]==PREVIOUS_PROOF,
            "Earlier private approved input provenance changed")
    passed=read(baseline_receipt)
    require(passed["status"]=="diagnostic_source_and_quad_verified"
            and passed["same_state_native_repeat"]["read_difference_maxima_mm"]==[0.,0.],
            "No real same-state archived proof")
    sources=passed["coordinate_readbacks"]
    originals=[]
    for key,expected in (("current_repeat",SOURCE_CURRENT),("healthy_original",SOURCE_REFERENCE)):
        receipt=sources[key]
        require(receipt["source_unchanged"] and receipt["exit"]==0 and receipt["reaped"],
                "Prior real native source was not independently captured and cleanly released")
        original,proof=stage(receipt["native"],receipt["arrays"])
        require(proof["source_sha256"]==expected,"Wrong authorized original private asset")
        originals.append((original,proof))
    require(passed["inspection"]["score_domain_frozen"] is False,
            "Old diagnostic must not be used as a frozen score")
    return plan,public,originals,stamp,custody


def coordinates(s):
    return flat(tuple(Q(t) for t in s))


def scope_and_line(plan,public,source):
    spec=plan["score_domain"]
    inspect=set(spec["inspection"])
    known=inspect-set(spec["unknown_kept"])
    direct=set(spec["excluded_direct_inputs"])
    strict=set(spec["excluded_additional_common_corner_strict"])
    selected={row["source_triangle"] for row in plan["subdivisions"]}
    require(len(inspect)==37 and sorted(inspect)==sorted(public["public_inspection_rows"])
            and sorted(spec["unknown_kept"])==sorted(public["unresolved_current_rows"])
            and set(spec["primary_known_rows"])==known-direct
            and set(spec["strict_known_rows"])==known-direct-strict,
            "The published primary/secondary denominators do not follow the original source scope")
    target_faces={m["triangle"] for m in public["marks"]}
    guide=set()
    pieces={}
    for row in plan["guide_pieces"]:
        native=row["native_triangle"]
        guide.add(native)
        require(row["parent_loop_corners"]==list(source.raw_face(native).loops)
                and row["parent_vertices"]==source.triangles[native].tolist(),
                "Orange guide piece no longer binds to the original native triangle")
        pieces.setdefault(native,[]).append((coordinates(row["start_barycentric"]), coordinates(row["end_barycentric"])))
    all_direct=(target_faces|guide)&known
    independent=strict_parent_exclusion(source,known,target_faces,guide)
    require(direct==all_direct and strict==independent-direct and (selected & (known-direct))=={38032}
            and not (selected & (known-direct-strict)),
            "Native source faces implicated by the frozen input plan do not reproduce")
    locations={}
    for m in public["marks"]:
        row=m["triangle"]
        values=tuple(Q(str(v)) for v in m["barycentric"])
        normalized=tuple(v/sum(values) for v in values)
        require(list(source.raw_face(row).loops)==m["corner_loops"] and source.triangles[row].tolist()==m["vertices"],
                "A registered material mark no longer matches before source coordinates")
        locations.setdefault(row,[]).append(flat(normalized))
    return spec,target_faces,guide,locations,pieces


def actual_zero_geometry(original, healthy, plan, definition, locations, pieces, original_tiles):
    leaf=ROOT/"research/zero_001"
    source=leaf/"states/original/NATIVE.json"
    zero=leaf/"states/zero/NATIVE.json"
    mint=read(leaf/"RESULT.json")
    require(mint["status"]=="requires_independent_zero_qualification" and mint["actual_key_value"]==0.,
            "Only the actual unenabled prototype is referenced by this score preparation")
    require(read(leaf/"CLOSED.json")["exit_code"]==0,"Unenabled prototype owner did not exit")
    loaded_original,source_sha,unused=native_capture(pin(source),read(source)["arrays"])
    baseline,_=stage(pin(source),read(source)["arrays"])
    require(source_sha==SOURCE_CURRENT and np.array_equal(original.world,baseline.world)
            and np.array_equal(original.triangles,baseline.triangles)
            and np.array_equal(original.triangle_loops,baseline.triangle_loops),
            "Current physics before dilation is not the actual frozen original mesh")
    zero_meta,returned_source,uv=native_capture(pin(zero),read(zero)["arrays"])
    require(returned_source==SOURCE_CURRENT and zero_meta["pid"]==loaded_original["pid"],
            "Prototype zero snapshot does not come from this actual current-only process")
    mapping=pin(leaf/"LINEAGE.npz")
    require(read(leaf/"LINEAGE.json")["arrays_sha256"]==mapping["sha256"], "Frozen staged child lineage changed")
    selected=set(definition["inspection"])|{row["native_triangle"] for row in plan["guide_pieces"]}
    parents=normalize(original,uv,arrays(mapping),selected)
    measured_in=selected-set(parents)
    required_unknown=set(definition["unknown_kept"])
    require(measured_in<=required_unknown,"Actual zero topology cannot be traced to a required original parent")
    own_zero=zero_source_error(original,uv,parents,1000.)
    mesh_change=changed_qualified_polygon(original,healthy)
    derived,_,_=pair_tiles(original,healthy,uv,parents,definition["inspection"],locations,pieces,required_unknown,
                          1000.,changed_polygon=mesh_change)
    by_parent_orig={row:fsum(x.area_mm2 for x in original_tiles if x.parent==row) for row in definition["inspection"]}
    by_parent_refined={row:fsum(x.area_mm2 for x in derived if x.parent==row) for row in definition["inspection"]}
    require(all(isclose(by_parent_refined[i],v,rel_tol=1e-9,abs_tol=1e-10)
                for i,v in by_parent_orig.items()), "Zero partition altered a frozen healthy scoring area")
    return {"actual_saved_prototype_zero_stage_only":pin(zero),"actual_original_geometry":pin(source),
            "lineage":mapping,"before_to_zero_world_identity":own_zero,"selected_actual_original_parents":len(parents),
            "known_parent_reference_area_unchanged":True,"largest_area_residual_mm2":max(
                abs(by_parent_refined[i]-v) for i,v in by_parent_orig.items()),
            "no_activation_or_render_judgment_performed":True,"actual_zero_pid":zero_meta["pid"]}


def prepare():
    began=perf_counter_ns()
    plan,public,(original_record,healthy_record),plan_pin,historical=authorities()
    original,old=original_record
    healthy,ref=healthy_record
    spec,marks,guide,locations,pieces=scope_and_line(plan,public,original)
    rows=spec["inspection"]
    old_basis=tuple((1-u-v,u,v) for u,v in SIMPLEX)
    direct_sources={row:[Child(row,tuple(map(int,original.triangles[row])),old_basis)] for row in rows}
    changed_polygon=changed_qualified_polygon(original,healthy)
    tiles,unknown_reasons,overlay=pair_tiles(original,healthy,{"world":original.world},direct_sources,
        rows,locations,pieces,set(spec["unknown_kept"]),1000.,changed_polygon=changed_polygon)
    baseline={}
    for name, members in (("inspection",rows),("primary",spec["primary_known_rows"]+spec["unknown_kept"]),
                          ("strict",spec["strict_known_rows"]+spec["unknown_kept"])):
        chosen=[tile for tile in tiles if tile.parent in members]
        scored=summarize(chosen,1000.,1e-10,plan["outward_world"])
        baseline[name]={"native_rows": sorted(members),"status":scored["status"],
                        "physical_before_only":scored["before"]}
    staged=actual_zero_geometry(original,healthy,plan,spec,locations,pieces,tiles)
    out=PRIVATE/"baseline"
    out.mkdir(parents=True,exist_ok=True)
    put(out/"BASELINE_001.json",{"status":"fixed_baseline_only","official_public_plan":plan_pin,
        "authorized_private_sources":historical,"before":old,"healthy_reference":ref,
        "unmarked_scope":spec,"primary_unknown_area_reasons":unknown_reasons,
        "tolerance_mm":0.105,"observed_same_state_reread_difference_mm":0.,
        "score_single_state_numeric_floor_mm":1e-10,"paired_sensitivity_mm":0.006,
        "own_reference_area_on_common_native_faces":baseline,"actual_zero_lineage_corroboration":staged,
        "known_candidate_treatment_admitted":False,"active_candidate_score":None,
        "elapsed_ns":perf_counter_ns()-began})


if __name__=="__main__":
    prepare()
