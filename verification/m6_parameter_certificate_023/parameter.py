"""Conditional phase-two freezing, equivalence, paired cost and memory harness.

Importing this module opens no workload. Real stages require an explicit caller
authorization and the frozen phase-one opportunity gate. Only synthetic() may
run without that authorization. No Blender, image, asset write or Git operation.
"""

import argparse
import copy
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import statistics
import sys
import time

for _thread_variable in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[_thread_variable]="1"
import numpy as np


HERE=Path(__file__).resolve().parent
PRIVATE=HERE/"private"
POSES=("arms_up","reach_forward")
NUMERATORS=(1,3,5,7)
DENOMINATOR=8
MODES=("B","P","I")
ORDERS={"arms_up":(("B","P","I"),("P","I","B"),("I","B","P")),
        "reach_forward":(("P","I","B"),("I","B","P"),("B","P","I"))}
GATE_STATUS="phase2_authorized_by_frozen_opportunity"


def public_spec():
    return dict(stage="023_conditional_parameter_v1",poses=list(POSES),
        endpoints=["original","smooth"],numerators=list(NUMERATORS),denominator=DENOMINATOR,
        actual_generation="float64 v0+(v1-v0)*(n/8), in that operation order",
        geometry_scope="offline analytic coordinates with original stable native source/polygon lineage; not Blender saves or real skin quality",
        validity="022 input_binding._valid_exact on every baseline and sampled triangle; no silent row removal; invalid sampled geometry stops phase two",
        interval_scope="whole-segment strict separation is not a claim that every intervening triangle is nondegenerate; sampled validity is checked separately",
        routes=list(MODES),order=ORDERS,repeats=3,
        policy="fresh parameter_policies.build_policy per trial; I reuses equivalent residual sample tables already paid for by segment setup; B untouched stage_common route; P/I select/proofs only after actual exact-cache miss; common exact baseline cache copied each invocation",
        accounting="policy construction+whole route+policy receipt collection are included in outer accounted wall; canonical comparison/serialization separately recorded",
        common_preparation="read/generate/freeze and tree/baseline/dirty preparation shared equally and listed once; no baseline/refit/BVH or exact-predicate rule changes",
        cache="no certificate or exact query cache carried across trials beyond the identical permitted baseline cache",
        memory="separate fresh-process one-mode replay available; process-lifetime Windows high-water, including common preparation",
        prefix_break_even="not measured by sealed endpoint scaffold; four-sample batch and four-way amortization only, no extrapolated crossover claim",
        authorization="explicit caller authorization plus exact phase-one frozen opportunity status required before opening actual phase-two input")


def _artifact(path):
    path=Path(path).resolve(strict=True); raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())


def _check(ref):
    actual=_artifact(ref["path"])
    if any(actual[k]!=ref[k] for k in ("bytes","sha256")): raise ValueError("phase_two_bound_identity_changed")
    return Path(actual["path"])


def _read(path): return json.loads(Path(path).read_bytes())


def _owned(path):
    path=Path(path).resolve()
    if not path.is_relative_to(PRIVATE.resolve()): raise ValueError("phase_two_outputs_must_belong_to_023_private")
    return path


def _fresh(path,value):
    path=_owned(path); path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf8",newline="\n") as stream:
        json.dump(value,stream,ensure_ascii=False,indent=2,allow_nan=False); stream.write("\n")
    return _artifact(path)


def _array_id(values):
    array=np.ascontiguousarray(values)
    return dict(shape=list(array.shape),dtype=str(array.dtype),bytes=array.nbytes,
                sha256=hashlib.sha256(array.tobytes()).hexdigest())


def _directory(attempt):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}",str(attempt)):
        raise ValueError("phase_two_attempt_requires_safe_frozen_label")
    return PRIVATE/"parameter"/str(attempt)


