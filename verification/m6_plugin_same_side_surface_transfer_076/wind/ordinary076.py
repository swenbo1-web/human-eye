"""Qualify the Wind historical read through ordinary production stdio and a private real Blender."""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns as now
import traceback
from unittest.mock import patch

from wind076 import HERE, RAW, load

sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_bilateral_change_evidence_053"))
import run053 as scene


SESSION="wind-same-side-076"
OP="measure_same_side_surface"
TOOL="human_eye_local_refine"
need,put,pin=scene.need,scene.put,scene.pin


def configure(leaf,_owner,_registration,content):
    base=content["local_refine"]
    keep={key:base[key] for key in ("session_id","workspace","input_blend","input_sha256","output_root")}
    content["local_refine"]={**keep,"registration":{},"same_side_review":load(RAW/"WIND_READ_CONFIG.json")}
    return content


def invoke(rpc,leaf,tag,args):
    start=now()
    result=rpc.rpc("tools/call",{"name":TOOL,"arguments":args})
    stop=now()
    body=next(block for block in result["content"] if block["type"]=="text")
    parsed=json.loads(body["text"])
    imgs=[{"bytes":len(png),"sha256":sha256(png).hexdigest()} for block in result["content"] if block["type"]=="image"
          for png in (b64decode(block["data"],validate=True),)]
    path=leaf/(tag+".json")
    record={"args":args,"value":parsed,"is_error":result["isError"],"images":imgs,"wall_ns":stop-start}
    put(path,record)
    return {"receipt":pin(path),**record}


def positive(leaf,info,identity):
    read_args={"op":OP,"session_id":SESSION}
    with scene.product.repair.r1.client(leaf/"production",info["ordinary_config"],identity) as rpc:
        tools=rpc.rpc("tools/list",{})["tools"]
        put(leaf/"ACTUAL_TOOL_CATALOG.json",tools)
        actual,=[tool for tool in tools if tool["name"]==TOOL]
        need(len(tools)==7 and actual["inputSchema"]["properties"]["op"]=={"const":OP},"Ordinary read-only registration missing")
        rows={"summary":invoke(rpc,leaf,"SUMMARY",read_args)}
        body=rows["summary"]["value"]
        need(not rows["summary"]["is_error"] and body["status"]=="assessed" and body["writes"]==0
             and not body["geometry_edit_authorized"] and body["transfer_status"]=="unknown","Same-side summary missing or overqualified")
        ref=body["assessment_ref"]
        for label,key in (("HORIZONTAL","horizontal"),("VERTICAL","vertical"),("OVERVIEW","original_views")):
            rows[key]=invoke(rpc,leaf,label,body["next_requests"][key])
        for key in ("horizontal","vertical"):
            need(not rows[key]["is_error"] and rows[key]["value"]["assessment_ref"]==ref
                 and len(rows[key]["value"]["sections"][key]["stations"])==57,"Bound detail did not preserve native registration")
        visual=rows["original_views"]
        needed=visual["value"]["originals_delivery"]["files"]
        need(not visual["is_error"] and len(visual["images"])==2 and
             {i["sha256"] for i in visual["images"]}=={i["sha256"] for i in needed} and
             {i["role"] for i in needed}=={"portrait","target_angle"},"Same actual full/original view payloads missing")
        rows["wrong_assessment"]=invoke(rpc,leaf,"WRONG_ASSESSMENT",{**read_args,"assessment_ref":ref.split(":")[0]+":"+"f"*64})
        rows["wrong_session"]=invoke(rpc,leaf,"WRONG_SESSION",{**read_args,"session_id":"elsewhere-076"})
        rows["forbidden_preview"]=invoke(rpc,leaf,"FORBIDDEN_PREVIEW",{**read_args,"op":"preview"})
        for key in ("wrong_assessment","wrong_session","forbidden_preview"):
            need(rows[key]["is_error"],f"Wrong identity or operation admitted: {key}")
        rows["repeat"]=invoke(rpc,leaf,"REPEAT_CURRENT",{**read_args,"assessment_ref":ref})
        repeat=rows["repeat"]["value"]
        need(not rows["repeat"]["is_error"] and repeat["sections"]==body["sections"] and repeat["assessment_ref"]==ref,
             "Ordinary repeat produced a different identity or measurements")
    for item in needed:
        need(pin(Path(item["path"]))["sha256"]==item["sha256"],"Ordinary original image did not persist after stdio exit")
    return rows,needed


