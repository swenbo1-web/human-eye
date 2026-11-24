"""Summarize original ordinary GUI windows, phase receipts, and measured work."""
from __future__ import annotations

import argparse
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from fixture import CYCLE, pin, read, save, ver


def verified(ref):
    return read(ver(ref))


def group_medians(stage):
    runs={arm:[] for arm in "AB"}
    for wave in stage["groups"]:
        for arm, desc in wave["arms"].items():
            row=verified(desc["receipt"])
            if row["status"]=="pass":
                quality=read(Path(desc["receipt"]["path"]).parent/"QUALITY.json")
                assert quality["source_native_rpc_count"]==(2 if arm=="A" else 1)
                runs[arm].append(row["metrics"])
    medians={}
    for arm, rows in runs.items():
        if not rows:
            continue
        buckets={}
        keys=set().union(*(row.keys() for row in rows))
        for key in keys:
            fields=rows[0][key]
            if type(fields) is dict:
                common=set().union(*(r[key].keys() for r in rows))
                buckets[key]={field:median(r[key].get(field,0) for r in rows) for field in sorted(common)}
            else:
                buckets[key]=median(r[key] for r in rows)
        medians[arm]=dict(valid_slots=len(rows),**buckets)
    return medians


def repeat_results(stage):
    result={}
    for wave in stage["groups"]:
        for arm, descriptor in wave["arms"].items():
            if descriptor["status"]!="pass":
                continue
            row=verified(descriptor["receipt"])
            quality=read(Path(descriptor["receipt"]["path"]).parent/"QUALITY.json")
            repeat=quality["repeat"]
            assert repeat["origin"]==quality["origin"]
            host=repeat["work"]
            readings=row["tool_receipts"][-len(host):]
            assert all(x["work"]["to_mesh"]==0 for x in host)
            result[arm]={"window_ns":readings[-1]["timing"]["body_decoded_ns"]-readings[0]["timing"]["started_ns"],
                         "source_native_rpc_count":len(host),"current_origin_matches":True,
                         "native_to_mesh":sum(x["work"]["to_mesh"] for x in host),
                         "TCP_TX_bytes":sum(x["tx"]["bytes"] for x in host),
                         "TCP_RX_bytes":sum(x["rx"]["bytes"] for x in host)}
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for mode in ("offline","smoke","preflight","measure","repeat","holdout"):
        parser.add_argument("--"+mode,type=Path)
    a=parser.parse_args()
    refs={key:pin(value) for key,value in vars(a).items() if value}
    docs={key:verified(ref) for key,ref in refs.items()}
    stages={key:docs[key]["status"].lower() if key in docs else "unrun"
            for key in ("offline","smoke","preflight","measure","repeat","holdout")}
    measured=docs.get("measure",{})
    decision=bool(measured.get("performance_gate") and stages["repeat"]=="pass" and stages["holdout"]=="pass")
    output={"cycle_id":CYCLE,"stages":stages,"refs":refs,
            "live_gate":"pass" if measured.get("performance_gate") else "unrun" if not measured else "fail",
            "retain_for_isolated_install_review":decision,
            "paired_windows":{key:docs[key]["timings"] for key in ("preflight","measure","repeat","holdout") if key in docs},
            "stage_wall_ns":{key:doc.get("stage_wall_ns") for key,doc in docs.items() if key!="offline"},
            "valid_and_invalid_wave_receipts":{key:docs[key]["groups"] for key in ("preflight","measure","repeat","holdout") if key in docs},
            "group_medians":{key:group_medians(docs[key]) for key in ("preflight","measure","repeat","holdout") if key in docs},
            "same_generation_repeat":repeat_results(docs["repeat"]) if "repeat" in docs else None,
            "model_sessions":0,"training":0,"paid_calls":0,"deployment":0}
    save(HERE/"RESULTS.json",output)
    print({key:output[key] for key in ("cycle_id","stages","live_gate","retain_for_isolated_install_review")})


if __name__=="__main__":
    main()