def _authorized(authorized,gate_path=None):
    if authorized is not True:
        raise RuntimeError("real_phase_two_requires_explicit_parent_authorization")
    path=Path(gate_path or PRIVATE/"preflight/GATE.json").resolve(strict=True)
    gate=_read(path)
    if gate.get("status")!=GATE_STATUS: raise ValueError("frozen_phase_one_opportunity_gate_did_not_authorize_phase_two")
    if not all(gate.get(key) is True for key in ("gate","equivalent","meaningful_fixed_opportunity")):
        raise ValueError("phase_one_gate_numerical_or_equivalence_conditions_failed")
    if not gate.get("code"): raise ValueError("phase_one_gate_does_not_pin_executed_proof_code")
    for ref in gate["code"]: _check(ref)
    for key in ("frozen_plan","capture"): _check(gate[key])
    if _artifact(PRIVATE/"ENDPOINT_PLAN.json")!=gate["frozen_plan"]:
        raise ValueError("phase_one_plan_differs_from_pinned_gate")
    sys.path.insert(0,str(HERE))
    import stage_common as common
    common.verified_plan()
    return common,_artifact(path)


def _make_case(scene,pose,validity_checker):
    """Pure-array construction; no correspondence, predicate or private score."""
    started,cpu=time.perf_counter(),time.process_time()
    if scene["vertices"].dtype!=np.float64 or scene["vertices"].ndim!=3:
        raise ValueError("frozen_native_endpoints_require_float64_versions")
    order=list(scene.get("condition_order",scene["metadata"]["condition_order"]))
    if order!=["original","historical","smooth"]:
        raise ValueError("original_to_smooth_endpoint_order_changed")
    ends=np.asarray(scene["vertices"][[0,2]],dtype=np.float64).copy()
    samples=np.asarray([ends[0]+(ends[1]-ends[0])*(n/DENOMINATOR) for n in NUMERATORS])
    vertices=np.concatenate((ends[:1],samples),axis=0)
    faces=np.asarray(scene["faces"])
    if faces.dtype!=np.int64 or faces.ndim!=2 or faces.shape[1]!=3: raise ValueError("unchanged_stable_native_triangles_required")
    valid=[]
    finite=bool(np.isfinite(vertices).all())
    for coords in vertices:
        row=validity_checker(coords,faces) if np.isfinite(coords).all() else np.zeros(len(faces),dtype=bool)
        if row.dtype!=bool or row.shape!=(len(faces),): raise ValueError("exact_triangle_validity_checker_shape_changed")
        valid.append(row)
    valid=np.asarray(valid,dtype=bool)
    changed=np.any(vertices.view(np.uint64)!=vertices[0].view(np.uint64),axis=2)
    dirty=np.any(changed[:,faces],axis=2)
    metadata=copy.deepcopy(scene["metadata"])
    metadata.update(condition_order=["original",*[f"t{n}_8" for n in NUMERATORS]],pose=pose,
        parameter_family="frozen original-to-smooth evaluated-coordinate affine segment",
        offline_not_native_saved_candidates=True,
        native_row_semantics="frozen original/reference source/polygon/vertex lineage; samples are not new native saved row identities")
    reference_rows=np.asarray(scene.get("reference_triangle_rows",np.arange(len(faces))),dtype=np.int64)
    endpoint_rows=np.asarray(scene.get("native_triangle_rows",np.repeat(reference_rows[None],3,axis=0)))[[0,2]]
    case=dict(vertices=vertices,segment_endpoints=ends,faces=faces.copy(),
        polygon_ids=np.asarray(scene["polygon_ids"]).copy(),source_ids=np.asarray(scene["source_ids"]).copy(),
        reference_triangle_rows=reference_rows.copy(),endpoint_native_triangle_rows=endpoint_rows.copy(),
        native_triangle_rows=np.repeat(reference_rows[None],5,axis=0),
        dirty_vertices=changed,dirty_faces=dirty,sampled_exact_valid=valid,
        sample_numerators=np.asarray(NUMERATORS,dtype=np.int64),sample_denominator=np.asarray(DENOMINATOR,dtype=np.int64),
        metadata=metadata,groups={key:np.asarray(value).copy() for key,value in scene["groups"].items()},
        domains=copy.deepcopy(scene["domains"]),condition_order=metadata["condition_order"])
    return case,dict(status="sampled_geometry_valid" if finite and valid.all() else "invalid_sampled_geometry_no_benchmark",
        finite=finite,all_sampled_triangles_exact_valid=bool(valid.all()),
        invalid_slots_by_sample=[np.flatnonzero(~row).tolist() for row in valid],
        whole_segment_nondegeneracy_asserted=False,
        coordinate_rounding_proof="belongs to P/I policy preparation; no lineage or rounding proof is assumed here",
        geometry_generation_and_exact_validity_wall_s=time.perf_counter()-started,
        geometry_generation_and_exact_validity_CPU_s=time.process_time()-cpu)


