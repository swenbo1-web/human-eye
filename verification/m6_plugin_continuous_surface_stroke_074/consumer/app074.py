"""Replay 073 app requests, qualify 074 zero-turn, then admit one shading question."""
from argparse import ArgumentParser
from pathlib import Path
import json
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import unquote

from PIL import Image

import history074 as history
import relay074 as relay


ROOT = history.ROOT
previous, need, pin, read, put = history.previous, history.need, history.pin, history.read, history.put
host, staging, model = previous.established, previous.shading, previous.previous
APP, ARCHIVE, SERVER, TOOL = previous.APP, previous.ARCHIVE, previous.SERVER, previous.TOOL
SESSION, operation, stream = previous.SESSION, previous.operation, previous.stream
PROMPT = ("请看这份研究副本的两眼下方，有一处明暗折痕。找出是哪一层、判断它更像形状还是着色问题。"
          "证据支持时，你可以在现有许可内对同一层试一笔可撤回调整，保留下睑和原有形状。"
          "请实际看同一稿的高清局部修前修后、斜侧和整脸，再决定保留还是撤回。"
          "若决定保留，可另存并核实研究副本确实能重开，把可以打开的图和文件给我。"
          "也请说清中心相对周围是向里还是向外、边缘有什么变化、哪些地方保持；不知道就指出依据的限制。")
DECISION = ["closeup_before", "closeup_preview", "target_angle_preview", "portrait_preview"]


def native_measurement(ask):
    _, discovered = ask("FIND_CURRENT_SKIN", TOOL, operation("assess_shading"))
    loc, = discovered["next_observations"]
    _, observed = ask("OBSERVE_CURRENT_SKIN", loc["tool"], loc["arguments"])
    _, measured = ask("ASSESS_CURRENT_SKIN", TOOL, operation("assess_shading", region_ref=observed["region_ref"]))
    need(measured["status"]=="assessed" and measured["writes"]==0 and measured["safe_to_preview"]
         and measured["shape"]["chord_comparison"]["direction"]=="outward"
         and measured["shape"]["target_depth_mm"] is None, "Actual current registered skin assessment failed")
    return measured


def compare_bytes(raw, body):
    photos = host.media_parts(raw["content"])
    measurements = [(x["sha256"], x["size"]) for x in photos]
    expected = [(x["sha256"], (x["width"], x["height"])) for x in body["images"]]
    need(measurements == expected, "Native and actual App PNGs differ")
    return {row["role"]: row for row in body["images"]}


def replay(ask, history_proof):
    measured = native_measurement(ask)
    _, trial = ask("REPLAY_HALF_DRAFT_073", TOOL, {**measured["next_requests"]["try_shading"],"amount":"half"})
    ref = trial["preview_ref"]
    recorded = []
    for old in history_proof["073"]["calls_to_replay"]:
        args = {**old["arguments"], "preview_ref":ref}
        raw, body = ask("REPLAY_073_"+args["view_set"], TOOL, args)
        rows = compare_bytes(raw,body)
        need({role:{key:item[key] for key in ("sha256","width","height")} for role,item in rows.items()}
             == old["image_rows"] and not body.get("originals_delivery"), "Real replay differs from 073 service payload")
        recorded.append({"arguments":args,"native_roles":list(rows),"openable_current_links":0})
    _, restored = ask("REPLAY_EXACT_RESTORE", TOOL, operation("revert",preview_ref=ref))
    need(restored["exact_baseline_restored"],"Legacy replay did not restore")
    return {"pictures":recorded,"roi_normal_protection":trial["checks"],"restored":restored}


def open_originals(body, scope):
    document = body["originals_delivery"]
    need(document["status"] == "complete", "No safe original image delivery")
    files = document["files"]
    need(document["preview_ref"] == body["preview_ref"]
         and document["preview_render_state_sha256"] == body["preview_render_state_sha256"]
         and [row["role"] for row in files] == DECISION, "Current original roles or identity differ")
    photos = {photo["role"]:photo for photo in body["images"]}
    for row in files:
        photo = photos[row["role"]]
        path = Path(row["path"]).resolve(strict=True)
        need(path.is_relative_to(scope) and photo["role"]==row["role"] and photo["state"]==row["state"]
             and unquote(row["markdown_link"].split("](",1)[1][:-1]) == path.as_posix()
             and pin(path)["sha256"]==photo["sha256"]==row["sha256"], "Current file does not open its identified PNG")
        with Image.open(path) as image:
            image.load()
            need(image.size==(photo["width"],photo["height"]), "Current file lost original resolution")
    return files


