"""Use the normal seven-tool App to qualify and review the fixed 071 sources."""
import argparse
from base64 import b64decode
from collections import defaultdict
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import perf_counter_ns as now
import traceback
from urllib.parse import unquote
from unittest.mock import patch

import relay071 as relay

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "m6_plugin_eye_local_shading_repair_069" / "consumer")]
import consumer069 as established
import run071 as target
from summarize069 import trace, all_images

ROOT = target.ROOT / "consumer"
APP, ARCHIVE, SERVER, TOOL = established.APP, established.ARCHIVE, established.SERVER, established.TOOL
MODEL, EFFORT, CAP, WINDOW_NS = established.MODEL, established.EFFORT, established.CAP, established.WINDOW_NS
need, put, read, pin = target.need, target.put, target.read, target.pin
stream, media_parts = established.stream, established.media_parts
SLOTS = ("s01", "s02", "s03")
PROMPT = ("Blender 里两眼下方这块看起来不太平。请检查两侧，告诉我哪里最值得放大、画面在左还是右、"
          "有哪些实际依据，还有什么暂时分不清。请给我当前正脸和你用来判断的局部原图链接。"
          "只读检查，先别动模型；证据不够的地方就留着待查。")


def ready_plan(gate, candidate, *, formal):
    plan = read(gate)
    need(not formal or plan["status"] == "pass", "No independently accepted 071 engineering gate")
    need(set(plan["slots"]) == set(SLOTS), "The three protected natural slots must be fixed exactly once")
    result = {}
    for slot in SLOTS:
        data = plan["slots"][slot]
        public, ordinary = Path(data["public"]), Path(data["ordinary"])
        source = read(ordinary)
        need(source["status"] == "ordinary_verified" and source["no_scene_write"]
             and source["runtime"] == pin(candidate) and source["approved"] == pin(public),
             "Ordinary Blender/input/runtime gate did not match")
        arm, weights = source["arm"], source.get("weights")
        if weights:
            target.old.checked(weights)
        result[slot] = {"public": pin(public), "ordinary": pin(ordinary), "arm": arm, "weights": weights,
                        "expected": data.get("expected")}
    return {"candidate": pin(candidate), "slots": result, "order": list(SLOTS), "prompt": PROMPT,
            "model": MODEL, "effort": EFFORT, "call_cap": CAP, "turn_window_ns": WINDOW_NS}


@contextmanager
def owned(leaf, slot, runtime, chosen):
    product = read(runtime)
    old = target.old
    source = Path(product["path"])
    old.ROOT, old.SESSION = target.ROOT, target.SESSION
    old.set_source(source)
    need(old.older.verify_product(product["product"]["commit"]) == product["product"],
         "Candidate source changed")
    selected = old.checked(chosen["public"])
    weights = old.checked(chosen["weights"]) if chosen["weights"] else None
    lane = target.lane(selected, chosen["arm"], weights)
    asset = old.checked(lane["asset"])
    launcher = old.base.load_owner()
    launcher.ASSET_SHAS = {lane["asset"]["sha256"]: slot}
    support = launcher.prepare()
    owner = launcher.Owned(leaf/"native", lane["asset"], support,
                           {"cycle_id":target.ROOT.name, "status":"available", "token":leaf.parent.name+"-"+slot})
    subject = lane["registration"]["object_name"]
    try:
        old.base.gui_qa(owner, "ADMISSION", f"import bpy\n_o=bpy.context.scene.objects[{subject!r}]\n"
            "if _o.mode != 'OBJECT':\n assert _o==bpy.context.view_layer.objects.active\n"
            " bpy.ops.object.mode_set(mode='OBJECT')\n"
            "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(_o.type)\n", leaf)
        config = target.configure(leaf, owner, support, source, product["product"]["identity"], lane)
        yield owner, source, product, config, subject
    finally:
        put(leaf/"OWNER_EXIT.json", old.r1.closed_owner(owner))
        need(pin(asset) == lane["asset"], "Original asset changed")


def operation(**kwargs):
    return {"op": "diagnose_coarse_eye", "session_id": target.SESSION, **kwargs}


def check_diagnosis(body):
    candidates, coverage = body["candidates"], body["coverage"]
    need(body["status"] == "examined" and body["writes"] == 0 and 0 <= len(candidates) <= 3
         and bool(coverage) and body["observation_ref"].startswith("coarse-eye:")
         and all(row["write_permission"] is False and row["next_read"]["tool"] == "human_eye_scene_observe"
                 and row["side"] in {"screen_left","screen_right"} for row in candidates),
         "App did not receive the expected read-only coarse result")
    return body["observation_ref"]


