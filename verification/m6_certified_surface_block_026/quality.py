"""Independent controls and actual A/R/P correctness before any scored timing."""
from fractions import Fraction as F
from pathlib import Path
import dataclasses
import math
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from runner import HERE,PRIVATE,CYCLE,ANCHORS,TAU,artifact,bound_inputs,fresh,json_lines,read,read_source,run_one,verify,verify_runtime
from coverage import build_certificate,self_test as coverage_test
from engine import Engine
import oracle


def bounded_record(row):
    return dict(status=row["status"],reason=row.get("reason"),path=row.get("path"),work=row["work"],
        witness=row.get("witness"),elapsed_s=row.get("wall_s"))


def validate_witness(left,right,tau,result,translation):
    if result["status"]!="BELOW":
        return result.get("witness") is None
    row=result["witness"]
    indices=(int(row["left_input_row"]),int(row["right_input_row"]))
    original_rows=([left.get("native_rows",range(len(left["faces"])))[indices[0]],
                    right.get("native_rows",range(len(right["faces"])))[indices[1]]])
    if original_rows!=[row["left_native_row"],row["right_native_row"]]:
        return False
    triangles=[]
    for idx,(side, face) in enumerate(zip((left,right),indices,strict=True)):
        offset=(0,0,0) if idx==0 else translation
        tri=tuple(tuple(oracle.q(x)+d for x,d in zip(side["vertices_world"][i],offset,strict=True))
            for i in side["faces"][face])
        triangles.append(oracle.hull(tri))
    points=tuple(tuple(map(oracle.q,p)) for p in row["points_world"])
    squared=oracle.square(*points)
    return (row["strictly_below_threshold"] and squared==oracle.q(row["squared_distance_world"]) and squared<tau**2
        and all(oracle.point_hull(p,tri)[0]==0 for p,tri in zip(points,triangles,strict=True)))


def as_source(points,faces,key,generation="fixture",native_rows=None):
    out=dict(vertices_world=points,faces=faces,source_key=key,generation=generation)
    if native_rows is not None:
        out["native_rows"]=native_rows
    return out


def trial_modes(kernel,left,right,tau,translation=(0,0,0),factory=build_certificate):
    engine=Engine(kernel,coverage_factory=factory)
    surfaces=engine.prepare_sources([left,right],frame_dyadics=translation)
    detail={}
    for arm in "ARP":
        result,_,_,_=run_one(engine,kernel,*surfaces,tau,arm,translation)
        if not validate_witness(left,right,tau,result,translation):
            raise ValueError("control native witness failed")
        detail[arm]=bounded_record(result)
    return engine,surfaces,detail


def make_synth():
    zero=F(0)
    unit=[(0,0,0),(4,0,0),(0,4,0)]
    strip=[(0,0,0),(16,16,0),(16,F(127,8),0)]
    higher=[(0,1,0),(16,17,0),(16,F(135,8),0)]
    sharp=[(1,2,0),(F(9,8),F(17,8),0),(1,F(17,8),0)]
    low=as_source(strip,[(0,1,2)]*32,"long-thin-left")
    high=as_source(higher,[(0,1,2)]*32,"long-thin-right")
    protrusion=as_source(strip+sharp,[(0,1,2)]*31+[(3,4,5)],"spike",native_rows=list(range(32)))
    degenerate=as_source([(0,0,0),(1,0,0),(2,0,0)],[(0,1,2)]*2,"closed-lower-rank",native_rows=[17,17])
    point=as_source([(F(1,2),0,0)],[(0,0,0)],"point")
    first=as_source(unit,[(0,1,2)],"eq-first")
    second=as_source(unit,[(0,1,2)],"eq-second")
    equal=F(1,2)
    lower=F.from_float(math.nextafter(.5,0.))
    upper=F.from_float(math.nextafter(.5,math.inf))
    return dict(thin=(low,high,equal,(zero,zero,zero),"PASS"),
        spike=(protrusion,high,equal,(zero,zero,zero),"BELOW"),
        equal=(first,second,equal,(zero,zero,equal),"PASS"),
        ulp_below=(first,second,equal,(zero,zero,lower),"BELOW"),
        ulp_above=(first,second,equal,(zero,zero,upper),"PASS"),
        intersection=(first,second,equal,(zero,zero,zero),"BELOW"),
        degenerate_repeated_source_ids=(degenerate,point,equal,(zero,zero,zero),"BELOW"))


