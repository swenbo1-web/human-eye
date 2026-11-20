"""Account for actual cold preparation, generation, assessment and reuse."""

from collections import Counter
from datetime import datetime,timezone
import importlib.util
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import identity, read, write
from transfer_binding import CASE_IDS,case_directory

LEGACY=HERE.parent/"m6_image_correspondence_005/collect_costs.py"


def main():
    cpu,wall=time.process_time(),time.perf_counter()
    spec=importlib.util.spec_from_file_location("_actual_costs",LEGACY)
    helper=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    monitors={q.stem:dict(identity=identity(q),**helper.process_fields(read(q)))
        for q in sorted((HERE/"private/measured").glob("*.json"))}
    processes=[dict(identity=identity(q),**helper.process_fields(read(q)))
        for q in sorted((HERE/"private/processes").glob("b_*.json"))
        if (read(q).get("command") and Path(read(q)["command"][0]).name.casefold()=="blender.exe")]
    job_records=[dict(identity=identity(path),receipt=identity(Path(read(path)["receipt_path"])) if Path(read(path)["receipt_path"]).exists() else None)
        for path in sorted((HERE/"private/jobs").glob("*/run.json"))]
    summary={}
    for case in CASE_IDS:
        directory=case_directory(case)
        def match(prefix):
            return [record for label,record in monitors.items() if label.startswith(prefix)]
        prep=[value for name,value in monitors.items() if name.startswith("prepare_"+case+"_")]
        generation=match("generate_"+case+"_")
        assessment=match("finish_"+case+"_")
        reuse=match("reuse_"+case+"_")
        children=match("case_"+case+"_")
        workers=[row for row in processes if case in row["label"]]
        stage_results={name:identity(directory/name) for name in ("WEIGHTS.json","PROBES.json","SOLUTION.json","PROPOSAL_FREEZE.json",
            "FINAL.json","EVALUATION.json","GENERATION.json","ASSESSMENT.json","REUSE.json") if (directory/name).exists()}
        images=0
        steps=Counter()
        operations={}
        for name in ("PROBES.json","FINAL.json"):
            if not (directory/name).exists():continue
            data=read(directory/name)
            images+=data["images"]
            steps.update(data["worker_invocations"])
            for operation in ("edit","read","render"):
                rows=[candidate["steps"][operation] for candidate in data["candidates"]]
                operations[name+" "+operation]=dict(count=len(rows),wall_s=sum(row["wall_s"] for row in rows),CPU_s=sum(row["CPU_s"] for row in rows),
                    fresh_disk_reopen_wall_s=sum(row["disk_reopen"]["wall_s"] for row in rows))
        setup=read(HERE/"private/preparation"/case/"PREPARED.json")
        effective=prep+generation+assessment
        generation_path=directory/"GENERATION.json"
        assess_path=directory/"ASSESSMENT.json"
        barrier_elapsed=None
        if generation_path.exists() and assess_path.exists():
            barrier_elapsed=read(assess_path)["completed_epoch"]-read(generation_path)["entry_epoch"]
        extra={}
        if (directory/"SOLUTION.json").exists():
            solve=read(directory/"SOLUTION.json")
            extra=dict(timings=solve["timings"],probe_PNGs_read=solve["probe_PNGs_read"],decoded_RGB_bytes=solve["probe_decoded_RGB_bytes"],
                reused_original_RGB_arrays=solve["original_RGB_reused_from_weight_fields"])
        summary[case]=dict(preparation=helper.process_summary(prep),generation=helper.process_summary(generation),
            final_and_assessment=helper.process_summary(assessment),reuse=helper.process_summary(reuse),
            actual_cold_algorithm_active_segments=helper.process_summary(generation+assessment),
            actual_cold_with_preparation=helper.process_summary(effective),generation_to_assessment_wall_with_shared_barrier_s=barrier_elapsed,
            per_stage_records=children,stage_artifacts=stage_results,physical_worker_processes=helper.process_summary(workers),
            logical_worker_steps=dict(steps),per_operation=operations,preparation_images=setup["prepared_images"],algorithm_images=images,
            preparation_body_timings=setup["timings"],solve_decode=extra)
    plan=read("PLAN.json")
    now=time.time()
    result=dict(cycle_id=plan["cycle_id"],snapshot_UTC=datetime.now(timezone.utc).isoformat(),started_epoch=plan["registration_epoch"],snapshot_epoch=now,
        elapsed_through_snapshot_s=now-plan["registration_epoch"],cases=summary,
        Blender=dict(process_count=len(processes),process_totals=helper.process_summary(processes),processes=processes,job_records=job_records,
            preparation_PNGs=sum(x["preparation_images"] for x in summary.values()),algorithm_PNGs=sum(x["algorithm_images"]for x in summary.values())),
        monitored_roots=monitors,
        actual_scopes=dict(preparation="Actual separate reference/current build, independent disk read and render for each case.",
            algorithm="Sum of actual nonoverlapping monitored generation and final/assessment segments on the adopted compiled path; no extrapolation. Calendar/barrier interval is reported separately and includes other cases.",
            nested="Case/algorithm roots include sub-monitor wrappers and Blender children. Stage receipts are retained separately, never add them again to root costs. Logical operation times nest in physical Blender totals.",
            cache="First complete outputs are cold for the case's owned filesystem artifacts. OS cache state is uncontrolled. Source/reference decoding reuse in the solve and exact-identity final reuse measured separately.",
            audit="Archived 008 regressions, source/input/all-case freezes, failures and final verification live in independent labeled monitors."),
        new_model_consumers=0,new_Pro=0,training=0,new_paid_API=0,formal_deployment=0,new_Google_API=0,
        unknown=dict(whole_task_CPU_s=None,whole_task_peak_RSS_bytes=None,model_provider_fees=None,root_model_usage=None,collaboration_model_usage=None),
        accounting_source=identity(LEGACY),collector_wall_s=time.perf_counter()-wall,collector_CPU_s=time.process_time()-cpu)
    write("COSTS.json",result)
    print(dict(cases=len(summary),processes=len(processes),monitors=len(monitors),images=result["Blender"]["algorithm_PNGs"]+result["Blender"]["preparation_PNGs"]))


if __name__=="__main__":
    main()
