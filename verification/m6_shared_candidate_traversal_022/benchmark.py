"""First prove complete domain equivalence, then time paired unchanged B/C routes."""
import argparse
import ctypes
from ctypes import wintypes
from dataclasses import asdict, is_dataclass
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from experiment_plan import CYCLE,HERE,PRIVATE,WORKLOAD_ORDER,artifact,build_pressures,fresh,np,read,verify
from input_binding import load_inputs
from classification import NativeTriangles,PairClassifier,SharedExactCache,compare_classifications
from traversal import A,B,C,prepare,refit,bind_versions


ROUTES=dict(A=A,B=B,C=C)


def high_water():
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("faults",wintypes.DWORD)]+[
            (name,ctypes.c_size_t) for name in ("peak","current","quota_peak_paged","quota_paged",
                "quota_peak_nonpaged","quota_nonpaged","swap","peak_swap")]
    info=Counters()
    info.cb=ctypes.sizeof(info)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    ps=ctypes.WinDLL("psapi",use_last_error=True)
    ps.GetProcessMemoryInfo.argtypes=(wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD)
    if not ps.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(info),info.cb):
        raise OSError(ctypes.get_last_error(),"GetProcessMemoryInfo")
    return dict(peak_working_set_bytes=int(info.peak),working_set_bytes=int(info.current))


def tree_input(workload):
    return [(workload["groups"][d["left_group"]],workload["groups"][d["right_group"]])
            for d in workload["domains"]]


def scope(workload):
    full=sum(x.get("raw_declared_pair_count",x["full_declared_pair_count"]) for x in workload["domains"])
    stable=sum(x["stable_pair_count"] for x in workload["domains"])
    return dict(stable_pair_domain_size=stable,total_pair_domain_size=full,outside_unknown_count=full-stable)


def pressure_input(kind):
    params=read(PRIVATE/"PLAN.json")["synthetic"]["identities"][kind]
    with np.load(verify(params),allow_pickle=False) as raw:
        workload=build_pressures(kind)
        for key in raw.files:
            if not np.array_equal(raw[key],workload[key]):
                raise ValueError("synthetic_parameters_or_frozen_bits_changed")
            workload[key]=raw[key]
    return workload


def workload_for(name, prepared_inputs):
    if name in ("high_overlap","low_overlap"):
        return pressure_input(name)
    if name == "spot":
        data = prepared_inputs["spot"]
    else:
        pose = name.removeprefix("single_").removeprefix("zero_")
        data = prepared_inputs["finch"][pose]
    data = dict(data, condition_order=data["metadata"]["condition_order"])
    if name.startswith("single_"):
        return dict(data,vertices=data["vertices"][:2],condition_order=data["condition_order"][:2])
    if name.startswith("zero_"):
        return dict(data,vertices=data["vertices"][[0,0]],condition_order=("original","zero"))
    return data


def info(value):
    if is_dataclass(value):
        return asdict(value)
    if hasattr(value,"stats"):
        return info(value.stats)
    if hasattr(value,"telemetry"):
        return info(value.telemetry)
    if hasattr(value,"to_dict"):
        return value.to_dict()
    if isinstance(value,dict):
        return value
    raise ValueError("non_serializable_telemetry")


def classified(pairs,classifier,appendix=None):
    output={} if appendix is None else appendix
    for i,j in pairs:
        i,j=int(i),int(j)
        if i>=j:
            raise ValueError("unordered_unique_primitive_pair_required")
        row=classifier.classify(i,j)
        if row["classification"]!="empty":
            output[i,j]=row
        else:
            output.pop((i,j),None)
    return output


def serial_pairs(mapping):
    return [[list(key),row] for key,row in sorted(mapping.items())]