def controls():
    target=PRIVATE/"controls"
    target.mkdir(exist_ok=False)
    start=time.perf_counter()
    k=verify_runtime()
    coverage=coverage_test()
    independent=oracle.self_test()
    outcomes={}
    qualified=True
    for name,(left,right,tau,translation,expect) in make_synth().items():
        moved=[tuple(oracle.q(x)+delta for x,delta in zip(row,translation,strict=True)) for row in right["vertices_world"]]
        truth=oracle.exhaustive_threshold(left["vertices_world"],left["faces"],moved,right["faces"],tau)
        if truth["status"].upper()!=expect:
            raise ValueError("registered synthetic analytic expectation differs")
        engine,surfaces,routes=trial_modes(k,left,right,tau,translation)
        if any(row["status"]!=expect for row in routes.values()):
            qualified=False
        row=dict(expected=expect,independent=truth,routes=routes)
        if name=="thin":
            p=routes["P"]["work"]
            if p.get("coverage_pruned_node_pairs",0)<1 or p["narrow_phase_pairs"]>=routes["A"]["work"]["narrow_phase_pairs"]:
                qualified=False
            # Force one independent option to fail certification: the whole
            # other block, rather than its representative, must still count.
            def one_declines(*args,**kwargs):
                if args[1][0][1]>0:
                    raise ValueError("registered_one_side_uncertifiable")
                return build_certificate(*args,**kwargs)
            # The common integer origin for this fixture has y=0.
            _,_,fallback=trial_modes(k,left,right,tau,translation,one_declines)
            row["one_sided_native_full_block"]=fallback
            if fallback["P"]["status"]!="PASS" or fallback["P"]["work"].get("certificate_refusals",0)!=1:
                qualified=False
            # Invalidate an existing certificate without changing geometric
            # truth; old generation evidence must be discarded and rebuilt.
            surface=surfaces[0]
            block_number,cert=next(iter(surface.certificates.items()))
            surface.certificates[block_number]=dataclasses.replace(cert,generation="deliberate_stale_revision")
            invalidated,_,_,_=run_one(engine,k,*surfaces,tau,"P",translation)
            row["stale_certificate"]=bounded_record(invalidated)
            if invalidated["status"]!="PASS" or invalidated["work"].get("certificate_invalidations",0)!=1:
                qualified=False
        if name=="spike" and routes["P"]["work"].get("exact_fallback_block_pairs",0)<1:
            qualified=False
        outcomes[name]=row
    manifest,_=bound_inputs()
    from inputs import load_arrays
    arrays=load_arrays(manifest)
    source,cube,cold=read_source(manifest)
    applications={}
    import numpy as np
    for item in manifest["controls"]:
        label=item["id"]
        rows=arrays[item["source_rows_array"]]
        base_faces=source["faces"][rows]
        ordered=np.unique(base_faces)
        face_indices=np.searchsorted(ordered,base_faces)
        local=as_source(source["vertices_world"][ordered],face_indices,source["source_key"]+"/"+label,
            source["generation"],native_rows=rows)
        tau=F(item["threshold_numerator"],item["threshold_denominator"])
        _,_,routes=trial_modes(k,local,cube,tau)
        historical=item["historical_independent_reference"]
        expected="PASS" if historical["at_least_0_892_m"] else "BELOW"
        matched=all(result["status"]==expected for result in routes.values())
        qualified &= matched
        applications[label]=dict(routed=routes,expected=expected,matched=matched,
            native_face_rows=list(map(int,rows)),historical=historical,threshold=str(tau))
    print(fresh(target/"CONTROLS.json",dict(cycle_id=CYCLE,qualified=qualified,coverage_test=coverage,
        independent_self_test=independent,synthetic=outcomes,application=applications,source_decode=cold,
        wall_s=time.perf_counter()-start)),flush=True)
    return 0 if qualified else 2


def answer_gate(tag):
    target=PRIVATE/tag
    process=read(target/"RUN.json")
    if not process["all_frozen_rounds_ran"]:
        raise ValueError("main correctness batch did not reach all cells")
    phases={}
    manifest,positions=bound_inputs()
    source,_,_=read_source(manifest)
    actual={}
    for arm in "ARP":
        worker=read(target/("01_"+arm)/"WORKER.json")
        rows=json_lines(verify(worker["answer_file"]))
        if [x["index"] for x in rows]!=list(range(64)) or any(
                tuple(map(F,x["translation"]))!=position for x,position in zip(rows,positions,strict=True)):
            raise ValueError("actual response moved outside frozen workload")
        states=[]; witness_checks=[]
        for item in rows:
            answer=item["answer"]
            states.append(answer["status"])
            witness_checks.append(validate_witness(source,source,TAU,answer,positions[item["index"]]))
        actual[arm]=dict(states=states,witness_valid=witness_checks,
            valid_below_count=sum(row=="BELOW" and v for row,v in zip(states,witness_checks,strict=True)))
    independent=read(PRIVATE/"oracle/RESULT.json")
    comparison=independent_statuses(independent)
    independent_equal=all(actual["A"]["states"][i]==comparison[i] for i in ANCHORS)
    identical=actual["A"]["states"]==actual["R"]["states"]==actual["P"]["states"]
    proven=all(all(item["witness_valid"]) for item in actual.values())
    coverage=verify_built_coverage(target/"01_P")
    ctrl=read(PRIVATE/"controls/CONTROLS.json")
    qualified=identical and proven and independent_equal and coverage["qualified"] and ctrl["qualified"]
    result=dict(cycle_id=CYCLE,quality_gate_passed=qualified,execution_freeze=artifact(PRIVATE/"EXECUTION_FREEZE.json"),
        main_correctness=artifact(target/"RUN.json"),states_and_witnesses=actual,independent_six_status=comparison,
        same_actual_64_statuses=identical,independent_six_agree=independent_equal,all_returned_native_strict_witnesses_valid=proven,
        coverage=coverage,controls=artifact(PRIVATE/"controls/CONTROLS.json"),
        independent=artifact(PRIVATE/"oracle/RESULT.json"))
    print(fresh(PRIVATE/"QUALITY_GATE.json",result),flush=True)
    return 0 if qualified else 2