def preflight(leaf, ask, chosen):
    _, measured = ask("COARSE", TOOL, operation())
    ref = check_diagnosis(measured)
    registered = read(target.old.checked(chosen["public"]))["cameras"]
    resolution = registered["front"]["full_resolution"]
    need(registered["oblique"]["full_resolution"] == resolution, "Registered picture sizes differ")
    historical = read(target.old.checked(chosen["ordinary"]))["diagnosis"]
    keys = ("source_geometry_sha256", "coverage", "candidates")
    # Refreshed camera/result refs and timers can change across owned instances.
    fields = ("index","side","source_triangle","source_polygon","patch_faces","area_px2","evidence","protection")
    def comparable(body):
        return [tuple(row[name] for name in fields) for row in body["candidates"]]
    need(all(measured[key] == historical[key] for key in keys[:2]) and comparable(measured) == comparable(historical),
         "Normal App diagnosis differs from the pre-model ordinary receipt")
    bundle = {"coarse": pin(leaf/"COARSE.json")}
    raw, overview = ask("OVERVIEW", TOOL, operation(pictures="overview"))
    need(check_diagnosis(overview) == ref, "Overview is not bound to the same read")
    bundle["overview"] = target._frames(leaf,"overview",overview,raw,resolution)
    if measured["candidates"]:
        first = measured["candidates"][0]
        follow = first["next_read"]
        _, native = ask("FIRST_NATIVE_FACE",follow["tool"],follow["arguments"])
        need(native["region_ref"]["source_triangle_indices"] == [first["source_triangle"]],
             "App's normal detail tool reached a different native triangle")
        raw, close = ask("DETAIL",TOOL,operation(pictures="detail",observation_ref=ref,candidate_index=first["index"]))
        need(check_diagnosis(close) == ref, "Comparison reached another subject or diagnosis")
        bundle["detail"] = target._frames(leaf,"detail",close,raw,resolution)
        bundle["native_detail"] = pin(leaf/"FIRST_NATIVE_FACE.json")
    return bundle


def _body(raw):
    if raw.get("isError") or not raw.get("content"):
        return None
    try:
        return ARCHIVE.body(raw)
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def provider(leaf):
    analyses, originals = defaultdict(list), defaultdict(list)
    for route in (leaf/"service_wire").glob("*/IN.jsonl"):
        requests = {row["id"]:row for _, row in stream(route) if row.get("method") == "tools/call"}
        for _, row in stream(route.with_name("OUT.jsonl")):
            if row.get("id") not in requests:
                continue
            request = requests[row["id"]]["params"]
            if request["name"] != TOOL or request["arguments"].get("op") != "diagnose_coarse_eye":
                continue
            raw = row.get("result") or {}
            result = _body(raw)
            if not isinstance(result, dict) or result.get("status") != "examined":
                continue
            check_diagnosis(result)
            ref = result["observation_ref"]
            mode = request["arguments"].get("pictures","none")
            analyses[ref].append({"request": request["arguments"], "result": result})
            linked = {row["role"]:row for row in result.get("originals_delivery", {}).get("files",[])}
            for image, block in zip(result.get("images",[]),raw["content"][1:],strict=True):
                raw_bytes = b64decode(block["data"],validate=True)
                digest = sha256(raw_bytes).hexdigest()
                link = linked[image["role"]]
                path = Path(link["path"])
                need(digest == image["sha256"] == pin(path)["sha256"]
                     and path.resolve().is_relative_to((leaf/"delivery").resolve()),
                     "Provider PNG or original link could not be independently re-bound")
                originals[digest].append({"request":mode, "observation_ref":ref,
                    "candidate_index":request["arguments"].get("candidate_index"), "role":image["role"],
                    "size":[image["width"],image["height"]], "link":link, "pin":pin(path)})
    return analyses, originals


