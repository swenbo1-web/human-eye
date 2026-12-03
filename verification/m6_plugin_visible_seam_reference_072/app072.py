"""One normal read-only natural question per prequalified 072 asset."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import relay072 as relay
import run072 as target


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_coarse_eye_cause_071"/"consumer"))
import consumer071 as previous


ROOT = target.ROOT/"consumer"
OP = target.OP
TOOL, APP, ARCHIVE, SERVER = previous.TOOL,previous.APP,previous.ARCHIVE,previous.SERVER
established, stream = previous.established,previous.stream
need, put, read, pin = target.need,target.put,target.read,target.pin
PROMPT = ("两眼下方看起来不一样，帮我找哪里最不自然，给我当前正脸和你判断时看的斜侧局部原图。"
          "请说明具体是哪一处、现场能确认哪些因素、哪些还没分清。如果有证据支持在不碰眼睑的情况下"
          "让这片皮肤顺一点，告诉我接下来值得怎样验证。先只读，我看完再决定要不要动。")


def engine():
    return SimpleNamespace(ROOT=target.ROOT,SESSION=target.SESSION,old=target.earlier.old,
                           lane=target.lane,configure=target.earlier.configure)


def args_for(**options):
    return {"op":OP,"session_id":target.SESSION,**options}


def qualify(leaf,ask,pair):
    previous_result = read(Path(pair["ordinary"]["path"]))
    expected = previous_result["automatic"]
    raw, packet = ask("ORDINARY_APP_AUTO",TOOL,args_for(pictures="overview"))
    target.check(packet,raw)
    for key in ("status","source_geometry_sha256","current_front_sha256","same_state_changed_pixels"):
        need(packet[key] == expected[key],"App current source differs from ordinary qualification")
    fields = ("screen_side","image_box","strongest_edge","native_edge")
    need([[p[k] for k in fields] for p in packet["candidates"]] ==
         [[p[k] for k in fields] for p in expected["candidates"]],"App optical leads differ from ordinary source")
    registration = read(Path(pair["public"]["path"]))
    resolution = registration["cameras"]["front"]["full_resolution"]
    overview = target.earlier._frames(leaf,"overview",packet,raw,resolution)
    raw, detail = ask("ORDINARY_APP_CURRENT_PIXEL",TOOL,args_for(picture_ref=packet["picture_ref"],
                     pixel=pair["engineering_pixel"],pictures="detail"))
    target.check(detail,raw)
    point = detail["specified_native"]
    need(point["status"] == "paired" and point["write_permission"] is False
         and detail["picture_ref"] == packet["picture_ref"],"App specified image not bound to current native source")
    close = target.earlier._frames(leaf,"close",detail,raw,resolution)
    readback = point["next_read"]
    _, verified = ask("ORDINARY_APP_NATIVE",readback["tool"],readback["arguments"])
    need(verified["region_ref"]["source_triangle_indices"] == [point["source_triangle"]],
         "App native detail chose a different triangle")
    return {"overview":overview,"close":close,"ordinary_native_face":point["source_triangle"],
            "ordinary_auto_status":packet["status"]}


def provider(leaf):
    analyses, originals = defaultdict(list), defaultdict(list)
    for route in (leaf/"service_wire").glob("*/IN.jsonl"):
        requests = {row["id"]:row["params"] for _,row in stream(route) if row.get("method")=="tools/call"}
        for _,frame in stream(route.with_name("OUT.jsonl")):
            request = requests.get(frame.get("id"),{})
            if request.get("name") != TOOL or request["arguments"].get("op") not in relay.READS:
                continue
            raw = frame.get("result") or {}
            body = previous._body(raw)
            if not isinstance(body,dict) or "observation_ref" not in body or body.get("writes") != 0:
                continue
            arguments = request["arguments"]
            ref = body["observation_ref"]
            analyses[ref].append({"request":arguments,"result":body})
            links = {row["role"]:row for row in body.get("originals_delivery",{}).get("files",())}
            for photo,block in zip(body.get("images",()),raw["content"][1:],strict=True):
                digest = sha256(b64decode(block["data"],validate=True)).hexdigest()
                link = links[photo["role"]]
                path = Path(link["path"])
                need(digest==photo["sha256"]==pin(path)["sha256"] and path.is_relative_to(leaf/"delivery"),
                     "App original link and actual native PNG disagree")
                originals[digest].append({"request":arguments.get("pictures","none"),"observation_ref":ref,
                      "role":photo["role"],"size":[photo["width"],photo["height"]],"link":link,"pin":pin(path)})
    return analyses,originals


def run_slot(leaf,slot,candidate,pair,*,formal,preflight=None):
    leaf.mkdir(parents=True,exist_ok=False)
    began = perf_counter_ns()
    result = {"status":"pending","calls":[],"allowed_model_turns":int(formal)}
    opened = ledger = app = None
    try:
        with previous.owned(leaf,slot,candidate,pair) as (owner,source,product,config,subject):
            try:
                before = target.earlier.old.base.probe(owner,leaf,"NATIVE_BEFORE_APP",subject)
                work = leaf/"work"
                work.mkdir()
                with patch.object(established,"relay",relay):
                    binding,ledger = established.route(leaf,work,source,product,config,False)
                app = established.prior.earlier.prior.CounterApp(leaf,work,binding,ledger=ledger)
                opened,tools = established.prior.open_model(app,binding,leaf)
                result["opened"] = opened
                need(len(tools)==7 and set(tools[TOOL]["inputSchema"]["properties"]["op"]["enum"])==relay.READS,
                     "Actual ordinary App did not expose seam and geometry operations")
                relay.inherited.bind_operator(ledger,opened["thread_id"])
                if formal:
                    need(read(Path(opened["catalog"]["path"])) == read(Path(preflight["opened"]["catalog"]["path"])),
                         "The natural App catalogue changed since qualification")
                    turn = previous.formal_turn(leaf,app,opened,ledger,tools,owner)
                    result.update(turn_status=turn["status"],turn=pin(leaf/"turn_1/TURN.json"),
                                  actual_input_audit=previous.delivery(leaf))
                else:
                    def ask(tag,tool,args):
                        grant = relay.grant(ledger,tool,args)
                        raw = ARCHIVE.APP.old.invoke(app,opened,SERVER,tool,args,result["calls"])
                        view = previous._body(raw)
                        put(leaf/(tag+".json"),{"request":args,"grant":grant,"reply":raw,"body":view})
                        need(view is not None,f"App zero-turn read failed: {tag}")
                        return raw,view
                    result["preflight"] = qualify(leaf,ask,pair)
                after = target.earlier.old.base.probe(owner,leaf,"NATIVE_AFTER_APP",subject)
                need(before == after and not list((leaf/"delivery").glob("*.blend")),"Natural review exceeds read authority")
                result["native_exact_restored"] = True
                result["status"] = ("answered" if result["turn_status"]=="pass" else "formal_terminal") if formal else "preflight_pass"
            except Exception:
                result["failure"] = traceback.format_exc()
            finally:
                try:
                    established.prior.earlier.close(leaf,app,ledger,result)
                except Exception:
                    result["close_failure"] = traceback.format_exc()
                if app and app.counter_error:
                    result["counter_failure"] = app.counter_error
                tx = leaf/"app_protocol/TX.jsonl"
                sent = [row["params"] for _,row in stream(tx) if row.get("method")=="turn/start"] if tx.exists() else []
                result["count_actual_turns"] = len(sent)
                need(len(sent)<=int(formal) and all(row["input"]==[{"type":"text","text":PROMPT,"text_elements":[]}]
                      and row["model"]==previous.MODEL and row["effort"]==previous.EFFORT for row in sent),
                     "Natural prompt changed or repeated")
    except Exception:
        result["ownership_failure"] = traceback.format_exc()
    finally:
        result["wall_ns"] = perf_counter_ns()-began
        put(leaf/"RESULT.json",result)
    print(slot,result["status"],result.get("failure") or result.get("ownership_failure") or "",flush=True)
    return result


def run(args):
    formal = args.phase == "formal"
    fixed = read(args.gate)
    need(fixed["candidate"]==pin(args.candidate) and 1 <= len(fixed["slots"]) <= 2,"Unqualified 072 model plan")
    for pair in fixed["slots"].values():
        source = read(target.earlier.old.checked(pair["ordinary"]))
        need(source["status"]=="ordinary_verified" and source["runtime"]==fixed["candidate"]
             and source["approved"]==pair["public"] and source["no_scene_write"],"Ordinary proof does not bind frozen inputs")
    if formal:
        before = read(args.preflight)
        need(fixed["status"]=="eligible" and before["status"]=="pass" and before["gate"]==pin(args.gate)
             and before["actual_model_turns"]==0,"Unqualified real App preflight")
        put(ROOT/"FORMAL_CLAIM.json",{"gate":pin(args.gate),"preflight":pin(args.preflight),"prompt":PROMPT})
    folder = ROOT/args.generation
    folder.mkdir(parents=True,exist_ok=False)
    slots, total, accepted = {},0,True
    with patch.multiple(target.earlier,ROOT=target.ROOT,SESSION=target.SESSION), \
         patch.object(previous,"target",engine()), \
         patch.multiple(previous,ROOT=ROOT,PROMPT=PROMPT,provider=provider):
        for slot,pair in fixed["slots"].items():
            preflight = read(target.earlier.old.checked(before["slots"][slot])) if formal else None
            outcome = run_slot(folder/slot,slot,args.candidate,pair,formal=formal,preflight=preflight)
            slots[slot] = pin(folder/slot/"RESULT.json")
            total += outcome.get("count_actual_turns",0)
            accepted &= (outcome["status"] in {"preflight_pass","answered"}
                         and not (outcome.get("close_failure") or outcome.get("counter_failure") or outcome.get("ownership_failure")))
        put(folder/"SUMMARY.json",{"status":"pass" if accepted else "held","slots":slots,"actual_model_turns":total,
                                   "gate":pin(args.gate),"model":previous.MODEL,"effort":previous.EFFORT})
        if formal:
            previous.summarize(args.generation)
    return accepted


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("preflight","formal"))
    cli.add_argument("generation")
    cli.add_argument("--candidate",required=True,type=Path)
    cli.add_argument("--gate",required=True,type=Path)
    cli.add_argument("--preflight",type=Path)
    raise SystemExit(0 if run(cli.parse_args()) else 1)