def freeze_parameter_cases(*,authorized=False,gate_path=None,attempt="v1"):
    common,gate_ref=_authorized(authorized,gate_path)
    directory=_directory(attempt)
    if directory.exists(): raise FileExistsError("preserve_existing_phase_two_freeze")
    code=[_artifact(HERE/name) for name in ("parameter.py","parameter_policies.py","stage_common.py","projection.py","policies.py")]
    endpoint_plan=common.verified_plan()
    plan=_fresh(directory/"PLAN.json",dict(status="phase_two_rules_frozen_before_array_load",
        specification=public_spec(),opportunity_gate=gate_ref,endpoint_plan=_artifact(PRIVATE/"ENDPOINT_PLAN.json"),
        old_inputs=endpoint_plan["old_inputs"],code=code,epoch=time.time(),caller_authorization_acknowledged=True,
        process_id=os.getpid(),environment=dict(python=sys.version,numpy=np.__version__),
        OS_cache_controlled=False,timing_mode="paired sequential same-process same frozen arrays, fresh policy and query caches per trial"))
    start,cpu=time.perf_counter(),time.process_time()
    inputs=common.load_inputs(verify_sources=True)
    load_wall=time.perf_counter()-start; load_cpu=time.process_time()-cpu
    from input_binding import _valid_exact
    records={}
    for pose in POSES:
        data=inputs["finch"][pose]
        case,validation=_make_case(data,pose,_valid_exact)
        arrays={key:value for key,value in case.items() if isinstance(value,np.ndarray)}
        arrays.update({"group__"+key:value for key,value in case["groups"].items()})
        path=directory/(pose+".npz"); saved=time.perf_counter(); saved_cpu=time.process_time()
        with path.open("xb") as stream: np.savez_compressed(stream,**arrays)
        records[pose]=dict(archive=_artifact(path),array_identities={k:_array_id(v) for k,v in arrays.items()},
            metadata=case["metadata"],domains=case["domains"],validation=validation,
            source_dataset=inputs["manifest"]["datasets"]["finch_"+pose],
            freeze_wall_s=time.perf_counter()-saved,freeze_CPU_s=time.process_time()-saved_cpu)
    valid=all(row["validation"]["status"]=="sampled_geometry_valid" for row in records.values())
    return _fresh(directory/"WORKLOAD_FREEZE.json",dict(cycle_id=common.CYCLE,
        status="parameter_workloads_frozen" if valid else "invalid_sampled_geometry_no_benchmark",
        plan=plan,opportunity_gate=gate_ref,workloads=records,
        source_load_and_identity_wall_s=load_wall,source_load_and_identity_CPU_s=load_cpu,
        actual_candidate_arrays_frozen_before_any_phase_two_proof=True,
        geometric_scope="the same 022 stable triangle/domain slots, with outside-unknown denominator retained; no rows removed",
        interval_scope="strict all-t separation may be proven; all-t triangle validity is not claimed",
        offline_sample_count_per_pose=4,Blender_processes=0))


