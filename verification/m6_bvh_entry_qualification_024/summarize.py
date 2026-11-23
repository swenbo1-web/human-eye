"""Join actual paired receipts and isolated diagnostic evidence without changing them."""
from pathlib import Path
import statistics
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from entry import PRIVATE,HERE,CYCLE,WARM,COLD,artifact,fresh,read,verify


VOLATILE={"instance_id","capture_state","document_epoch","source_binding_sha256","binding_sha256","runtime_source_sha256"}


def normalize(value):
    if isinstance(value,dict):
        return {key:normalize(v) for key,v in value.items() if key not in VOLATILE}
    if isinstance(value,list):
        return [normalize(v) for v in value]
    return value


def semantics(row):
    body=read(verify(row["receipt"]))["body"]
    task=body.get("task_result",{})
    binding=body.get("binding",{})
    return normalize(dict(fact=row["fact"],published_status=body.get("status"),
        measurement_scope=task.get("measurement_scope"),reference=task.get("reference"),
        maps=task.get("source_mapping"),whole_objects=binding.get("objects")))


def paired(rows,orders,time_key):
    packs=[]
    for rep,order in enumerate(orders,1):
        cells=[row for row in rows if row["repeat"]==rep]
        if len(cells)!=3 or any(row["order"]!=order for row in cells) or "".join(r["arm"] for r in cells)!=order:
            raise ValueError("missing or drifted paired order")
        sec={row["arm"]:row.get(time_key) if row["valid"] else None for row in cells}
        def difference(first,second):
            return (sec[first]-sec[second])/sec[first] if all(sec[key] is not None for key in (first,second)) else None
        packs.append(dict(repeat=rep,order=order,seconds=sec,O_vs_A=difference("A","O"),T_vs_O=difference("O","T"),T_vs_A=difference("A","T")))
    return packs


def median(values):
    numbers=[value for value in values if value is not None]
    return statistics.median(numbers) if numbers else None


def profile(row):
    raw=read(verify(row["receipt"]))
    kernels=[record for envelope in raw["kernel"] for record in envelope["rows"]]
    observations=[event["trace"] for event in raw["trace"]]
    if len(kernels)!=1:
        raise ValueError("each recorded diagnostic case must execute one kernel")
    kernel=kernels[0]
    phases=kernel["phases"]
    grouped={}
    for trace in observations:
        for span in trace["spans"]:
            name=span["name"]
            grouped[name]=grouped.get(name,0)+span["duration_ns"]
    return dict(kernel_path=kernel["path"],kernel_wall_s=kernel["wall_ns"]/1e9,kernel_CPU_s=kernel["CPU_ns"]/1e9,
        phases_s={name:p["duration_ns"]/1e9 for name,p in phases.items()},
        queue_exclusive_s=(phases["queue"]["duration_ns"]-phases.get("exact_triangle",{}).get("duration_ns",0))/1e9
            if "queue" in phases else None,service_trace_s={name:duration/1e9 for name,duration in grouped.items()},
        work=kernel["work"],request=row["receipt"])


def records(stage,scene):
    file=PRIVATE/stage/scene/"SCENE.json"
    row=read(file)
    if row.get("error"):
        raise ValueError("scene stage has retained error "+str(file))
    return row


def check_sources(stage_plan):
    plan=read(stage_plan)
    for ref in plan["source"]:
        verify(ref)
    return artifact(stage_plan)


def arm_summary(rows):
    info={}
    for arm in "AOT":
        cells=[row for row in rows if row["arm"]==arm and row["valid"]]
        work=[row["work"] for row in cells if row.get("work")]
        info[arm]=dict(valid=len(cells),paths=[row["path"] for row in cells],
            median_client_s=median([row.get("request_wall_s") for row in cells]),
            median_entry_s=median([row.get("entry_wall_s") for row in cells]),
            median_host_plus_client_cold_s=median([row.get("host_and_client_cold_wall_s") for row in cells]),
            median_product_cpu_s=median([row["product_process"]["process_CPU_delta_s"] for row in cells]),
            median_cold_product_total_cpu_s=median([row["product_process"]["process_CPU_since_start_s"] for row in cells]),
            median_host_cpu_s=median([row.get("Blender_process_cpu_delta_s") for row in cells]),
            median_client_decode_s=median([row["product_process"]["client_decode_ns"]/1e9 for row in cells]),
            peak_product_working_set_bytes=max((row["product_process"]["peak_working_set_bytes"] or 0 for row in cells),default=0),
            peak_host_working_set_bytes=max((row.get("Blender_process_peak_working_set_bytes") or 0 for row in cells),default=0),
            narrow_calls=[row["narrow_phase_pairs"] for row in work],node_pair_visits=[row["node_pair_visits"] for row in work])
    return info


