"""Collect all eight terminal decisions, paired quality and measured scopes."""

from collections import Counter
from datetime import datetime,timezone
import importlib.util
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from common import identity,read,write
from freeze import inspect_seal
from probe_jobs import require

LEGACY=HERE.parent/"m6_image_correspondence_005/collect_costs.py"


def gather_cell(item,helper,monitors):
    cell=item["cell_id"]
    c=HERE/"private/consumers"/cell
    d=read(require(item["decision"]))
    evidence=read(require(item["consumer"])) if item["consumer"] else {}
    e=HERE/"private/assessment"/cell/"EVALUATION.json"
    assessed=read(e) if e.exists() else None
    costs=sorted((c/"bridge").glob("tool_*/COST.json"))
    calls=[dict(receipt=identity(q),observation=read(q))for q in costs]
    code=[]
    for q in sorted((c/"bridge").glob("tool_*/python/EXECUTION.json")):
        if (q.parent/"CODE.py").exists():
            code.append(helper.collect_python(q))
    cold=[]
    for q in sorted((HERE/"private/cases").glob(cell+"_v*/SUGGESTION.json")):
        cold.append(dict(receipt=identity(q),observation=read(q)))
    requests=[x for x in calls if x["observation"]["name"]=="suggestion"]
    candidates=[x for x in calls if x["observation"]["name"]=="render_candidate"]
    submit=[x["observation"]for x in calls if x["observation"]["name"]=="submit_edit"]
    model_obs={k:evidence.get(k)for k in ("requested_model","requested_effort","model_provider","thread_id","usage","usage_rows",
        "model_turns_completed","fees","provider_requests","provider_retry_observations","model_lifecycle_completed","valid_completion","timed_out",
        "wall_s","tool_count","answer_wall_s","final_response_wall_s","final_received_perf_ns","prompt_submitted_perf_ns","turn_completed_perf_ns","errors","exit_code")}
    markers=[]
    for q in sorted((c/"bridge").glob("tool_*/python/CODE.py")):
        snippets=[]
        for index,line in enumerate(q.read_text(encoding="utf8").splitlines(),1):
            if any(marker in line.casefold() for marker in ("rint","round","1e-6","1e-06","1000000","1e6","lattice","grid","quantiz","十进制","格点")):
                snippets.append(dict(line=index,text=line))
        if snippets:
            markers.append(dict(source=identity(q),snippets=snippets))
    consumer_measurements=[v for k,v in monitors.items()if k.startswith("consumer_"+cell+"_")]
    scoring_measurements=[v for k,v in monitors.items()if k.startswith("assess_"+cell+"_")]
    answer=None
    if evidence.get("prompt_submitted_perf_ns") and evidence.get("final_received_perf_ns"):
        answer=(evidence["final_received_perf_ns"]-evidence["prompt_submitted_perf_ns"])/1e9
    return dict(cell_id=cell,source_case=item["source_case"],route=item["route"],decision=item["decision"],consumer=item["consumer"],claim=item["claim"],
        launched=d["launched"],model_completion=d["valid_completion"],actual_saved=d["actual_saved"],terminal_status=d["status"],model=model_obs,
        prompt_to_final_answer_wall_s=answer,consumer_shell_phases=consumer_measurements,
        consumer_tree_summary=helper.process_summary(consumer_measurements),assessment_shell_phases=scoring_measurements,
        assessed=identity(e) if assessed else None,assessment=assessed,
        success=bool(assessed and assessed["contract_pass"]),suggestion_calls=len(requests),
        suggestion_successes=sum(x["observation"]["status"]=="completed"for x in requests),cold_algorithm_calls=cold,
        native_render_calls=len(candidates),sparse_submissions=submit,all_tools=calls,
        tool_status_counts=dict(Counter(x["observation"]["status"]for x in calls)),calculator_workers=code,
        calculator_totals=helper.python_summary(code),literal_coordinate_lattice_markers=markers)


