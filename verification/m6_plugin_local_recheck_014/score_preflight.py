"""Recompute the four zero-model replay's crop pixels, native ownership and copies."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import traceback

from score_collect import ROOT, LOCK, checked, owned_instance, pin, png_metrics, read
from fixture_freeze import save
from score_close import recheck_cost
from score_recheck import Snapshot, subject, normal_check, current_check


def bundle(folder):
    actual=read(folder/"RESULT.json")
    assert not actual["model_submissions"]
    owner=owned_instance(folder/"server")
    calls=[]
    for path in sorted(folder.glob("CLIENT_ACTION*.json")):
        event=read(path)
        blocks=event["reply"]["content"]
        body,=[json.loads(row["text"]) for row in blocks if row["type"]=="text"]
        step=owner/"business"/f'{event["business_index"]:03}'/"MCP_REPLY_META.json"
        assert read(step)["result"]==body
        calls.append(dict(item=path.name,tool=event["name"],body=body,at_ns=event["end_ns"],
             args=event["arguments"],service_receipt=pin(step),verified_broker_response=not event["reply"]["isError"],
             response_match="exact_content_blocks",broker_image_metrics=png_metrics(blocks)))
    return actual,owner,dict(tool_activity={"calls":calls}),calls


def audit(generation,output):
    truth=read(checked(read(LOCK)["physical_truth"]))
    cells=[]
    for slot,normal in (("s02",True),("s03",False),("s06",True),("s07",False)):
        path=generation/slot/"B"
        actual,owner,packet,calls=bundle(path)
        fixture=truth["slots"][actual["input"]["fixture_id"]]
        source=Snapshot(*subject(fixture["fixture_native"],fixture["fixture_facts"]),actual["owned_input"]["sha256"])
        if normal:
            wanted=[c for c in calls if "local_regions" in c["body"] and c["body"].get("crops")
                    and c["body"]["status"]=="no_change"]
        else:
            wanted=[c for c in calls if c["body"].get("status")=="current_recheck"]
        results=[]
        for call in wanted:
            checker=normal_check if normal else current_check
            try:
                results.append(checker(owner,packet,call,truth,source))
            except Exception:
                results.append(dict(status="audit_error",trace=traceback.format_exc()))
        cells.append(dict(slot=slot,replay=pin(path/"RESULT.json"),mode="normal" if normal else "post_apply",
            wall_ns=actual["end_ns"]-actual["began_ns"],
            clocks_kept_out_of_model_matrix=recheck_cost(packet),results=results,
            pass_=bool(results) and all("region_results" in result for result in results)))
        print(slot,cells[-1]["pass_"], [one.get("region_results") for one in results],flush=True)
    return save(output,dict(status="pass" if all(r["pass_"] for r in cells) else "fail",
                            overall_source=pin(generation/"RESULT.json"),cells=cells))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--generation",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=False)
    print(audit(args.generation,args.out))
