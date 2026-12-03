"""Replay genuine 062 sparse requests and verify active 063 marks through ordinary Blender."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import sys
from unittest.mock import patch


HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_prestroke_target_check_062"))
import run062 as previous


ROOT=previous.ROOT.with_name("M6-PLUGIN-REFINE-CURRENT-MARK-READBACK-063")
CONTRACT="b7756057844344207b834b2d492fc0f812f680f8:docs/M6_PLUGIN_REFINE_CURRENT_MARK_READBACK_063_TASK.md"
BLOB="67ec9631880e10ce29615cb5d74d7374d9fbce8c"
SESSION="local-refine-063"
OLD=previous.old
need,read,put,pin,checked=previous.need,previous.read,previous.put,previous.pin,previous.checked
OLD_ROOT=previous.ROOT/"formal/formal_001"
BASE=previous.ROOT/"candidate_B/src"
BASE_COMMIT="26d6e40a1f137a97cce7e219420fba1b9787201a"
BASE_SHA="02e97901dd06ac9d20a7180014da21b0217fac6aa622742cdfe4adfac17d7489"
GROUPS={"yanyite":("s01","s02"),"yunhex":("s03","s04")}
HISTORY_HALF=ROOT.with_name("M6-PLUGIN-PARTIAL-LIGHT-STROKE-029")/"engineering/live_002/holdout"
HISTORY_FULL=previous.ROOT/"ordinary/b_yunhex_001/A"


def wire(path):
    offset=0
    for raw in path.read_bytes().splitlines(keepends=True):
        need(raw.endswith(b"\n"),"Unclosed archived wire line")
        yield {"offset":offset,"bytes":len(raw),"sha256":sha256(raw).hexdigest()},json.loads(raw)
        offset+=len(raw)


def archived(slot):
    home=OLD_ROOT/slot
    prior=read(home/"RESULT.json")
    need(prior["observed_turn_submissions"]==1 and prior["native_unchanged"], "Old request is outside genuine formal slots")
    requests=[]
    for file in sorted((home/"service_wire").glob("*/IN.jsonl")):
        for mark,frame in wire(file):
            args=frame.get("params",{}).get("arguments",{})
            if frame.get("method")=="tools/call" and frame["params"]["name"]==OLD.tool and args.get("op")=="measure_sparse":
                requests.append((file,mark,args,frame["id"]))
    ledger=read(home/"BUDGET.json")["requests"]
    line_map={entry["sha256"]:entry["wire_sent_ns"] for entry in ledger if entry["wire_sent_ns"] is not None}
    eligible=[q for q in requests if q[1]["sha256"] in line_map]
    file,mark,args,ident=min(eligible,key=lambda q:line_map[q[1]["sha256"]])
    need(args["measurement_detail"]=="points" and args["target_completion"]=="full_only"
         and args["allowed_strengths"]==["moderate"],"Does not match the first actual sparse measurement")
    out=file.with_name("OUT.jsonl")
    result_marker, saved = next((m,re) for m,re in wire(out) if re.get("id")==ident and "result" in re)
    body=json.loads(saved["result"]["content"][0]["text"])
    need(saved["result"]["isError"] and body["error"]=="local_refine_operation_arguments_invalid", "Historical first request was not denied")
    return {"slot":slot,"input":pin(file),"input_line":mark,"output":pin(out),"output_line":result_marker,"arguments":args,
            "sent_ns":line_map[mark["sha256"]],"response":body}


def selected_product(source, commit):
    OLD.ROOT,OLD.CONTRACT,OLD.CONTRACT_BLOB,OLD.SESSION=ROOT,CONTRACT,BLOB,SESSION
    product=OLD.select(source)
    need(product["commit"]==commit and (commit!=BASE_COMMIT or product["identity"]["source_sha256"]==BASE_SHA),"Wrong exported ordinary source")
    return product


def options(leaf, owner, row, source, support, ordinary_config, *, foreground=False, strengths=("moderate",)):
    original=previous.configured(leaf,owner,row,source,support,ordinary_config,foreground=foreground)
    cfg=read(original)
    cfg["local_refine"]["trial_limits"]={"strengths":list(strengths),"attempts":1}
    path=leaf/"LIVE_MARKS_063.json"
    put(path,cfg)
    return path


def bind(rpc, leaf, row, registration):
    b, wire=previous.open_scope(rpc,leaf,row,registration)
    need(not wire["isError"] and b["status"]=="bound","The unchanged live registration did not bind")
    return b


def replay(generation, fixture, source, commit, *, arm, foreground=False):
    row, manifest=previous.case_input(fixture)
    cases=[archived(s) for s in GROUPS[fixture]]
    base=ROOT/"ordinary"/generation
    base.mkdir(parents=True,exist_ok=False)
    product=selected_product(source,commit)
    put(base/"PLAN.json",{"contract":CONTRACT,"product":product,"fixture":pin(manifest),"requests":cases,
                          "arm":arm,"foreground":foreground,"model_turns":0,"preview_or_writes":0})
    original=OLD.scope_config

    def configure(leaf,owner,row,source,support,unused,guide):
        return options(leaf,owner,row,source,support,original,foreground=foreground)

    def stage(rpc, leaf, owner, row, registration, before, before_probe, *, mode, audit, external_change=False):
        need(mode=="read_only" and not external_change,"No trial is part of 063 contract replay")
        bound=bind(rpc,leaf,row,registration)
        actual={}
        for request in cases:
            key=request["slot"].upper()
            wanted={**request["arguments"],"scope_ref":bound["scope_ref"],"session_id":SESSION}
            body,wire=OLD.native.tool(rpc,leaf,key+"_POINTS",OLD.tool,wanted)
            fallback={field:value for field,value in wanted.items() if field!="measurement_detail"}
            legacy, legacy_wire=OLD.native.tool(rpc,leaf,key+"_LEGAL_062",OLD.tool,fallback)
            actual[request["slot"]]={"body":body,"is_error":wire["isError"],"legacy":legacy,"legacy_is_error":legacy_wire["isError"],
                                    "wire_receipt":pin(leaf/(key+"_POINTS.json")),"fallback_receipt":pin(leaf/(key+"_LEGAL_062.json"))}
        audit.update(requests=actual,binding=bound)
        if arm=="A":
            need(all(pair["is_error"] and pair["body"].get("error")=="local_refine_operation_arguments_invalid"
                     and not pair["legacy_is_error"] for pair in actual.values()),"Actual A does not reproduce the original missing points request")
        else:
            need(all(not pair["is_error"] and "current_mark_readback" in pair["body"] and not pair["legacy_is_error"]
                     for pair in actual.values()), "Actual candidate did not carry accepted per-point data")
        audit.update(status="replay_verified",after=previous.unchanged(leaf,owner,registration,before,before_probe,"after_all_replays"))

    with patch.object(OLD,"scope_config",configure),patch.object(OLD,"stage",stage):
        actual=OLD.run_case(base/arm,row,arm="A",source_dir=source,expected_commit=commit,mode="read_only")
    good=actual["status"]=="replay_verified" and actual.get("gui_close",{}).get("status")=="pass"
    put(base/"RESULT.json",{"status":"pass" if good else "failed","ordinary":pin(base/arm/"RESULT.json"),"models":0,"fixture":fixture})
    return good


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=("replay",))
    p.add_argument("generation")
    p.add_argument("fixture",choices=tuple(GROUPS))
    p.add_argument("--arm",choices=("A","B"),default="A")
    p.add_argument("--source",type=Path,default=BASE)
    p.add_argument("--commit",default=BASE_COMMIT)
    p.add_argument("--foreground",action="store_true")
    o=p.parse_args()
    need(re.fullmatch(r"[a-z][a-z0-9_]+",o.generation) and (not o.foreground or o.fixture=="yanyite"),"Invalid exclusive owned case")
    raise SystemExit(0 if replay(o.generation,o.fixture,o.source,o.commit,arm=o.arm,foreground=o.foreground) else 1)