def _load_frozen(attempt,authorized,gate_path=None):
    started=time.perf_counter(); cpu=time.process_time()
    common,gate_ref=_authorized(authorized,gate_path)
    directory=_directory(attempt); frozen_ref=_artifact(directory/"WORKLOAD_FREEZE.json"); frozen=_read(_check(frozen_ref))
    if frozen["status"]!="parameter_workloads_frozen": raise ValueError("invalid_sampled_geometry_stops_phase_two_without_shrinking")
    if frozen["opportunity_gate"]!=gate_ref: raise ValueError("opportunity_gate_changed_after_workload_freeze")
    plan=_read(_check(frozen["plan"]))
    if plan["specification"]!=json.loads(json.dumps(public_spec())): raise ValueError("phase_two_rules_changed")
    for ref in plan["code"]: _check(ref)
    cases={}; npz_started=time.perf_counter(); npz_cpu=time.process_time()
    for pose in POSES:
        record=frozen["workloads"][pose]
        with np.load(_check(record["archive"]),allow_pickle=False) as loaded:
            arrays={key:loaded[key] for key in loaded.files}
        if {key:_array_id(value) for key,value in arrays.items()}!=record["array_identities"]:
            raise ValueError("frozen_parameter_array_identity_changed")
        for value in arrays.values(): value.setflags(write=False)
        groups={key[7:]:value for key,value in arrays.items() if key.startswith("group__")}
        cases[pose]=dict(arrays,groups=groups,domains=record["domains"],metadata=record["metadata"],
            condition_order=record["metadata"]["condition_order"])
    load_cost=dict(frozen_npz_load_and_verify_wall_s=time.perf_counter()-npz_started,
        frozen_npz_load_and_verify_CPU_s=time.process_time()-npz_cpu,
        gate_code_plan_and_npz_load_wall_s=time.perf_counter()-started,
        gate_code_plan_and_npz_load_CPU_s=time.process_time()-cpu)
    return common,directory,frozen_ref,plan,cases,load_cost


def _import_policy_factory(needed=True):
    if not needed: return None,dict(wall_s=0.,CPU_s=0.,scope="B memory replay does not import unused proof policies")
    started,cpu=time.perf_counter(),time.process_time()
    from parameter_policies import build_policy
    return build_policy,dict(wall_s=time.perf_counter()-started,CPU_s=time.process_time()-cpu,
        scope="one common P/I code import before any timed trial; excluded from hot trials and separately charged to proof-route startup")


def _policy_trial(common,pose,case,setup,mode,policy_factory):
    started,cpu=time.perf_counter(),time.process_time()
    if mode=="B": policy=None; construction=0.; construction_cpu=0.
    else:
        mark,mark_cpu=time.perf_counter(),time.process_time()
        if policy_factory is None: raise ValueError("proof_policy_factory_not_preimported")
        policy=policy_factory(mode,case)
        construction=time.perf_counter()-mark; construction_cpu=time.process_time()-mark_cpu
    maps,metrics,_=common.route_trial("parameter_"+pose,case,setup,mode=mode,policy=policy,trace=False)
    report_start=time.perf_counter()
    policy_report=None if policy is None else policy.telemetry()
    report_wall=time.perf_counter()-report_start if policy is not None else 0.
    accounted=time.perf_counter()-started; accounted_cpu=time.process_time()-cpu
    verify_start=time.perf_counter(); prints=common.fingerprints(maps)
    verify_wall=time.perf_counter()-verify_start
    cache=metrics["cache"]
    return maps,dict(mode=mode,accounted_wall_s=accounted,accounted_CPU_s=accounted_cpu,
        policy_construction_wall_s=construction,policy_construction_CPU_s=construction_cpu,
        policy_report_wall_s=report_wall,route=metrics,policy=policy_report,
        exact_predicate_calls=int(cache["exact_predicate_calls"]),
        cache_hits=int(metrics.get("cache_hits",cache["hits"])),cache_misses=int(metrics.get("cache_misses",cache["misses"])),
        certified=int(metrics.get("certified",0)),fingerprints=prints,
        canonical_verification_wall_s=verify_wall,
        accounting_scope="accounted wall includes fresh policy, unmodified B or filtered P/I route, policy receipt; fingerprint verification separate",
        per_sample_actual_wall_unmeasured=True)