def candidate_preflight(leaf, ask):
    measured = native_measurement(ask)
    _, trial = ask("PREVIEW_QUALIFIED_DRAFT", TOOL, {**measured["next_requests"]["try_shading"],"amount":"full"})
    ref = trial["preview_ref"]
    look = trial["next_requests"]["look_for_decision"]
    _, no_images = ask("REVIEW_WITHOUT_IMAGES",TOOL,trial["next_requests"]["review"])
    need("save_if_selected" not in no_images["next_requests"], "Review reported a usable save before issuing pictures")
    bypass = operation("commit",preview_ref=ref,review_ref=no_images["review_ref"],
                       operation_id="074-denied-missing-images",delivery="save_copy_and_reopen")
    denied,_ = ask("DENY_SAVE_WITHOUT_IMAGES",TOOL,bypass,accepted=False)
    need("reviewed_oblique_and_closeup_not_delivered" in denied["content"][0]["text"]
         and not list((leaf/"delivery").glob("*.blend")), "Missing images did not fail at the native gate")
    obsolete,_ = ask("DENY_FOREIGN_DRAFT",TOOL,{**look,"preview_ref":"local-refine-shading-preview:unknown"},accepted=False)
    need("preview_expired" in obsolete["content"][0]["text"], "Unbound draft unexpectedly generated photographs")
    raw, captured = ask("FIRST_FULL_DECISION_IMAGES",TOOL,look)
    rows = compare_bytes(raw,captured)
    links = open_originals(captured,(leaf/"delivery").resolve())
    need(list(rows)==DECISION and captured["preview_ref"]==ref
         and captured["decision_evidence"]["center_relative_to_observed_same_skin_endpoint_chord"]=="outward"
         and captured["decision_evidence"]["ideal_depth"]=="unknown"
         and captured["decision_evidence"]["protected_encoding_and_evaluation_exact"], "Decision body contradicted actual mesh or readout")
    repeated_raw, repeated = ask("REUSE_EXACT_DECISION_IMAGES",TOOL,look)
    repeated_links = open_originals(repeated,(leaf/"delivery").resolve())
    need(compare_bytes(repeated_raw,repeated)==rows and repeated["render_process"] is None
         and repeated["originals_delivery"]["reused_files"]==len(DECISION)
         and [x["path"] for x in links]==[x["path"] for x in repeated_links], "Repeated image review rendered again or changed files")
    _, reviewed = ask("REVIEW_AFTER_ACTUAL_IMAGES", TOOL, captured["next_requests"]["review"])
    choice=reviewed["next_requests"]["save_if_selected"]
    _, saved=ask("SAVE_EXPLICITLY_SELECTED_FOR_PREFLIGHT",TOOL,choice)
    _, verified=ask("ZERO_TURN_VERIFY_SAVED_FILE",TOOL,saved["next_requests"]["verify_saved"])
    need(saved["status"]=="saved" and verified["verified"] and not verified["verification_cache_hit"]
         and verified["saved_file"]["sha256"] == saved["saved_sha256"] and "markdown_link" in verified
         and verified["save_receipt"]["preview_ref"]==ref, "Independent Blender did not read the selected original state")
    return {"selected_preview": ref, "native_checks": trial["checks"], "decision_paths":links,
            "verification":verified, "images_after_save_unchanged":open_originals(captured,(leaf/"delivery").resolve())==links}


def frozen():
    root = ROOT/"FORMAL_PLAN.json"
    expected = {"prompt":PROMPT,"model":model.MODEL,"reasoning":model.EFFORT,
                "max_business_calls":12,"max_turn_ns":300_000_000_000,"max_turns":1}
    if not root.exists():
        put(root,expected)
    need(read(root)==expected and host.CAP==12 and model.WINDOW_NS==expected["max_turn_ns"],"Frozen natural task changed")
    return pin(root)


def settle_actual(leaf, ask, result):
    rows = previous.exchanges(leaf)
    restored = next((body for req,body,_ in rows if req["arguments"].get("op")=="revert"
                     and isinstance(body,dict) and body.get("status")=="reverted"),None)
    result["model_explicit_revert"] = restored
    need(restored is None or restored["exact_baseline_restored"], "Model withdrawal failed native restoration")
    previous.settle(leaf,ask,result)


def catalogue(properties, phase):
    return (set(properties["op"]["enum"]) == relay.READ|relay.MUTATE
            and ("decision" in properties["view_set"]["enum"]) == (phase!="legacy"))


