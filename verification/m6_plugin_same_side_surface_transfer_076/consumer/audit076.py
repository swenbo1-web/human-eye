"""Check actual App model input, including complete fields of clipped tool text."""
from argparse import ArgumentParser
from collections import Counter
import json
from os.path import commonprefix
from pathlib import Path
import sys


HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parents[1]/folder/"consumer") for folder in (
    "m6_plugin_held_out_skin_target_075","m6_plugin_continuous_surface_stroke_074")]
import audit074 as edit
import audit075 as inspect
from harness075 import TOOL,native_calls,pin,put,read,stream


def fields_for_visible_text(leaf):
    known=[]
    for req,body,envelope in native_calls(leaf):
        if req["name"]!=TOOL or not isinstance(body,dict) or "error" in body:
            continue
        msg=next((part["text"] for part in envelope.get("content",()) if part.get("type")=="text"),None)
        if msg:
            known.append((req["arguments"].get("op"),body,msg))
    route=leaf/"app_protocol"
    clocks={row["offset"]:row["at_ns"] for _,row in stream(route/"RX_TIMES.jsonl")}
    start=read(leaf/"turn_1/TURN.json")["posted_ns"]
    result=[]
    for offset,frame in stream(route/"RX.jsonl"):
        item=(frame.get("params") or {}).get("item") or {}
        if frame.get("method")!="rawResponseItem/completed" or item.get("type") not in (
                "custom_tool_call_output","function_call_output"):
            continue
        parts=item.get("output") or ()
        if not isinstance(parts,(list,tuple)):
            continue
        for block in parts:
            text=block.get("text")
            if not isinstance(text,str):
                continue
            for op,body,message in known:
                if message==text:
                    result.append({"at_ns":clocks[offset]-start,"op":op,"mode":"complete","fields":list(body)})
                    break
                head=len(commonprefix((text,message)))
                tail=len(commonprefix((text[::-1],message[::-1])))
                marker=text[head:len(text)-tail]
                if head>=100 and tail>=100 and len(marker)<100 and "tokens truncated" in marker:
                    spans=inspect.object_spans(message)
                    fields=[key for key,(first,last,_) in spans.items() if last<=head or first>=len(message)-tail]
                    result.append({"at_ns":clocks[offset]-start,"op":op,"mode":"clipped","fields":fields,
                                   "native_chars":len(message),"matching_head_chars":head,"matching_tail_chars":tail})
                    break
    return result


def wind_projection(leaf):
    stations={}
    flags={}
    for query,reply,raw in native_calls(leaf):
        args=query["arguments"]
        section=args.get("detail")
        if (args.get("op")=="measure_same_side_surface" and section in {"horizontal","vertical"}
                and isinstance(reply,dict) and not raw.get("isError")):
            report=reply["sections"][section]
            rows=report["stations"]
            measured=[r["offset_mm"] for r in rows if r["current"]["status"]=="measured"]
            unknown=[r["offset_mm"] for r in rows if r["current"]["status"]!="measured"]
            retained=[r["offset_mm"] for r in rows if r["historical"].get("retained_directed_source")]
            mats=Counter(str(row["current"].get("material_slot","undefined")) for row in rows)
            compact={key:report[key] for key in ("history","current","sample_step_mm","old_minus_current_projected_center_mm",
                                                "same_live_directed_source_rows","center_is_same_native_lineage")}
            detail={"summary":compact,"current_material_slot_counts":dict(mats)}
            for name, points in (("measured",measured),("unknown",unknown),("retained",retained)):
                detail.update({name+"_count":len(points),name+"_min":min(points,default=None),name+"_max":max(points,default=None)})
            if section in stations:
                inspect.need(stations[section]==detail,"Repeated native Wind decisions differ")
            stations[section]=detail
            flags={"missing":reply["missing_for_transfer"],"decision":reply["decision"],
                   "transfer":reply["transfer_status"],"semantics":reply["semantics"]}
    inspect.need(set(stations)=={"horizontal","vertical"},"Both actual directional readings must exist")
    expected={**stations,**flags}
    app=leaf/"app_protocol"
    clocks={row["offset"]:row["at_ns"] for _,row in stream(app/"RX_TIMES.jsonl")}
    observed=[]
    for offset,frame in stream(app/"RX.jsonl"):
        item=(frame.get("params") or {}).get("item") or {}
        if frame.get("method")!="rawResponseItem/completed" or item.get("type")!="custom_tool_call_output":
            continue
        for block in item.get("output") or ():
            text=block.get("text","")
            if text.startswith('{"horizontal":{"summary":') and json.loads(text)==expected:
                observed.append(offset)
    inspect.need(len(observed)==1,"Actual compact model-visible directional metrics differ from ordinary receipts")
    posted=read(leaf/"turn_1/TURN.json")["posted_ns"]
    return {"first_exact_compact_direction_metrics_after_prompt_ns":clocks[observed[0]]-posted,
            "provider_byte_offset":observed[0],"verified":expected}


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("slot",type=Path)
    cli.add_argument("--wind-projection",action="store_true")
    opts=cli.parse_args()
    if opts.wind_projection:
        print(put(opts.slot/"INDEPENDENT_DIRECTION_METRICS.json",wind_projection(opts.slot)))
        raise SystemExit(0)
    manifest=opts.slot/"RESULT.json"
    candidate=read(manifest)
    scorer=edit.score if candidate["mode"]=="edit" else inspect.score
    audit=scorer(opts.slot)
    audit.update(model_receipt_native_fields=fields_for_visible_text(opts.slot),result=pin(manifest))
    print(put(opts.slot/"INDEPENDENT_MODEL_AUDIT.json",audit))