def correctness(*,authorized=False,gate_path=None,attempt="v1"):
    common,directory,frozen_ref,plan,cases,load_cost=_load_frozen(attempt,authorized,gate_path)
    policy_factory,policy_import=_import_policy_factory()
    output=directory/"correctness"; output.mkdir(parents=True,exist_ok=False)
    records={}; all_equal=True
    for pose,case in cases.items():
        ready=time.perf_counter(); setup=common.old.prepare_workload("parameter_"+pose,case); preparation=time.perf_counter()-ready
        reference,reference_cost=common.old.trial("A",case,setup)
        reference_fingerprints=common.fingerprints(reference)
        detailed=_fresh(output/(pose+"_reference.json"),dict(baseline=common.old.serial_pairs(setup["base"]),
            results={str(k):common.old.serial_pairs(value) for k,value in reference.items()},
            reference_cost=reference_cost,scope=setup["scope"],fingerprints=reference_fingerprints))
        costs={}; equal={}
        for mode in MODES:
            results,measured=_policy_trial(common,pose,case,setup,mode,policy_factory)
            equal[mode]=results==reference and measured["fingerprints"]==reference_fingerprints
            measured["stable_result_summaries"]=[common.old.compare_classifications(setup["base"],mapping,**setup["scope"]) for mapping in results.values()]
            costs[mode]=measured
            if not equal[mode]:
                _fresh(output/(pose+"_"+mode+"_first_mismatch.json"),
                    dict(result={str(k):common.old.serial_pairs(value) for k,value in results.items()}))
        all_equal=all_equal and all(equal.values())
        receipt=_fresh(output/(pose+".json"),dict(scope=setup["scope"],reference=detailed,
            expected_fingerprints=reference_fingerprints,complete_maps_equal=equal,route_costs=costs,
            common_prepare_wall_s=preparation,baseline_complete_wall_s=setup["baseline_complete_wall_s"],
            tree_prepare_wall_s=setup["prepared_tree_wall_s"],dirty_shared_prepare_wall_s=setup["marked_preparation_wall_s"]))
        records[pose]=dict(receipt=receipt,expected_fingerprints=reference_fingerprints,scope=setup["scope"],equal=equal)
    return _fresh(output/"GATE.json",dict(cycle_id=common.CYCLE,
        status="parameter_equivalence_passed" if all_equal else "parameter_equivalence_failed",
        workload_freeze=frozen_ref,plan=_artifact(directory/"PLAN.json"),workloads=records,
        input_loading=load_cost,shared_policy_code_import=policy_import,
        all_A_B_P_I_complete_stable_maps_equal=all_equal,process_id=os.getpid(),
        no_private_correctness_answers_used=True,no_BVH_or_predicate_change=True))


def _correctness_gate(directory,frozen_ref):
    ref=_artifact(directory/"correctness/GATE.json"); gate=_read(_check(ref))
    if (gate["status"]!="parameter_equivalence_passed" or not gate["all_A_B_P_I_complete_stable_maps_equal"]
            or gate["workload_freeze"]!=frozen_ref): raise ValueError("parameter_equivalence_gate_failed_or_changed")
    return ref,gate


def _paired(rows):
    grouped={row["mode"]:row for row in rows}; b,p,i=(grouped[name] for name in MODES)
    wb,wp,wi=(r["accounted_wall_s"] for r in (b,p,i))
    return dict(B_wall_s=wb,P_wall_s=wp,I_wall_s=wi,
        P_vs_B_fraction_saving=(wb-wp)/wb,I_vs_P_fraction_saving=(wp-wi)/wp,
        I_vs_B_fraction_saving=(wb-wi)/wb,
        B_exact=b["exact_predicate_calls"],P_exact=p["exact_predicate_calls"],I_exact=i["exact_predicate_calls"],
        I_extra_exact_calls_saved_vs_P=p["exact_predicate_calls"]-i["exact_predicate_calls"],
        P_four_sample_average_s=wp/4,I_four_sample_average_s=wi/4,
        break_even_observed_at_batch_size_four=wi<wp,actual_prefix_crossing=None,
        prefix_status="unmeasured; sealed common scaffold has no per-sample timing; no extrapolated crossover")


