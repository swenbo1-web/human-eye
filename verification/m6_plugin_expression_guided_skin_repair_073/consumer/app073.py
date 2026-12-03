"""One natural 073 shading question through the actual seven-tool App."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from urllib.parse import unquote
from unittest.mock import patch

from PIL import Image
import relay073 as relay


HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/"shading"),
               str(HERE.parents[1]/"m6_plugin_coarse_eye_cause_071"/"consumer"),
               str(HERE.parents[1]/"m6_plugin_eye_local_shading_repair_069"/"consumer")]
import consumer069 as established
import consumer071 as previous
import run_shading073 as shading


ROOT = shading.ROOT.parent/"consumer"
SESSION = shading.SESSION
APP, ARCHIVE, SERVER, TOOL = established.APP,established.ARCHIVE,established.SERVER,established.TOOL
need, put, pin, read, stream = established.need,established.put,established.pin,established.read,established.stream
PROMPT = ("请看这份研究副本的两眼下方，有一处不自然的暗折。先确认位置和它是形状还是着色造成的。"
          "只在现有许可内、同一层皮肤上且证据足够时，试一笔可撤回的着色调整，保留眼睑和原有形状。"
          "给我同机位的全脸、斜侧和局部修前试稿图链接。看过同一稿且检查通过，可以选保留并另存研究副本。"
          "如果证据不足或调整不合适就停下或撤回，告诉我哪里还不确定。")


def operation(op, **fields):
    return {"op":op,"session_id":SESSION,**fields}


def preflight(ask, engineering):
    raw, optical = ask("APP_REAL_OVERVIEW",TOOL,operation("diagnose_visible_seam",pictures="overview"))
    need(optical["status"]=="no_signal" and not optical["candidates"] and optical["native_corner_followup"],
         "Ordinary App failed to return the current optical no-signal reply and native fallback")
    observed_media = {entry["sha256"]:entry["size"] for entry in established.media_parts(raw["content"])}
    need(observed_media == {row["sha256"]:(row["width"],row["height"]) for row in optical["images"]},
         "Ordinary App overview changed original PNG identity")
    _, discovery = ask("APP_CURRENT_DISCOVERY",TOOL,operation("assess_shading"))
    source, = discovery["next_observations"]
    _, observed = ask("APP_NATIVE_SOURCE",source["tool"],source["arguments"])
    _, assessed = ask("APP_CONFIRMED_CURRENT",TOOL,operation("assess_shading",region_ref=observed["region_ref"]))
    need(discovery["corner_evidence"]["write_permission"] is False and assessed["writes"]==0
         and assessed["safe_to_preview"] and assessed["next_requests"]["try_shading"]
         and assessed["shading"]==engineering["assessed"]["shading"],"App and real ordinary shading evidence differed")
    return {"optical_status":optical["status"],"ordinary_source_region":observed["region_ref"]["source_triangle_indices"],
            "original_overview":observed_media,"assessment_verified":True,"writes":0}


def exchanges(leaf):
    reads = []
    for wire in sorted((leaf/"service_wire").glob("*/IN.jsonl")):
        sent = {row["id"]:row["params"] for _,row in stream(wire) if row.get("method")=="tools/call"}
        for _,reply in stream(wire.with_name("OUT.jsonl")):
            request = sent.get(reply.get("id"))
            if request:
                content = reply.get("result") or {}
                reads.append((request,previous._body(content),content))
    return reads


def original_sources(leaf):
    originals, rendered, results = defaultdict(list), defaultdict(list), []
    delivery = (leaf/"delivery").resolve()
    for file in sorted((delivery/".local_refine_views").rglob("*.png")):
        rendered[pin(file)["sha256"]].append(file)
    for request,body,raw in exchanges(leaf):
        if not isinstance(body,dict):
            continue
        results.append((request,body))
        images = body.get("images",())
        links = {row["role"]:row["path"] for row in body.get("originals_delivery",{}).get("files",())}
        blocks = [part for part in raw.get("content",()) if part.get("type")=="image"]
        for photo,block in zip(images,blocks,strict=True):
            role = photo["role"]
            digest = sha256(b64decode(block["data"],validate=True)).hexdigest()
            declared = links.get(role) or photo.get("path")
            if declared:
                disk = Path(declared).resolve(strict=True)
            else:
                need(rendered[digest], "Native attachment has no matching captured render")
                disk = rendered[digest][0]
            need(disk.is_relative_to(delivery) and digest==photo["sha256"]==pin(disk)["sha256"],
                 "App picture did not come from the current owned ordinary route")
            originals[digest].append({"role":role,"size":[photo["width"],photo["height"]],"path":str(disk),
                       "op":request["arguments"].get("op"),"preview_ref":body.get("preview_ref"),
                       "declared_link":bool(declared),"sha256":digest})
    return originals,results


def model_receipts(leaf):
    originals,results = original_sources(leaf)
    wire = leaf/"app_protocol"
    times = {item["offset"]:item["at_ns"] for _,item in stream(wire/"RX_TIMES.jsonl")}
    actions, photos, measure, usage = [],[],[],[]
    for offset,frame in stream(wire/"RX.jsonl"):
        event, params = frame.get("method"),frame.get("params") or {}
        item = params.get("item") or {}
        at = times[offset]
        if event=="thread/tokenUsage/updated":
            usage.append({"at_ns":at,"usage":params.get("tokenUsage")})
        if event=="item/started" and item.get("type")=="mcpToolCall" and item.get("server")==SERVER:
            actions.append({"at_ns":at,"tool":item["tool"],"arguments":item.get("arguments")})
        if event!="rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output","function_call_output"}:
            continue
        blocks = item.get("output") or item.get("content") or []
        if not isinstance(blocks,list):
            continue
        for image in established.media_parts(blocks):
            actual = [entry for entry in originals.get(image["sha256"],()) if tuple(entry["size"]) == image["size"]]
            photos.append({"at_ns":at,"matching_native":actual,**image})
        for part in blocks:
            if not isinstance(part,dict) or not isinstance(part.get("text"),str):
                continue
            try:
                selected = json.loads(part["text"])
            except ValueError:
                continue
            for request,body in results:
                if selected == body:
                    measure.append({"at_ns":at,"call_id":item.get("call_id"),"tool":request["name"],
                       "op":request["arguments"].get("op"),"status":body.get("status"),
                       "preview_ref":body.get("preview_ref")})
                    break
    final = leaf/"turn_1/FINAL.txt"
    linked = {Path(entry["path"]).as_posix().casefold():entry
              for alternatives in originals.values() for entry in alternatives if entry["declared_link"]}
    opened = []
    if final.exists():
        for match in re.finditer(r"\[[^\]\n]+\]\(<?([^) >\r\n]+)>?\)",final.read_text(encoding="utf-8")):
            entry = linked.get(unquote(match[1]).replace("\\","/").casefold())
            if entry:
                with Image.open(entry["path"]) as image:
                    image.load()
                    need(list(image.size)==entry["size"],"Model's original image link does not open")
                opened.append({**entry,"openable":True})
    return {"model_tool_starts":actions,"model_origins":photos,"model_full_matching_text":measure,
            "usage":usage,"final_originals_reopened":opened}


def settle(leaf,ask,result):
    rows = exchanges(leaf)
    saves = [body for request,body,_ in rows if request["name"]==TOOL and request["arguments"].get("op")=="commit"
             and isinstance(body,dict) and body.get("status")=="saved"]
    need(len(saves)<=1,"More than one native model save")
    _, active = ask("POST_CURRENT_CUSTODY",TOOL,operation("assess_shading"))
    if active.get("preview_ref") and active.get("status")=="current_shading_trial":
        _, restored = ask("POST_WITHDRAW_UNSELECTED",TOOL,operation("revert",preview_ref=active["preview_ref"]))
        need(restored["exact_baseline_restored"],"Unselected shading draft has not been restored")
        result["unselected_model_trial_withdrawn_by_operator"] = True
    if saves:
        saved, = saves
        path = Path(saved["path"]).resolve(strict=True)
        need(path.is_relative_to((leaf/"delivery").resolve()) and pin(path)["sha256"]==saved["saved_sha256"],
             "Model save is not the owned native file")
        _, verified = ask("POST_COLD_VERIFY_MODEL_SELECTION",TOOL,operation("verify_delivery",operation_id=saved["operation_id"]))
        result.update(model_saved=pin(path),model_saved_receipt=saved,model_selection_reopen=verified)


def run(args):
    formal = args.phase=="formal"
    candidate = args.candidate.resolve(strict=True)
    gate = shading.ROOT/"ordinary"/"ordinary_001"/"face"/"RESULT.json"
    inputs = shading.ROOT/"intake_001"/"INPUTS.json"
    engineering=read(gate)
    frozen = read(gate.with_name("PLAN.json"))
    need(engineering["status"]=="saved_verified" and frozen["product"]==pin(candidate)
         and frozen["inputs"]==pin(inputs),"073 actual engineering did not qualify this exact App product and input")
    leaf = ROOT/args.generation/"s01"
    leaf.mkdir(parents=True,exist_ok=False)
    opened = ledger = app = None
    start = perf_counter_ns()
    result = {"status":"pending","inputs":pin(inputs),"engineering_gate":pin(gate),"candidate":pin(candidate),"calls":[],"turns_allowed":int(formal)}
    if formal:
        wanted = read(args.preflight)
        need(wanted["status"]=="preflight_pass" and wanted["count_actual_turns"]==0
             and wanted["candidate"]==pin(candidate) and wanted["inputs"]==pin(inputs),"Exact 073 ordinary App preflight is absent")
        put(ROOT/"FORMAL_CLAIM.json",{"preflight":pin(args.preflight),"candidate":pin(candidate),"prompt":PROMPT})
    engine = SimpleNamespace(ROOT=ROOT.parent,SESSION=SESSION,configure=shading.configure)
    try:
        with patch.object(established,"target",engine),patch.multiple(established,SLOTS={"s01":"face"},relay=relay), \
             established.owned(leaf,"s01",candidate,inputs) as (owner,source,product,config,subject):
            before = established.proof(owner,source,subject,leaf,"NATIVE_BEFORE_APP")
            try:
                work = leaf/"work"
                work.mkdir()
                binding, ledger = established.route(leaf,work,source,product,config,True)
                app = established.prior.earlier.prior.CounterApp(leaf,work,binding,ledger=ledger)
                opened,tools = established.prior.open_model(app,binding,leaf)
                result["opened"] = opened
                need(len(tools)==7 and set(tools[TOOL]["inputSchema"]["properties"]["op"]["enum"])==relay.READ|relay.MUTATE,
                     "Actual App catalogue is not the ordinary seven tools")
                relay.inherited.bind_operator(ledger,opened["thread_id"])

                def ask(tag,tool,parameters):
                    grant = relay.grant(ledger,tool,parameters)
                    raw = ARCHIVE.APP.old.invoke(app,opened,SERVER,tool,parameters,result["calls"])
                    body = previous._body(raw)
                    put(leaf/(tag+".json"),{"request":parameters,"grant":grant,"reply":raw,"body":body})
                    need(body is not None,f"Actual ordinary App request failed: {tag}")
                    return raw,body

                if formal:
                    need(read(Path(opened["catalog"]["path"]))==read(Path(wanted["opened"]["catalog"]["path"])),"App catalogue changed")
                    with patch.multiple(previous,PROMPT=PROMPT,relay=relay):
                        turn = previous.formal_turn(leaf,app,opened,ledger,tools,owner)
                    result.update(turn=pin(leaf/"turn_1/TURN.json"),turn_status=turn["status"])
                    settle(leaf,ask,result)
                    result["evidence"] = model_receipts(leaf)
                else:
                    result["preflight"] = preflight(ask,engineering)
                after = established.proof(owner,source,subject,leaf,"NATIVE_AFTER_APP")
                result["native_before"],result["native_after"] = before,after
                if not result.get("model_saved"):
                    need(before==after and not list((leaf/"delivery").glob("*.blend")),"Unselected operator geometry or file changed")
                result["status"] = ("answered" if result["turn_status"]=="pass" else "formal_terminal") if formal else "preflight_pass"
            finally:
                established.prior.earlier.close(leaf,app,ledger,result)
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        tx = leaf/"app_protocol/TX.jsonl"
        sent = [row["params"] for _,row in stream(tx) if row.get("method")=="turn/start"] if tx.exists() else []
        result["count_actual_turns"] = len(sent)
        need(len(sent)<=int(formal) and all(row["input"]==[{"type":"text","text":PROMPT,"text_elements":[]}]
               and row["model"]==previous.MODEL and row["effort"]==previous.EFFORT for row in sent),"Natural task changed or repeated")
        result["wall_ns"] = perf_counter_ns()-start
        put(leaf/"RESULT.json",result)
    print(result["status"],result.get("failure",""),flush=True)
    return result["status"] in {"preflight_pass","answered"} and "failure" not in result


if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("preflight","formal"))
    cli.add_argument("generation")
    cli.add_argument("--candidate",type=Path,required=True)
    cli.add_argument("--preflight",type=Path)
    raise SystemExit(0 if run(cli.parse_args()) else 1)