def fingerprint(mapping):
    return hashlib.sha256(json.dumps(serial_pairs(mapping),sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


def prepare_workload(name,case):
    t=time.perf_counter()
    V=case["vertices"]
    V.flags.writeable=False
    topology=prepare(V[0],case["faces"],allowed_domains=tree_input(case),leaf_size=8)
    native_id=hashlib.sha256(case["faces"].tobytes()+case["source_ids"].tobytes()+case["polygon_ids"].tobytes()).hexdigest()
    native=NativeTriangles(case["faces"],case["source_ids"],case["polygon_ids"],
        source_identity=CYCLE+"/"+name+"/"+native_id, predicate_context={"coordinates":"exact archived binary64 values in native local frame",
                                                            "adjacency":"shared original source IDs"})
    ready=time.perf_counter()
    cache=SharedExactCache()
    before_bounds=refit(topology,V[:1],full=True)
    before_pairs=A(topology,before_bounds).pairs[0]
    base=classified(before_pairs,PairClassifier(V[0],native,cache=cache,copy_geometry=False))
    baseline_time=time.perf_counter()-ready
    marked=time.perf_counter()
    versions=bind_versions(topology,V[1:])
    retained=[]
    for xyz in V[1:]:
        dv=np.any(xyz.view(np.uint64)!=V[0].view(np.uint64),axis=1)
        df=np.any(dv[case["faces"]],axis=1)
        retained.append({key:row for key,row in base.items() if not (df[key[0]] or df[key[1]])})
    return dict(tree=topology,native=native,base=base,base_cache=cache,scope=scope(case),versions=versions,
        retained=retained,marked_preparation_wall_s=time.perf_counter()-marked,
        prepared_tree_wall_s=ready-t,baseline_complete_wall_s=baseline_time,
        baseline_broad_pairs=len(before_pairs),preparation_memory=high_water())


def cache_copy(base):
    cl=SharedExactCache()
    cl.results.update(base.results)
    return cl

def trial(mode,case,setup):
    V=case["vertices"]
    t=time.perf_counter()
    cache=cache_copy(setup["base_cache"])
    bounds=refit(setup["tree"],setup["versions"],full=(mode=="A"))
    built=time.perf_counter()
    traversed=ROUTES[mode](setup["tree"],bounds)
    swept=time.perf_counter()
    crossed={}
    for idx,xyz in enumerate(V[1:]):
        classifier=PairClassifier(xyz,setup["native"],cache=cache,copy_geometry=False)
        starting=None if mode=="A" else setup["retained"][idx].copy()
        crossed[idx]=classified(traversed.pairs[idx],classifier,starting)
    done=time.perf_counter()
    return crossed,dict(mode=mode,wall_s=done-t,cache_and_refit_wall_s=built-t,
        traversal_wall_s=swept-built,classify_and_assemble_wall_s=done-swept,
        counts=info(traversed.telemetry),cache=cache.snapshot(),memory=high_water())


def ensure_gate(path):
    r=read(path)
    if not all(x["ABC_complete_known_maps_identical"] for x in r["workloads"].values()):
        raise ValueError("equivalence_gate_failed")
    if r["named_witness_matches_stable"]!=1003 or not r["verified_nonzero_spot"] or not r["zero_control"]:
        raise ValueError("correctness_controls_did_not_close")
    return r


def named_witness_gate(name, prepared, originals, current, independent):
    if name not in ("neutral","arms_up","reach_forward"):
        return None
    witness=prepared["witnesses"]
    pi=("neutral","arms_up","reach_forward").index(name)
    count=0
    for n in np.flatnonzero((witness["pose_index"]==pi)&witness["in_common_stable"]):
        proof=independent["records"][int(n)]
        i,j=sorted(int(x) for x in witness["stable_rows"][n])
        version=int(witness["condition_index"][n])-1
        before=originals.get((i,j),{"classification":"empty"})
        after=current[version].get((i,j))
        if (not after or before["classification"]!=proof["before"]["classification"]
                or after["classification"]!="transverse_crossing"
                or json.dumps(after["pair_native_keys"])!=json.dumps(proof["after"]["pair_native_keys"])
                or json.dumps(after["witness_exact_source_units"])!=json.dumps(proof["after"]["witness_exact_source_units"])):
            raise ValueError("actual_named_021_native_witness_differs")
        count+=1
    return count


def correctness(tag,prepared_inputs,load_s):
    output=PRIVATE/"correctness"/tag
    output.mkdir(parents=True,exist_ok=False)
    collected={}
    quality={}
    independent=read(PRIVATE/"inputs/NAMED_WITNESS_RECHECK.json")
    independent_count=sum(p["before"]["classification"] in ("empty","legal_shared_simplex") and
                          p["after"]["classification"]=="transverse_crossing" for p in independent["records"])
    if independent_count!=1010:
        raise ValueError("archived_1010_independent_witness_recheck_did_not_close")
    order=(*WORKLOAD_ORDER,"zero_neutral","spot")
    for name in order:
        data=workload_for(name,prepared_inputs)
        setup=prepare_workload(name,data)
        baseline=setup["base"]
        answers={}
        costs={}
        for route in "ABC":
            boards,measured=trial(route,data,setup)
            answers[route]=boards
            costs[route]=measured
        eq=answers["A"]==answers["B"]==answers["C"]
        summaries=[compare_classifications(baseline,row,**setup["scope"]) for row in answers["A"].values()]
        witnesses=named_witness_gate(name,prepared_inputs,baseline,answers["A"],independent)
        verdict={key:[summary[key] for summary in summaries] for key in ("verdict",) if key in summaries[0]}
        exact_fingerprints=[fingerprint(row) for row in answers["A"].values()]
        originals={str(k):serial_pairs(v) for k,v in answers["A"].items()}
        stamp=fresh(output/(name+".json"),dict(cycle_id=CYCLE,scope=setup["scope"],baseline=serial_pairs(baseline),preparation=dict(tree=setup["prepared_tree_wall_s"],
            baselines=setup["baseline_complete_wall_s"],dirty_mark_tables=setup["marked_preparation_wall_s"]),
            result=originals,summary=summaries,costs=costs,ABC_complete_known_maps_identical=eq,
            original_geometry_changes=[int(np.any(xyz!=data["vertices"][0],axis=1).sum()) for xyz in data["vertices"][1:]]))
        collected[name]=dict(ABC_complete_known_maps_identical=eq,scope=setup["scope"],
            frozen_condition_order=list(data["condition_order"]),exact_fingerprints=exact_fingerprints,
            correctness_receipt=stamp,verdict=verdict,independent_named_witness_matches=witnesses)
        if name in ("spot","zero_neutral"):
            quality[name]=(summaries,list(answers["A"].values()),baseline,collected[name])
        print(dict(workload=name,equal=eq,scope=setup["scope"],verdict=verdict),flush=True)
        if not eq:
            # Keep the first detailed mismatch without contaminating performance.
            for route in ("B","C"):
                if answers[route]!=answers["A"]:
                    fresh(output/(name+"_"+route+"_mismatch.json"),{str(k):serial_pairs(v) for k,v in answers[route].items()})
    spot_summaries,spot_maps,spot_base,ss=quality["spot"]
    nonzero=len(workload_for("spot",prepared_inputs)["vertices"])==2 and bool(
        np.any(workload_for("spot",prepared_inputs)["vertices"][0]!=workload_for("spot",prepared_inputs)["vertices"][1]))
    spot_no_extra=all(not row["extra_intersection"] and row["classification"]!="unknown"
                    for pairmap in [spot_base,*spot_maps] for row in pairmap.values())
    zero=quality["zero_neutral"]
    return fresh(output/"GATE.json",dict(cycle_id=CYCLE,workloads=collected,archive_input_load_wall_s=load_s,
        named_witness_archive_records=independent_count,
        named_witness_matches_stable=sum(x["independent_named_witness_matches"] or 0 for x in collected.values()),
        verified_nonzero_spot=bool(nonzero and spot_no_extra and ss["scope"]["outside_unknown_count"]==0),
        zero_control=bool(zero[1][0]==zero[2]),all_workloads_have_equal_complete_ABC=all(
            x["ABC_complete_known_maps_identical"] for x in collected.values())))


def benchmark(tag,prepared_inputs,load_s,gate_path,only=None,one_route=None):
    gate=ensure_gate(gate_path)
    plan=read(PRIVATE/"PLAN.json")
    output=PRIVATE/"timings"/tag
    output.mkdir(parents=True,exist_ok=False)
    done={}
    for name in ([only] if only else WORKLOAD_ORDER):
        data=workload_for(name,prepared_inputs)
        setup=prepare_workload(name,data)
        receipts=[]
        for rep,order in enumerate([[one_route]] if one_route else plan["order"][name]):
            for mode in order:
                results,measured=trial(mode,data,setup)
                actual=[fingerprint(rows) for rows in results.values()]
                if actual!=gate["workloads"][name]["exact_fingerprints"]:
                    raise ValueError("timed_results_do_not_match_earlier_gate")
                measured["paired_repeat"]=rep+1
                receipts.append(measured)
        positions=[]
        if not one_route:
            for ix in range(1,len(plan["order"][name])+1):
                group={row["mode"]:row["wall_s"] for row in receipts if row["paired_repeat"]==ix}
                positions.append(dict(repeat=ix,B_wall_s=group["B"],C_wall_s=group["C"],
                                      fraction_saving=(group["B"]-group["C"])/group["B"]))
        record=dict(cycle_id=CYCLE,workload=name,scope=setup["scope"],per_branch=receipts,paired=positions,
            baseline_complete_wall_s=setup["baseline_complete_wall_s"],tree_preparation_wall_s=setup["prepared_tree_wall_s"],
            marked_shared_preparation_wall_s=setup["marked_preparation_wall_s"],
            baseline_broad_pairs=setup["baseline_broad_pairs"],memory_before_trials=setup["preparation_memory"],
            memory_scope="Observed Windows process-lifetime high-water; per-route isolation only in separate memory replay.",
            identity_gate=artifact(gate_path),frozen_order=plan["order"][name],
            median_fraction_saving=statistics.median(x["fraction_saving"] for x in positions) if positions else None)
        done[name]=fresh(output/(name+".json"),record)
        print(dict(workload=name,median_fraction_saving=record["median_fraction_saving"],completed=len(receipts)),flush=True)
    fresh(output/"RECEIPT.json",dict(cycle_id=CYCLE,archive_input_load_wall_s=load_s,results=done))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("correctness","benchmark","memory"))
    parser.add_argument("attempt")
    parser.add_argument("--gate",type=Path)
    parser.add_argument("--only",choices=WORKLOAD_ORDER)
    parser.add_argument("--route",choices=("A","B","C"))
    cfg=parser.parse_args()
    freeze=read(PRIVATE/"EXECUTION_FREEZE.json")
    for ref in [freeze["inputs"],freeze["plan"],freeze["independent_archive_witnesses"],*freeze["code"]]:
        verify(ref)
    start=time.perf_counter()
    data=load_inputs()
    measured=time.perf_counter()-start
    if cfg.stage=="correctness":
        print(correctness(cfg.attempt,data,measured)["sha256"])
    else:
        benchmark(cfg.attempt,data,measured,cfg.gate.resolve(strict=True),cfg.only,cfg.route)


if __name__=="__main__":
    main()