def benchmark(*,authorized=False,gate_path=None,attempt="v1"):
    common,directory,frozen_ref,plan,cases,load_cost=_load_frozen(attempt,authorized,gate_path)
    policy_factory,policy_import=_import_policy_factory()
    identity_gate,gate=_correctness_gate(directory,frozen_ref)
    output=directory/"timings"; output.mkdir(parents=True,exist_ok=False)
    receipts={}
    for pose,case in cases.items():
        ready=time.perf_counter(); setup=common.old.prepare_workload("parameter_"+pose,case); prepared=time.perf_counter()-ready
        rows=[]; comparisons=[]
        for repeat,order in enumerate(ORDERS[pose],1):
            pair=[]
            for mode in order:
                _,measured=_policy_trial(common,pose,case,setup,mode,policy_factory)
                if measured["fingerprints"]!=gate["workloads"][pose]["expected_fingerprints"]:
                    _fresh(output/(pose+"_mismatch.json"),measured)
                    raise ValueError("timed_parameter_result_changed_from_frozen_A_reference")
                measured["paired_repeat"]=repeat; pair.append(measured); rows.append(measured)
            comparisons.append(dict(repeat=repeat,**_paired(pair)))
        median=statistics.median(row["I_vs_P_fraction_saving"] for row in comparisons)
        receipt=_fresh(output/(pose+".json"),dict(cycle_id=common.CYCLE,pose=pose,scope=setup["scope"],
            workload_freeze=frozen_ref,identity_gate=identity_gate,route_trials=rows,paired=comparisons,
            order=ORDERS[pose],common_prepare_wall_s=prepared,baseline_complete_wall_s=setup["baseline_complete_wall_s"],
            tree_prepare_wall_s=setup["prepared_tree_wall_s"],dirty_shared_prepare_wall_s=setup["marked_preparation_wall_s"],
            median_I_vs_P_fraction_saving=median,
            every_repeat_I_faster_than_P=all(row["I_vs_P_fraction_saving"]>0 for row in comparisons),
            prefix_break_even_measured=False,query_count=4,
            peak_scope="process-lifetime Windows high-water; this stage does not compute A reference or load full reference maps",
            correctness_same_process=gate["process_id"]==os.getpid()))
        receipts[pose]=receipt
    return _fresh(output/"RECEIPT.json",dict(cycle_id=common.CYCLE,status="parameter_timing_completed",
        workload_freeze=frozen_ref,identity_gate=identity_gate,workloads=receipts,process_id=os.getpid(),
        input_loading=load_cost,shared_policy_code_import=policy_import,
        actual_prefix_crossing="unmeasured",scope="four-sample analytical coordinate study; no real Blender candidate performance claim"))


def memory(mode,*,pose=None,authorized=False,gate_path=None,attempt="v1"):
    if mode not in MODES or (pose is not None and pose not in POSES): raise ValueError("fixed_mode_and_pose_required")
    common,directory,frozen_ref,plan,cases,load_cost=_load_frozen(attempt,authorized,gate_path)
    policy_factory,policy_import=_import_policy_factory(mode!="B")
    identity_gate,gate=_correctness_gate(directory,frozen_ref)
    output=directory/"memory"/(mode+"_"+(pose or "both")); output.mkdir(parents=True,exist_ok=False)
    rows={}
    for name in ([pose] if pose else POSES):
        case=cases[name]; prep=time.perf_counter(); setup=common.old.prepare_workload("parameter_"+name,case)
        prep=time.perf_counter()-prep
        _,metrics=_policy_trial(common,name,case,setup,mode,policy_factory)
        if metrics["fingerprints"]!=gate["workloads"][name]["expected_fingerprints"]:
            raise ValueError("memory_replay_result_changed_from_frozen_A_reference")
        rows[name]=dict(common_prepare_wall_s=prep,trial=metrics,memory=common.old.high_water())
    return _fresh(output/"RECEIPT.json",dict(mode=mode,workloads=rows,process_id=os.getpid(),
        workload_freeze=frozen_ref,identity_gate=identity_gate,
        input_loading=load_cost,shared_policy_code_import=policy_import,
        scope="one route per fresh process; process-lifetime peak includes input loading/shared baseline preparation and the route; two-pose mode retains first-pose high-water",
        freshness_is_controller_responsibility=True,no_reference_A_run_in_this_stage=True))


