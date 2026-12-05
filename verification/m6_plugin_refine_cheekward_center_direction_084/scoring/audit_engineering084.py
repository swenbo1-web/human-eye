"""Replay actual engineering receipts and compare them to independent native geometry."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from ordinary084 import observed_sections,raw_engineering_calls,trial_score
from section084 import PairedSection,ROOT,pin,read,save


def inspect(slot,scorer):
    result=read(slot / "RESULT.json")
    calls=raw_engineering_calls(slot)
    reads=[]
    for call in calls:
        if call["op"] not in {"compare_reference","prepare_reference_trial","preview","view_preview","review","commit","revert","verify_delivery"}:
            continue
        body=call["body"]
        item={key:value for key,value in call.items() if key!="body"}
        if call["op"]=="compare_reference" and "target" in body:
            item["actual_material_sections"]=observed_sections(body,scorer)
        else:
            item["actual_status"]=body.get("status")
            item["actual_reason"]=body.get("reason") or body.get("error")
            if call["op"]!="view_preview":
                item["actual_body"]=body
        reads.append(item)
    restored=None
    a=slot / "ACTUAL_NATIVE_BEFORE.npz"
    b=slot / "ACTUAL_NATIVE_RESTORED.npz"
    if a.is_file() and b.is_file():
        with np.load(a,allow_pickle=False) as source,np.load(b,allow_pickle=False) as after:
            restored={"source":pin(a),"readback":pin(b),"all_native_coordinates_and_faces_restored":all(
                np.array_equal(source[name],after[name]) for name in ("faces","world_mm"))}
    return {"physical_slot":pin(slot / "RESULT.json"),"status":result["status"],"wall_ns":result.get("wall_ns"),"ingress_traces":reads,
            "independent_actual_trial":trial_score(slot,calls,scorer),"exact_restore":restored}


def run(slots,out):
    scorer=PairedSection()
    result={}
    for slot in slots:
        kind=slot.name.split("_",1)[-1]
        control=ROOT/"controlled"/kind
        paired=PairedSection(control) if control.is_dir() else scorer
        result[slot.relative_to(ROOT).as_posix()]=inspect(slot,paired)
    save(out,{"slot_evidence":result})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--slot",type=Path,action="append",required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    run(args.slot,args.out)
