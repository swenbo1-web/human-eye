"""Collect measured 008 process, phase, engine and exact decoder costs."""

from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import identity, read, write

HISTORICAL_ACCOUNTING=HERE.parent/"m6_image_correspondence_005/collect_costs.py"
COLD=("bind_001","execution_freeze_001","weights_001","probes_001","solve_001","proposal_freeze_001","bind_holdout_001","final_001","eval_001")
REUSE=("weights_reuse_001","final_reuse_001")


def main():
    started,cpu=time.perf_counter(),time.process_time()
    spec=importlib.util.spec_from_file_location("_response_costs",HISTORICAL_ACCOUNTING)
    accounting=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(accounting)
    accounting.HERE=HERE
    monitors={path.stem:dict(identity=identity(path),**accounting.process_fields(read(path)))
              for path in sorted((HERE/"private/measured").glob("*.json"))}
    bpy=[]
    for path in sorted((HERE/"private/processes").glob("b_*.json")):
        row=read(path)
        if row.get("command") and Path(row["command"][0]).name.casefold()=="blender.exe":
            bpy.append(dict(identity=identity(path),**accounting.process_fields(row)))
    jobs=[dict(identity=identity(path),job=read(path)) for path in sorted((HERE/"private/jobs").glob("*/run.json"))]
    p=read("PROBES.json")
    f=read("FINAL.json")
    per_step={}
    for run in (p,f):
        phase=dict()
        for operation in ("edit","read","render"):
            rows=[candidate["steps"][operation] for candidate in run["candidates"]]
            phase[operation]=dict(operations=len(rows),wall_s=sum(row["wall_s"] for row in rows),
                CPU_s=sum(row["CPU_s"] for row in rows),disk_reopen_wall_s=sum(row["disk_reopen"]["wall_s"] for row in rows),
                disk_reopen_CPU_s=sum(row["disk_reopen"]["CPU_s"] for row in rows))
        per_step[run["phase"]]=phase
    solver_first=read("SOLUTION.json")
    solver_opt=read("OPTIMIZED_SOLUTION.json")
    first=monitors["solve_001"]; optimized=monitors["optimized_solver_001"]
    cold=[monitors[label] for label in COLD]
    cold_summary=accounting.process_summary(cold)
    cold_estimate=cold_summary["wall_s_sum_nonexclusive"]-first["full_process_wall_s"]+optimized["full_process_wall_s"]
    opt=dict(only_change="Compiled PNG decoder for 12 probe images",exact_equivalence=identity(HERE/"OPTIMIZATION_EQUIVALENCE.json"),
        first_solve=first,optimized_solve=optimized,solve_wall_reduction_fraction=1-optimized["full_process_wall_s"]/first["full_process_wall_s"],
        first_decode=solver_first["timings"]["probe_RGB_decode"],optimized_decode=solver_opt["timings"]["probe_RGB_decode"],
        cold_path_substitution_estimate_s=cold_estimate,cold_path_substitution_CPU_estimate_s=cold_summary["tree_CPU_s_sum"]-first["tree_cpu_s"]+optimized["tree_cpu_s"],
        scope="Isolated full solve process measurements on identical actual probes. The cold path estimate substitutes this measurement in the sum of measured sequential first-version phases. Optimized cold end-to-end path was not rerun.")
    plan=read("PLAN.json")
    now=time.time()
    result=dict(cycle_id=plan["cycle_id"],snapshot_UTC=datetime.now(timezone.utc).isoformat(),start_epoch=plan["registration_epoch"],
        snapshot_epoch=now,task_elapsed_through_snapshot_s=now-plan["registration_epoch"],
        new_model_consumers=0,training=0,new_paid_API=0,formal_deployment=0,new_Google_API=0,
        first_version_cold_path=dict(phase_labels=list(COLD),summary=cold_summary,scope="Sum of serial measured roots before the optimization. No OS-cache flush. Independent evaluation and one-time registration included."),
        reuse=dict(new_Blender_processes=0,measured=[monitors[label] for label in REUSE],scope="Cached weight and exact final entrypoint calls individually measured, using immutable source and output identities."),
        Blender=dict(process_count=len(bpy),rendered_images=p["images"]+f["images"],logical_steps=sum(row["operations"] for phase in per_step.values() for row in phase.values()),
            per_step=per_step,process_totals=accounting.process_summary(bpy),processes=bpy,jobs=jobs,
            scope="Two owned Blender processes with 21 logical steps. One physical process per batch. Operation CPU/wall deltas nest inside its process. Do not add cumulative resource snapshots to step deltas."),
        optimization=opt,monitored_roots=dict(by_label=monitors,summary=accounting.process_summary(list(monitors.values()))),
        evidence={name:identity(HERE/name) for name in ("WEIGHTS.json","PROBES.json","SOLUTION.json","FINAL.json","EVALUATION.json",
            "OPTIMIZED_SOLUTION.json","OPTIMIZATION_EQUIVALENCE.json","IMPLEMENTATION_NOTES.json")},
        unknown=dict(whole_task_CPU_s=None,whole_task_peak_RSS_bytes=None,root_model_usage=None,collaboration_model_usage=None,model_provider_fees=None,cross_asset_speedup=None),
        accounting_source=identity(HISTORICAL_ACCOUNTING),collector_wall_s=time.perf_counter()-started,collector_CPU_s=time.process_time()-cpu)
    write("COSTS.json",result)
    print(dict(processes=len(bpy),images=result["Blender"]["rendered_images"],logical_steps=result["Blender"]["logical_steps"],
               first_version_cold_measured_sum_s=cold_summary["wall_s_sum_nonexclusive"],optimized_cold_substitution_estimate_s=cold_estimate,
               roots=len(monitors),solve_wall_reduction_fraction=opt["solve_wall_reduction_fraction"]))


if __name__=="__main__":
    main()
