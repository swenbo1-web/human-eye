"""Verify six timing rounds and calculate the frozen complete-cost comparison."""
from collections import Counter
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from runner import CYCLE,HERE,PRIVATE,PREFIX,ORDERS,TAU,artifact,bound_inputs,fresh,json_lines,read,read_source,verify
from quality import validate_witness


def one(folder,stamp,expected,points,source):
    process=read(verify(stamp))
    worker=read(verify(process["worker"]))
    prep=read(verify(worker["runtime_preparation"]))
    rows=json_lines(verify(worker["answer_file"]))
    timing=json_lines(verify(worker["timings"]))
    outcome=[cell["answer"]["status"] for cell in rows]
    if outcome!=expected or len(timing)!=64 or any(cell["answer"].get("result_cache_hit") for cell in rows):
        raise ValueError("scored timing changes classifications or uses a full query-result cache")
    for row,pos in zip(rows,points,strict=True):
        if not validate_witness(source,source,TAU,row["answer"],pos):
            raise ValueError("unproven strict native witness in a scored row")
    work={}
    phases={}
    warm={}
    for prefix in PREFIX:
        cells=rows[:prefix]
        histogram=Counter(x["answer"]["status"] for x in cells)
        counts=Counter()
        stats=Counter()
        for row in cells:
            answer=row["answer"]
            counts.update({k:v for k,v in answer["work"].items() if type(v) is int})
            stats.update({k:v["wall_s"] for k,v in answer["phases"].items()})
        stats["queue_exclusive"]=max(0,stats["queue"]-sum(stats[k] for k in
            ("representative_selection","coverage","narrow_phase","publication")))
        stage=dict(stats,query_total_wall_s=sum(row["query_wall_ns"] for row in timing[:prefix])/1e9,
            json_pack_and_flush_s=sum(row["json_pack_and_flush_ns"] for row in timing[:prefix])/1e9,
            query_CPU_s=sum(row["query_CPU_ns"] for row in timing[:prefix])/1e9)
        work[str(prefix)]=dict(histogram=dict(histogram),counts=dict(counts))
        phases[str(prefix)]=stage
        warm[str(prefix)]=dict(memory=timing[prefix-1]["memory"],
            total_cold_through_publish_s=process["end_to_end_prefix_s"][str(prefix)])
    first_known=next((i for i,out in enumerate(outcome) if out!="UNKNOWN"),None)
    return dict(process=stamp,process_wall_s=process["wall_s"],cpu_s=process["process_cpu_s"],
        preparation=dict(prep),work=work,phases=phases,prefix=warm,retained=worker["retained"],
        first_known_index=first_known,first_known_complete_s=(None if first_known is None else (
            timing[first_known]["published_ns"]-process["controller_spawn_mark_ns"])/1e9),
        process_memory=process["memory"])


def finish(tag):
    started=time.perf_counter()
    directory=PRIVATE/tag
    gate=read(PRIVATE/"QUALITY_GATE.json")
    run=read(directory/"RUN.json")
    if not run["all_frozen_rounds_ran"] or len(run["rounds"])!=6 or not gate["quality_gate_passed"]:
        raise ValueError("scored measurement not eligible")
    manifest,positions=bound_inputs()
    source,_,_=read_source(manifest)
    expected=gate["states_and_witnesses"]["A"]["states"]
    work={}
    paired={}
    for number,order in enumerate(ORDERS,1):
        stamps=run["rounds"][str(number)]
        if tuple(stamps)!=tuple(order):
            raise ValueError("actual run order disagrees with frozen wave")
        packet={arm:one(directory/f"{number:02d}_{arm}",stamps[arm],expected,positions,source) for arm in order}
        work[str(number)]=packet
        def gain(prefix,baseline):
            base=packet[baseline]["prefix"][str(prefix)]["total_cold_through_publish_s"]
            option=packet["P"]["prefix"][str(prefix)]["total_cold_through_publish_s"]
            return (base-option)/base
        paired[str(number)]={str(n):{"P_vs_A":gain(n,"A"),"P_vs_R":gain(n,"R")} for n in PREFIX}
    mids={mode:{str(n):statistics.median(row[mode]["prefix"][str(n)]["total_cold_through_publish_s"]
        for row in work.values()) for n in PREFIX} for mode in "ARP"}
    baseline=min("AR",key=lambda k:mids[k]["64"])
    score=[pair["64"]["P_vs_"+baseline] for pair in paired.values()]
    median=statistics.median(score)
    wins=sum(x>0 for x in score)
    result=dict(cycle_id=CYCLE,source=artifact(PRIVATE/"inputs/INPUTS.json"),
        quality=artifact(PRIVATE/"QUALITY_GATE.json"),run=artifact(directory/"RUN.json"),
        counts=dict(rounds=6,processes=18,total_queries=18*64,status_counts=dict(Counter(expected))),
        cold_to_published_prefix_medians_s=mids,all_scored_native_witnesses_reverified=True,
        faster_exact_baseline=baseline,paired_fraction_saving_by_wave=paired,
        P_vs_faster_baseline_median_fraction=median,P_vs_faster_baseline_wins=wins,
        performance_gate_passed=median>=.1 and wins>=5,
        rounds=work,reporting_verification_wall_s=time.perf_counter()-started)
    print(fresh(HERE/"RESULTS.json",result)["sha256"])


if __name__=="__main__":
    tag, = sys.argv[1:] or ["timing"]
    finish(tag)
