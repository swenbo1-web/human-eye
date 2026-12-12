"""Close 101's initial frame join over actual exec yields and their same-turn wait results."""
from collections import Counter
from hashlib import sha256
import json
import re

from app102 import ROOT, CONSUMER, PLAN, need, read, pin, put
from score101 import frame100, response_fields


def audit(leaf, base):
    start=read(leaf/"COSTS.json")["turns"][0]["posted_ns"]
    calls, cells, outputs, body, times = {}, {}, {}, {}, {}
    for ch in (leaf/"service_wire").glob("*/IN.jsonl"):
        with ch.with_name("OUT.jsonl").open("rb") as f:
            sent={t["id"]:t for t in map(json.loads,f) if "id" in t}
        with ch.open("rb") as f:
            for tx in map(json.loads,f):
                if tx.get("method")!="tools/call":
                    continue
                key=tx["params"]["_meta"]["callId"]
                payload=sent[tx["id"]]["result"]["content"][0]["text"]
                body[key]=json.loads(payload),payload
    path=leaf/"app_protocol"
    with (path/"RX.jsonl").open("rb") as f,(path/"RX_TIMES.jsonl").open("rb") as g:
        offset=0
        for raw,stamp in zip(f,map(json.loads,g),strict=True):
            assert offset==stamp["offset"] and stamp["bytes"]==len(raw)
            times[offset]=(stamp["at_ns"]-start)/1e9
            offset+=len(raw)
            evt=json.loads(raw)
            if evt.get("method")!="rawResponseItem/completed":
                continue
            p=evt["params"]
            i=p.get("item") or {}
            if "call_id" not in i:
                continue
            edge=(p["threadId"],p["turnId"])
            kind=i["type"]
            key=(*edge,i["call_id"])
            if kind=="custom_tool_call":
                assert i["name"]=="exec" and key not in calls
                calls[key]=(i["id"],i["call_id"],stamp["offset"],None)
            if kind=="function_call" and i["name"]=="wait":
                num=str(json.loads(i["arguments"])["cell_id"])
                assert key not in calls
                master=cells[(*edge,num)]
                calls[key]=(master[0],master[1],stamp["offset"],num)
            if kind not in ("custom_tool_call_output","function_call_output"):
                continue
            parent,initial,call_offset,cell=calls[key]
            assert stamp["offset"]>call_offset
            blocks=i["output"]
            if isinstance(blocks,str):
                blocks=[dict(type="input_text",text=blocks)]
            images=[frame100.png(b) for b in blocks if b["type"]=="input_image"]
            texts=[b["text"] for b in blocks if b["type"]=="input_text"]
            prefix=texts[0] if texts else ""
            signal=re.match(r"Script running with cell ID (\d+)\b",prefix)
            if signal:
                cell_key=(*edge,signal[1])
                assert cells.setdefault(cell_key,(parent,initial))==(parent,initial)
            outputs.setdefault(parent,[]).append(dict(thread=edge[0],turn=edge[1],initial_call=initial,
                call=i["call_id"],call_offset=call_offset,kind=kind,wait_cell=cell,
                yielded=signal[1] if signal else None,offset=stamp["offset"],seconds=times[stamp["offset"]],
                png_sha256=images,texts=texts))
    rows=[]
    assert len(set(r["parent_id"] for r in base["rows"]))==len(body)==len(base["rows"])
    for r in base["rows"]:
        reply,payload=body[r["subcall"]]
        frames=outputs[r["parent_id"]]
        for event in frames:
            assert event["initial_call"]==r["call_id"]
            text=event.pop("texts")
            event["text_items"]=[(len(t),sha256(t.encode()).hexdigest()) for t in text]
            event["body_entire"]=any(payload in t for t in text)
            event["exact"]=frame100.fields(text,reply)|response_fields(text,reply)
            event["clipping_or_omission"]=[s for t in text for s in re.findall(
                r"(?i)\[[^\]\n]{0,42}(?:truncated|omitted)[^\]\n]{0,40}\]",t)]
        exact=[e["seconds"] for e in frames if e["png_sha256"] and e["png_sha256"]==r["wire_image_sha256"]]
        rows.append(dict(op=r["op"],status=r["status"],arguments=r["actual_arguments"],
                         first=r["app_started"]["s"],service_arrived=times[r["app_event_offset"]],
                         subcall=r["subcall"],parent=r["parent_id"],wire_roles=r["wire_image_roles"],
                         wire_png=r["wire_image_sha256"],wire_chars=len(payload),frames=frames,exact_order_at=exact))
    return dict(rows=rows,posted_ns=start,sources=[pin(path/f) for f in ("RX_TIMES.jsonl","RX.jsonl")],
                note="Each wait is bound to the actual yielded cell and same turn. No other parent allowed per response.")


if __name__=="__main__":
    table={}
    for i,slot in enumerate(read(PLAN)["slots"][:2],1):
        label="s0"+str(i)
        leaf=CONSUMER/"m001"/slot
        result=audit(leaf,read(ROOT/"intake/FORMAL_FRAMES.json")[label])
        for row in result["rows"]:
            print(slot,row["status"],row["first"],row["service_arrived"],row["frames"][-1]["seconds"],
                  len(row["wire_png"]),row["exact_order_at"],[k for k,v in row["frames"][-1]["exact"].items() if v])
        table[label]=result
    proof=ROOT/"intake/WAIT_AND_INPUT.json"
    if not proof.exists():
        print(put(proof,table))
    else:
        assert read(proof)==json.loads(json.dumps(table))
