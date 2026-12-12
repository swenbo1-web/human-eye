"""Sum real RPC clocks by case. Archived A costs are shown separately."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).parent/"fixture"))
from context107 import ROOT, PRIOR, exact, pin, read


def slot(path):
    record=read(path/"RESULT.json")
    tx=path/"production/TX.jsonl"
    calls=[]
    for line in tx.read_bytes().splitlines():
        entry=json.loads(line)
        seq=entry["id"]
        c=read(path/f"production/{seq:03d}_CLOCK.json")
        args=entry.get("params",{}).get("arguments",{})
        calls.append(dict(seq=seq,op=args.get("op",entry["method"]),s=(c["received_ns"]-c["start_ns"])/1.e9,
                          tx=c["tx_bytes"],rx=c["rx_bytes"]))
    forecast=path/"FORECAST.json"
    evidence={}
    if forecast.exists():
        body=read(forecast)["value"]
        report=body.get("surround_reference") or {}
        renders=[]
        for item in (report.get("uniform_half",{}).get("initial_render_process"),report.get("render_process")):
            if item:
                assert item["reaped"] and item["exit_code"]==0 and not item["timed_out"]
                renders.append({k:item[k]/1.e9 for k in ("snapshot_ns","background_wall_ns")})
        assert len(renders)<=2
        evidence=dict(seconds_each_in_order=renders,full_retests=len(renders)==2,proposal=body.get("reason"))
    mem=record.get("all_memory")
    return dict(receipt=pin(path/"RESULT.json"),wire=pin(tx),status=record["status"],
                business=len([c for c in calls if c["op"] not in ("initialize","tools/list")]),
                calls=calls,elapsed_s=record["wall_ns"]/1.e9,render=evidence,
                sampled_peak_mib=read(exact(mem))["sampled_group_peak_bytes"]/1048576 if mem else None,
                rx_bytes=sum(c["rx"] for c in calls),tx_bytes=sum(c["tx"] for c in calls))


def derive():
    results={}
    for k,record in read(ROOT/"engineering/A_REPLAY.json")["records"].items():
        results[f"prior_{k}"]=slot(PRIOR/"engineering"/record["slot"])
    for p in sorted((ROOT/"engineering").glob("*_*/**/RESULT.json")):
        if (p.parent/"production/TX.jsonl").is_file():
            results[p.parent.parent.name]=slot(p.parent)
    local=[v for k,v in results.items() if not k.startswith("prior_")]
    total={k:sum(r[k] for r in local) for k in ("elapsed_s","business","tx_bytes","rx_bytes")}
    return dict(local_engineering_only=total,details=results)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--record",action="store_true")
    result=derive()
    target=ROOT/"intake/COST.json"
    if cli.parse_args().record:
        with target.open("x",encoding="utf8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
    if target.exists():
        assert read(target)==result
    for k,r in result["details"].items():
        print(k,r["business"],round(r["calls"][3]["s"],2),round(r["elapsed_s"],2),round(r["sampled_peak_mib"] or 0))
    print(result["local_engineering_only"])