def independent_statuses(book):
    compared={}
    for idx in ANCHORS:
        paper=read(verify(book["refs"]["main"][str(idx)]))
        compared[idx]=paper["status"].upper()
    return compared


def verify_built_coverage(folder):
    partition=read(folder/"PARTITION.json")
    integer=read(folder/"INTEGER_GEOMETRY.json")
    raw=read(folder/"COVERAGE_CERTIFICATES.json")
    manifest,positions=bound_inputs()
    world,_,_=read_source(manifest)
    v=integer["vertices"]
    faces=integer["faces"]
    blocks=partition["block_rows"]
    if faces!=world["faces"].tolist() or integer["native_rows"]!=list(range(len(faces))):
        raise ValueError("coverage frame changed frozen raw face order or original IDs")
    scope=oracle.CoverageSource(v,faces,source_key=partition["certification_key"],
        generation=partition["generation"],native_rows=integer["native_rows"],world_vertices=world["vertices_world"],
        origin=tuple(map(F,partition["origin"])),factor=partition["factor"])
    checked=oracle.verify_partition(len(faces),blocks)
    matches=checked["qualified"] and all(1<=len(b)<=32 for b in blocks)
    cert_valid=True
    for key,certificate in raw["certificates"].items():
        proof=oracle.verify_coverage_block(scope,certificate,expected_block_rows=blocks[int(key)])
        cert_valid &= proof["qualified"]
    per_pose=[]
    proofs_valid=True
    answers=json_lines(folder/"ANSWERS.jsonl")
    for item in answers:
        idx=item["index"]
        offset=tuple(d*partition["factor"] for d in positions[idx])
        examined=0
        note=[]
        actual=item["answer"]
        for proof in actual.get("coverage_proofs",[]):
            lp,rp=map(int,(proof["left_block"],proof["right_block"]))
            both=[(lp,"left"),(rp,"right")]
            radii=[]
            candidate_rows=[]
            for key,end in both:
                if proof[end+"_certificate_key"]!=partition["certification_key"] or proof[end+"_rows"]!=blocks[key]:
                    raise ValueError("block proof native association disagrees")
                radius=proof[end+"_radius_units"]
                row=proof[end+"_representative_row"]
                if radius is None:
                    if proof["unproxied_"+end+"_rows"]!=blocks[key] or row not in blocks[key]:
                        raise ValueError("unproxied side was sampled")
                    candidate_rows.append(blocks[key])
                else:
                    serial=raw["certificates"][str(key)]
                    if serial["representative_row"]!=row or serial["radius_units"]!=radius:
                        raise ValueError("certificate proof radius differs from the bound original block")
                    candidate_rows.append([row])
                radii.append(radius or 0)
            result=None
            for i in candidate_rows[0]:
                left=tuple(tuple(v[k]) for k in faces[i])
                for j in candidate_rows[1]:
                    right=tuple(tuple(F(x)+d for x,d in zip(v[k],offset,strict=True)) for k in faces[j])
                    value=oracle.triangle_distance(left,right)[0]
                    result=value if result is None else min(result,value)
                    examined+=1
            required=(TAU*partition["factor"]+sum(radii))**2
            correct=(result==F(proof["exact_minimum_representative_squared_units"])
                and required==F(proof["required_squared_units"]) and result>=required
                and 0<proof["covered_native_pairs"]<=len(blocks[lp])*len(blocks[rp]))
            note.append(correct)
        work=actual.get("work",{})
        if len(note)!=work.get("coverage_pruned_node_pairs",0):
            raise ValueError("unrecorded block-pair exclusion")
        all_ok=all(note)
        proofs_valid &= all_ok
        per_pose.append(dict(index=idx,proofs=len(note),independent_native_distance_evaluations=examined,qualified=all_ok))
    return dict(qualified=bool(matches and cert_valid and proofs_valid),partition=checked,
        exact_world_integer_frame_binding=scope.world_frame_verified,block_certificates=len(raw["certificates"]),
        certificate_refusals=len(raw["refusals"]),all_block_certificates_verified=bool(cert_valid),
        all_exclusion_distances_verified=bool(proofs_valid),accepted_pair_proofs=per_pose,
        source=artifact(folder/"INTEGER_GEOMETRY.json"),certificates=artifact(folder/"COVERAGE_CERTIFICATES.json"))


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("controls","answer-gate"))
    parser.add_argument("--tag",default="correctness")
    options=parser.parse_args()
    raise SystemExit(controls() if options.mode=="controls" else answer_gate(options.tag))


if __name__=="__main__":
    main()