def bad_history(leaf,info,identity):
    content=load(info["ordinary_config"])
    content.update(state_file=str(leaf/"wrong_source_state.json"),audit_file=str(leaf/"wrong_source_audit.jsonl"))
    content["local_refine"]["same_side_review"]["history"]["archive_sha256"]="0"*64
    invalid=leaf/"WRONG_HISTORY_CONFIG.json"
    put(invalid,content)
    with scene.product.repair.r1.client(leaf/"wrong_source_production",invalid,identity) as rpc:
        row=invoke(rpc,leaf,"WRONG_HISTORY",{"op":OP,"session_id":SESSION})
    need(row["is_error"],"Actual wrong history source returned actionable measurements")
    return row


def evaluate(manifest,leaf):
    started=now()
    declared_path=Path(manifest).resolve()
    declared=load(declared_path)
    source,product=Path(declared["path"]),declared["product"]
    identity=product["identity"]
    result={"status":"failure","source":pin(declared_path),"calls":{},"models":0,"writes_requested":0}
    try:
        with patch.multiple(scene,ROOT=RAW.parent,SESSION=SESSION), \
             patch.multiple(scene.product,ROOT=RAW.parent,SOURCE=source,SESSION=SESSION), \
             patch.multiple(scene.ordinary,ROOT=RAW.parent,SESSION=SESSION), \
             patch.object(scene.ordinary.PREV.STD,"ROOT",RAW.parent):
            scene.product.connect_helpers()
            need(scene.product.repair.verify_product(product["commit"])==product,"Product manifest identity changed")
            with scene.owned(leaf,"base","base",product,inlet=configure) as info:
                first=scene.native(info,"before")
                rows,pictures=positive(leaf,info,identity)
                rows["wrong_history"]=bad_history(leaf,info,identity)
                after=scene.native(info,"after")
                scene.ordinary.assert_same(first,after)
                need(first["scope"] is None and after["scope"] is None and not list((leaf/"delivery").glob("*.blend")),
                     "Read-only review created an editable scope or manuscript")
                result.update(calls=rows,originals=pictures,native_before=first,native_after=after,
                              config=pin(info["ordinary_config"]),status="verified")
    except Exception:
        result["exception"]=traceback.format_exc()
        print(result["exception"],flush=True)
    finally:
        leaf.mkdir(parents=True,exist_ok=True)
        result["wall_ns"]=now()-started
        close=leaf/"OWNER_EXIT.json"
        result["owner_exit"]=pin(close) if close.is_file() else None
        put(leaf/"RESULT.json",result)
    return result["status"]=="verified"


def missing(manifest,leaf):
    config=load(leaf/"LIVE_SAVED_053.json")
    owned=leaf/"missing_history_001"
    owned.mkdir(exist_ok=False)
    absent=owned/"deliberately_absent_history.json"
    config.update(state_file=str(owned/"STATE.json"),audit_file=str(owned/"AUDIT.jsonl"))
    config["local_refine"]["same_side_review"]["history"]["archive_path"]=str(absent)
    path=owned/"REJECT_CONFIG.json"
    put(path,config)
    cmd=[str(scene.product.BASE.PYTHON),"-B","-X","utf8","-m","human_eye_plugin.production_server","--config",str(path)]
    request=json.dumps({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26",
          "capabilities":{},"clientInfo":{"name":"Wind 076 missing source audit","version":"1"}}}).encode("utf-8")+b"\n"
    started=now()
    result=subprocess.run(cmd,cwd=load(manifest)["path"],input=request,capture_output=True,timeout=30,
                          creationflags=subprocess.CREATE_NO_WINDOW,check=False)
    outputs={name:owned/(name+".bin") for name in ("TX","RX","STDERR")}
    for name,bytes_ in zip(outputs,(request,result.stdout,result.stderr),strict=True):
        with outputs[name].open("xb") as sink: sink.write(bytes_)
    passed=result.returncode==2 and not result.stdout and absent.name.encode() in result.stderr and not absent.exists()
    put(owned/"RESULT.json",{"passed":passed,"exit_code":result.returncode,"wall_ns":now()-started,"command":cmd,
                           "outputs":{name:pin(p) for name,p in outputs.items()}})
    return passed


if __name__=="__main__":
    runner=missing if len(sys.argv)==4 and sys.argv[3]=="missing-history" else evaluate
    raise SystemExit(0 if runner(sys.argv[1],RAW/"ordinary"/sys.argv[2]) else 1)