def main():
    begin=time.time()
    sealed=inspect_seal()
    spec=importlib.util.spec_from_file_location("_repair_accounting",LEGACY)
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper);helper.HERE=HERE
    monitors={q.stem:dict(identity=identity(q),**helper.process_fields(read(q)))for q in sorted((HERE/"private/measured").glob("*.json"))}
    rows=[gather_cell(item,helper,monitors)for item in sealed["cells"]]
    pairs=[]
    for case in dict.fromkeys(x["source_case"]for x in rows):
        by_route={row["route"]:row for row in rows if row["source_case"]==case}
        if set(by_route)!={"N","P"}:
            raise ValueError("must_include_both_routes_in_all_case_pairs")
        n,p=by_route["N"],by_route["P"]
        comparable=n["success"] and p["success"]
        n_time,p_time=n["model"]["wall_s"],p["model"]["wall_s"]
        pairs.append(dict(source_case=case,order=[row["route"]for row in rows if row["source_case"]==case],
            N=n["cell_id"],P=p["cell_id"],N_pass=n["success"],P_pass=p["success"],same_accepted_quality_class=comparable,
            time_delta_P_minus_N_s=p_time-n_time if comparable and n_time is not None and p_time is not None else None,
            N_consumer_wall_s=n_time,P_consumer_wall_s=p_time,
            N_usage=n["model"]["usage"],P_usage=p["model"]["usage"],P_suggestion_calls=p["suggestion_calls"],
            P_proposal_adoption=p["assessment"]["tool_adoption"]if p["assessment"] else None,
            time_policy="Same passing gate only. Failures and costs retained in all denominator summaries."))
    physical=[]
    for q in sorted((HERE/"private/processes").glob("b_*.json")):
        r=read(q)
        if r.get("command") and Path(r["command"][0]).name.casefold()=="blender.exe":
            physical.append(dict(identity=identity(q),**helper.process_fields(r)))
    root_phases={key:value for key,value in monitors.items() if key.startswith(("consumer_","assess_","prepare_","bridge_preflight","cli_preflight"))}
    overall=dict()
    for route in ("N","P"):
        selected=[x for x in rows if x["route"]==route]
        overall[route]=dict(success=sum(x["success"]for x in selected),initiated=sum(x["launched"]for x in selected),total=4,
            damaged=dict(success=sum(x["success"]for x in selected if x["source_case"].endswith("_damage")),total=2),
            normal=dict(success=sum(x["success"]for x in selected if x["source_case"].endswith("_normal")),total=2))
    now=time.time()
    output=dict(cycle_id=sealed["cycle_id"],snapshot_UTC=datetime.now(timezone.utc).isoformat(),all_eight_terminal_decisions=identity(HERE/"ALL_DECISIONS_FREEZE.json"),
        elapsed_through_cost_snapshot_s=now-read("PLAN.json")["registration_epoch"],snapshot_epoch=now,cells=rows,pairs=pairs,totals=overall,
        started_model_consumers=sum(x["launched"]for x in rows),new_paid_API=0,training=0,new_Google_API=0,formal_deployment=0,
        Blender=dict(processes=physical,summary=helper.process_summary(physical)),monitored_roots=monitors,designated_outer_phase_roots=root_phases,
        timing_scope="Consumer wall covers actual CLI lifecycle, bridge, native model tools and optional internal cold algorithm. Prompt-to-answer is separately observed when available. Root tree and nested engine, inference tool and diagnostic timing are alternate scopes.",
        fee_scope="Existing authorized ChatGPT transport; price/fee observation is null when unavailable. Cached and reasoning counts overlap with parent usage fields.",
        unmeasured=dict(provider_fees=None,whole_task_CPU_s=None,whole_task_peak_RSS_bytes=None,root_model_usage=None,
            collaboration_model_usage=None,artist_visual_rating=None),collector_wall_s=time.time()-begin)
    write("COSTS.json",output)
    print(dict(models=output["started_model_consumers"],assessed=sum(x["assessment"]is not None for x in rows),
        totals=overall,Bpy=len(physical),cold_proposals=sum(len(x["cold_algorithm_calls"])for x in rows)))


if __name__=="__main__":
    main()