def main():
    manifest=PRIVATE/"inputs/INPUTS.json"
    actual={}; failures=[]
    sources={}
    scene_costs={}
    for stage in ("diagnostic","warm","cold"):
        sources[stage]=check_sources(PRIVATE/stage/"PLAN.json") if stage!="diagnostic" else artifact(PRIVATE/stage/"PLAN.json")
    for scene in read(manifest)["scenes"]:
        name=scene["id"]
        stages={stage:records(stage,name) for stage in sources}
        scene_costs[name]={stage:dict(wall_s=value["wall_s"],fixture_setup_s=value["exclusive_Blender_start_wall_s"],
            closed=value.get("Blender_close",value.get("initial_Blender_readback_close")),
            reopen=value["Blender_reopen"]) for stage,value in stages.items()}
        for case in scene["cases"]:
            key=case["id"]
            diag=[r for r in stages["diagnostic"]["results"] if r["case"]==key]
            warm=[r for r in stages["warm"]["results"] if r["case"]==key and r["kind"]=="warm"]
            natural=[r for r in stages["warm"]["results"] if r["case"]==key and r["kind"]=="natural_repeat"]
            cold=[r for r in stages["cold"]["results"] if r["case"]==key]
            if len(diag)!=3 or len(natural)!=3:
                raise ValueError("unexpected diagnostic or natural repeat count")
            reference=semantics(diag[0]); quality={}
            for group,rows in (("diagnostic",diag),("warm",warm),("natural_repeat",natural),("cold",cold)):
                quality[group]=[r["valid"] and semantics(r)==reference for r in rows]
                failures.extend(dict(case=key,phase=group,cell=r) for i,r in enumerate(rows) if not quality[group][i])
            frozen_names=list(case["pair"])
            if case["query"]["mode"]=="task":
                if [obj["name"] for obj in reference["whole_objects"]]!=frozen_names:
                    raise ValueError("whole-object publication wrong order")
                objects={obj["name"]:obj["object_id"] for obj in scene["objects"]}
                for obj in reference["whole_objects"]:
                    if obj["object_id"]!=objects[obj["name"]]:
                        raise ValueError("published object identity differs from archived source")
            if key=="rail_box":
                witness=reference["maps"]["nearest_witness"]
                if (witness["a"]["source_triangle_indices"]!=[15] or witness["b"]["source_triangle_indices"]!=[0,1,2]
                        or not all(witness[k]["exact_membership"] for k in ("a","b"))):
                    raise ValueError("closed-box native witness mapping mismatch")
            actual[key]=dict(scene=name,pair=frozen_names,semantic_checks=quality,semantic_reference=reference,
                diagnostic={r["arm"]:profile(r) for r in diag},
                warm=arm_summary(warm),natural=arm_summary(natural),cold=arm_summary(cold),
                warm_pairs=paired(warm,WARM,"request_wall_s"),cold_client_pairs=paired(cold,COLD,"entry_wall_s"),
                cold_full_pairs=paired(cold,COLD,"host_and_client_cold_wall_s"))
    index=dict(cycle_id=CYCLE,inputs=artifact(manifest),preflight=read(PRIVATE/"PREFLIGHT_PASS.json"),plans=sources,
        independent_oracle=artifact(PRIVATE/"ORACLE.json"),scene_costs=scene_costs,
        counts=dict(real_diagnostic=21,real_main_warm=126,real_cold=63,natural_repeat=21),
        actual=actual,failures=failures)
    print(fresh(HERE/"RESULTS.json",index)["sha256"])


if __name__=="__main__":
    main()