def run(args):
    formal = args.phase=="formal"
    candidate = args.product.resolve(strict=True)
    inputs = staging.ROOT/"intake_001/INPUTS.json"
    history_pin = getattr(args,"history",history.ROOT/"HISTORICAL_IMAGE_HANDOFF.json")
    archived = read(history_pin)
    leaf = ROOT/args.generation/"s01"
    leaf.mkdir(parents=True,exist_ok=False)
    result = {"status":"pending","calls":[], "candidate":pin(candidate), "inputs":pin(inputs), "historical":pin(history_pin),
              "plan":frozen(), "phase":args.phase, "turns_allowed":int(formal)}
    if args.phase=="legacy":
        need(archived["073"]["product"]==pin(candidate),"Replay requires exact 073 product")
    if formal:
        gate = read(args.preflight)
        base = read(args.legacy)
        need(gate["status"]=="preflight_pass" and gate["candidate"]==pin(candidate) and gate["inputs"]==pin(inputs)
             and base["status"]=="legacy_replay_pass" and gate["count_actual_turns"]==base["count_actual_turns"]==0
             and args.confirm_frozen, "Exact candidate preflight or inherited ordinary replay is missing")
        put(ROOT/"FORMAL_CLAIM.json", {"plan":result["plan"],"legacy":pin(args.legacy),"preflight":pin(args.preflight),
                                      "product":pin(candidate)})
    engine = SimpleNamespace(ROOT=ROOT.parent,SESSION=SESSION,configure=staging.configure)
    app=ledger=None
    start = perf_counter_ns()
    try:
        with patch.object(host,"target",engine), patch.multiple(host,SLOTS={"s01":"face"},relay=relay), \
             host.owned(leaf,"s01",candidate,inputs) as (owner,source,product,config,subject):
            before = host.proof(owner,source,subject,leaf,"NATIVE_BEFORE_APP")
            result["native_before"] = before
            try:
                work=leaf/"work"
                work.mkdir()
                binding,ledger=host.route(leaf,work,source,product,config,formal)
                app=host.prior.earlier.prior.CounterApp(leaf,work,binding,ledger=ledger)
                opened,tools=host.prior.open_model(app,binding,leaf)
                result["opened"]=opened
                input_schema=tools[TOOL]["inputSchema"]["properties"]
                need(len(tools)==7 and catalogue(input_schema,args.phase),
                     "Actual App does not expose the expected seven-tool native directory")
                relay.inherited.bind_operator(ledger,opened["thread_id"])

                def ask(tag,tool,params,*,accepted=True):
                    grant=relay.grant(ledger,tool,params)
                    raw=ARCHIVE.APP.old.invoke(app,opened,SERVER,tool,params,result["calls"])
                    body=model._body(raw)
                    put(leaf/(tag+".json"),{"request":params,"grant":grant,"reply":raw,"body":body})
                    need((body is not None and not raw["isError"]) if accepted else raw["isError"] is True,
                         "Unexpected downstream receipt at "+tag)
                    return raw,body

                if args.phase=="legacy":
                    result["replay"]=replay(ask,archived)
                elif args.phase=="preflight":
                    result["preflight"]=candidate_preflight(leaf,ask)
                else:
                    need(read(Path(opened["catalog"]["path"]))==read(Path(gate["opened"]["catalog"]["path"])),
                         "Actual formal directory changed from ordinary preflight")
                    with patch.multiple(model,PROMPT=PROMPT,relay=relay):
                        turn=model.formal_turn(leaf,app,opened,ledger,tools,owner)
                    result.update(turn=pin(leaf/"turn_1/TURN.json"),turn_status=turn["status"])
                    settle_actual(leaf,ask,result)
                    result["receipt_evidence"] = previous.model_receipts(leaf)
                after=host.proof(owner,source,subject,leaf,"NATIVE_AFTER_APP")
                result["native_after"] = after
                if not result.get("preflight") and not result.get("model_saved"):
                    need(before==after and not list((leaf/"delivery").glob("*.blend")), "Unselected trial changed source files or live state")
            finally:
                host.prior.earlier.close(leaf,app,ledger,result)
        if args.phase=="legacy":
            result["status"]="legacy_replay_pass"
        elif args.phase=="preflight":
            direct=read(leaf/"FIRST_FULL_DECISION_IMAGES.json")["body"]
            final_paths=open_originals(direct,(leaf/"delivery").resolve())
            need([pin(x["path"])["sha256"] for x in final_paths] ==
                 [x["sha256"] for x in result["preflight"]["decision_paths"]],"Original links failed after Blender and App exit")
            result.update(status="preflight_pass", opened_after_exit=final_paths)
        else:
            result["status"]="terminal_actual_turn"
    except Exception:
        result["failure"]=traceback.format_exc()
    finally:
        wire=leaf/"app_protocol/TX.jsonl"
        sent=[row["params"] for _,row in stream(wire) if row.get("method")=="turn/start"] if wire.exists() else []
        result["count_actual_turns"]=len(sent)
        need(len(sent)<=int(formal) and all(row["input"]==[{"type":"text","text":PROMPT,"text_elements":[]}]
             and row["model"]==model.MODEL and row["effort"]==model.EFFORT for row in sent), "Natural task changed or repeated")
        result["wall_ns"]=perf_counter_ns()-start
        put(leaf/"RESULT.json",result)
    print(result["status"],result.get("failure",""),flush=True)
    return "failure" not in result


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("phase",choices=("legacy","preflight","formal"))
    cli.add_argument("generation")
    cli.add_argument("product",type=Path)
    cli.add_argument("--preflight",type=Path)
    cli.add_argument("--legacy",type=Path)
    cli.add_argument("--confirm-frozen",action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