def synthetic():
    """Small array/manifest arithmetic only; never imports the real scaffold."""
    from fractions import Fraction as Q
    def valid(V,F):
        out=[]
        for face in F:
            p=[[Q(float(c)) for c in V[i]] for i in face]
            u=[p[1][k]-p[0][k] for k in range(3)]; v=[p[2][k]-p[0][k] for k in range(3)]
            out.append(bool(u[1]*v[2]-u[2]*v[1] or u[2]*v[0]-u[0]*v[2] or u[0]*v[1]-u[1]*v[0]))
        return np.asarray(out,dtype=bool)
    V=np.asarray([[0,0,0],[1,0,0],[0,1,0],[2,0,0],[3,0,0],[2,1,0]],dtype=np.float64)
    vertices=np.repeat(V[None],3,axis=0); vertices[2,:,2]+=np.arange(6)/32
    scene=dict(vertices=vertices,faces=np.asarray([[0,1,2],[3,4,5]],dtype=np.int64),
        polygon_ids=np.asarray([4,8]),source_ids=np.arange(6),groups={"a":np.asarray([0]),"b":np.asarray([1])},
        domains=[dict(name="a_b",left_group="a",right_group="b",stable_pair_count=1,full_declared_pair_count=1)],
        metadata=dict(condition_order=["original","historical","smooth"],pose="synthetic"))
    case,validation=_make_case(scene,"synthetic",valid)
    exact=all(Q(float(case["vertices"][k+1,i,j]))==Q(float(V[i,j]))+(Q(float(vertices[2,i,j]))-Q(float(V[i,j])))*Q(n,8)
              for k,n in enumerate(NUMERATORS) for i in range(6) for j in range(3))
    bad=copy.deepcopy(scene); bad["vertices"][2]=V.copy()
    # At t=1/8 the following endpoint makes first-triangle vertex 2 equal vertex 1.
    bad["vertices"][2,2]=8*V[1]-7*V[2]
    _,bad_valid=_make_case(bad,"synthetic",valid)
    rows=[dict(mode=m,accounted_wall_s=t,exact_predicate_calls=c) for m,t,c in (("B",3.,30),("P",2.,20),("I",2.5,10))]
    paired=_paired(rows)
    checks=dict(five_actual_versions=case["vertices"].shape==(5,6,3),
        endpoints_retained_exact=np.array_equal(case["segment_endpoints"],vertices[[0,2]]),
        actual_dyadic_samples_exact_on_fixture=exact,
        baseline_and_samples_valid=validation["all_sampled_triangles_exact_valid"],
        original_stable_slots_not_shrunk=case["faces"].shape==scene["faces"].shape,
        invalid_sample_preserved_and_blocks=bad_valid["status"]=="invalid_sampled_geometry_no_benchmark",
        negative_four_sample_result_not_extrapolated=not paired["break_even_observed_at_batch_size_four"] and paired["actual_prefix_crossing"] is None,
        fixed_three_counterbalanced_orders=all(sorted(order)==sorted(MODES) for orders in ORDERS.values() for order in orders),
        real_work_guard=False)
    try: _authorized(False)
    except RuntimeError: checks["real_work_guard"]=True
    return dict(status="pass" if all(checks.values()) else "fail",checks=checks,
        fixture="two synthetic triangles and exact dyadic endpoint/sample arithmetic only",real_phase_two_executed=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("synthetic","freeze","correctness","benchmark","memory"))
    parser.add_argument("--attempt",default="v1"); parser.add_argument("--gate",type=Path)
    parser.add_argument("--authorized-phase-two",action="store_true")
    parser.add_argument("--mode",choices=MODES); parser.add_argument("--pose",choices=POSES)
    args=parser.parse_args()
    if args.stage=="synthetic": result=synthetic()
    else:
        options=dict(authorized=args.authorized_phase_two,gate_path=args.gate,attempt=args.attempt)
        if args.stage=="memory":
            if args.mode is None: parser.error("memory requires --mode")
            result=memory(args.mode,pose=args.pose,**options)
        else: result={"freeze":freeze_parameter_cases,"correctness":correctness,"benchmark":benchmark}[args.stage](**options)
    print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__": main()