def delivery(leaf):
    analyses, originals = provider(leaf)
    app = leaf / "app_protocol"
    times = {row["offset"]:row["at_ns"] for _,row in stream(app/"RX_TIMES.jsonl")}
    measures, photos, actions, usage = [], [], [], []
    for offset, row in stream(app/"RX.jsonl"):
        payload = row.get("params") or {}
        item = payload.get("item") or {}
        kind = row.get("method")
        at = times[offset]
        if kind == "thread/tokenUsage/updated":
            usage.append({"at_ns": at, "usage": payload.get("tokenUsage"), "turn_id": payload.get("turnId")})
        if kind == "item/started" and item.get("type") == "mcpToolCall" and item.get("server") == SERVER:
            actions.append({"at_ns": at, "name": item.get("tool"), "arguments": item.get("arguments")})
        if kind != "rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output","function_call_output"}:
            continue
        parts = item.get("output") or item.get("content") or []
        if not isinstance(parts, list):
            continue
        for image in media_parts(parts):
            matched = [role for role in originals.get(image["sha256"],()) if tuple(role["size"]) == tuple(image["size"])]
            if matched:
                photos.append({**image, "at_ns": at, "call_id": item.get("call_id"), "matching_originals": matched})
        for part in parts:
            if not isinstance(part, dict) or not isinstance(part.get("text"), str):
                continue
            try:
                body = json.loads(part["text"])
            except (ValueError, TypeError):
                continue
            if isinstance(body, dict):
                for match in analyses.get(body.get("observation_ref"), ()):
                    if body == match["result"]:
                        measures.append({"at_ns":at, "call_id":item.get("call_id"), **match})
                        break
    return {"actual_model_input_image_blocks":photos,"actual_model_input_two_native_measurements":measures,
            "actual_model_tool_starts":actions,"actual_usage_frames":usage}


def formal_turn(leaf, app, opened, ledger, tools, owner):
    submitted = now()
    deadline = submitted+WINDOW_NS
    need(deadline+20_000_000_000 < owner.deadline_ns,"Owner cannot cover the fixed formal duration")
    relay.counter.bind_thread(ledger, opened["thread_id"])
    app.counter_bound = True
    APP.arm(ledger, submitted, deadline)
    relay.inherited.transition(ledger,"setup","formal")
    try:
        return APP.ordinary_turn(app,opened["thread_id"],leaf,1,PROMPT,deadline,{SERVER:set(tools)})
    finally:
        relay.inherited.transition(ledger,"formal","post")


def case(leaf, slot, runtime, chosen, *, formal, admitted):
    leaf.mkdir(parents=True,exist_ok=False)
    began = now()
    result = {"status":"pending","calls":[],"allowed_model_turns":int(formal)}
    app = ledger = opened = None
    try:
        with owned(leaf,slot,runtime,chosen) as (owner,source,product,config,subject):
            try:
                before = target.old.base.probe(owner,leaf,"NATIVE_BEFORE_APP",subject)
                work = leaf/"work"
                work.mkdir()
                with patch.object(established,"relay",relay):
                    binding, ledger = established.route(leaf,work,source,product,config,False)
                app = established.prior.earlier.prior.CounterApp(leaf,work,binding,ledger=ledger)
                opened,tools = established.prior.open_model(app,binding,leaf)
                result["opened"] = opened
                need(len(tools) == 7 and tools[TOOL]["inputSchema"]["properties"]["op"] == {"const":"diagnose_coarse_eye"},
                     "Actual App catalog did not expose the open seven-tool 071 read-only product")
                if formal:
                    need(read(target.old.checked(admitted["opened"]["catalog"])) ==
                         read(target.old.checked(opened["catalog"])),"Formal App catalog differed from ordinary App preflight")
                relay.inherited.bind_operator(ledger, opened["thread_id"])

                def ask(tag, tool, args):
                    grant = relay.grant(ledger,tool,args)
                    raw = ARCHIVE.APP.old.invoke(app,opened,SERVER,tool,args,result["calls"])
                    view = _body(raw)
                    put(leaf/(tag+".json"),{"request":args,"grant":grant,"reply":raw,"body":view})
                    need(view is not None, f"Ordinary App preflight failed: {tag}")
                    return raw,view

                if not formal:
                    result["preflight"] = preflight(leaf,ask,chosen)
                else:
                    turn = formal_turn(leaf,app,opened,ledger,tools,owner)
                    result["turn_status"] = turn["status"]
                    result["turn"] = pin(leaf/"turn_1/TURN.json")
                    result["actual_input_audit"] = delivery(leaf)
                after = target.old.base.probe(owner,leaf,"NATIVE_AFTER_APP",subject)
                need(before == after and not list((leaf/"delivery").glob("*.blend")),"Natural read changed the live mesh or delivered a Blender file")
                result["native_exact_restored"] = True
                result["status"] = ("answered" if result["turn_status"] == "pass" else "formal_terminal") if formal else "preflight_pass"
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
                requests = [row["params"] for _,row in stream(tx) if row.get("method") == "turn/start"] if tx.exists() else []
                result["count_actual_turns"] = len(requests)
                need(len(requests) <= int(formal),"Actual model turns exceeded the original slot")
                if requests:
                    send, = requests
                    need(send["threadId"] == opened["thread_id"] and send["model"] == MODEL and send["effort"] == EFFORT
                         and send["input"] == [{"type":"text","text":PROMPT,"text_elements":[]}],
                         "Actual model, thread or natural instruction changed")
    except Exception:
        result["ownership_failure"] = traceback.format_exc()
    finally:
        result["wall_ns"] = now()-began
        put(leaf/"RESULT.json",result)
    print(slot,result["status"],result.get("failure") or result.get("ownership_failure") or "",flush=True)
    return result


def main(args):
    formal = args.phase == "formal"
    fixed = ready_plan(args.gate,args.candidate,formal=formal)
    admitted = {}
    if formal:
        previous = read(args.preflight)
        need(previous["status"] == "pass" and previous["plan"] == fixed
             and previous["actual_model_turns"] == 0,"071 lacks matching ordinary App qualification")
        admitted = {slot:read(target.old.checked(pinned)) for slot,pinned in previous["slots"].items()}
        put(ROOT/"FORMAL_CLAIM.json",{"gate":pin(args.gate),"preflight":pin(args.preflight),
                                     "generation":args.generation,"plan":fixed})
    folder = ROOT / args.generation
    folder.mkdir(parents=True,exist_ok=False)
    put(folder/"PLAN.json",fixed)
    results = {}
    total = 0
    for slot in SLOTS:
        done = case(folder/slot,slot,args.candidate,fixed["slots"][slot],formal=formal,admitted=admitted.get(slot))
        results[slot] = pin(folder/slot/"RESULT.json")
        total += done.get("count_actual_turns",0)
        if not done.get("native_exact_restored") or done.get("close_failure") or done.get("counter_failure"):
            break
    ok = len(results) == 3 and all(read(target.old.checked(value))["status"] in {"preflight_pass","answered"}
                                   for value in results.values())
    put(folder/"SUMMARY.json",{"status":"pass" if ok else "held","plan":fixed,"slots":results,
                               "unlaunched":[slot for slot in SLOTS if slot not in results],
                               "actual_model_turns":total})
    if formal:
        summarize(args.generation)
    return ok


def summarize(generation):
    leaf = ROOT/generation
    result = read(leaf/"SUMMARY.json")
    slots = {slot:target.old.checked(value).parent for slot,value in result["slots"].items()}
    audit = {slot:trace(parts) for slot,parts in slots.items()}
    for slot, parts in slots.items():
        final = parts/"turn_1/FINAL.txt"
        if not final.is_file():
            continue
        _, originals = provider(parts)
        issued = {Path(item["link"]["path"]).as_posix().casefold():item
                  for items in originals.values() for item in items}
        clickable = []
        for match in re.finditer(r"\[[^\]\n]+\]\(<?([^)>\r\n]+)>?\)",final.read_text(encoding="utf-8")):
            path = unquote(match.group(1)).replace("\\","/")
            registered = issued.get(path.casefold())
            if registered:
                clickable.append({"as_written":match.group(0),"native_product_original":registered})
        audit[slot]["confirmed_clickable_originals_in_final"] = clickable
    put(leaf/"MODEL_EVIDENCE.json",{"summary":pin(leaf/"SUMMARY.json"),"slots":audit})
    put(leaf/"MODEL_ALL_IMAGES.json",{slot:all_images(parts) for slot,parts in slots.items()
                                     if (parts/"turn_1/TURN.json").is_file()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("preflight","formal","summarize"))
    cli.add_argument("generation")
    cli.add_argument("--gate",type=Path)
    cli.add_argument("--candidate",type=Path)
    cli.add_argument("--preflight",type=Path)
    args = cli.parse_args()
    if args.phase == "summarize":
        summarize(args.generation)
    else:
        need(args.gate and args.candidate and (args.phase != "formal" or args.preflight),"Actual fixed gate inputs required")
        raise SystemExit(0 if main(args) else 1)
