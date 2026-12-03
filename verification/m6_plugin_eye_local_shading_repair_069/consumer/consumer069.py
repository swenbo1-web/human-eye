"""One zero-turn ordinary App pair, then at most one natural question per isolated scene."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
from time import perf_counter_ns as now
import traceback

import relay069 as relay

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "m6_plugin_refine_active_draft_review_064"),
               str(HERE.parents[1] / "m6_plugin_eye_surface_reconstruction_066" / "vision")]
import run069 as target
import model064 as prior
from audit_vision066 import media_parts, stream

ROOT = target.ROOT / "consumer"
APP, ARCHIVE, SERVER, TOOL = prior.APP, prior.ARCHIVE, prior.SERVER, prior.TOOL
MODEL, EFFORT, CAP, WINDOW_NS = prior.MODEL, prior.EFFORT, prior.CAP, prior.WINDOW_NS
need, put, read, pin = target.need, target.put, target.read, target.pin
OLD, checked = target.old, target.old.checked
SLOTS = {"s01": "yunhex_normal_only", "s02": "yunhex_lighting_only"}
PROMPT = ("请看看已经登记的这块皮肤，明暗接缝像折进去一样。请先判断来自形状还是着色；"
          "有依据的话，只试一笔可撤回的着色修整。看大图后说明是否值得保留，不要另存。")


@contextmanager
def owned(leaf, slot, candidate, inputs):
    case = SLOTS[slot]
    product = read(candidate)
    OLD.ROOT, OLD.SESSION = target.ROOT, target.SESSION
    source = Path(product["path"])
    OLD.set_source(source)
    need(OLD.older.verify_product(product["product"]["commit"]) == product["product"], "Pinned 069 candidate changed")
    lane = read(inputs)["cases"][case]
    asset = checked(lane["asset"])
    gui = OLD.base.load_owner()
    gui.ASSET_SHAS = {lane["asset"]["sha256"]: case}
    support = gui.prepare()
    owner = gui.Owned(leaf / "native", lane["asset"], support,
                      {"cycle_id": target.ROOT.name, "status": "available", "token": leaf.parent.name+"_"+slot})
    subject = lane["registration"]["object_name"]
    try:
        OLD.base.gui_qa(owner, "HOST_ADMISSION", f"import bpy\no=bpy.context.scene.objects[{subject!r}]\n"
            "if o.mode != 'OBJECT':\n assert o==bpy.context.view_layer.objects.active\n bpy.ops.object.mode_set(mode='OBJECT')\n"
            "bpy.context.preferences.filepaths.use_auto_save_temporary_files=False\nprint(o.mode)\n", leaf)
        config = target.configure(leaf, owner, support, source, product["product"]["identity"], lane)
        yield owner, source, product, config, subject
    finally:
        put(leaf / "OWNER_EXIT.json", OLD.r1.closed_owner(owner))
        need(pin(asset) == lane["asset"], "Immutable source changed")


def proof(owner, source, subject, leaf, label):
    helper = str(source / "human_eye_plugin/local_refine_shading_native.py")
    text = OLD.base.gui_qa(owner, label, "import bpy, importlib.util, json\n"
        f"spec=importlib.util.spec_from_file_location('local_shading_proof',{helper!r})\n"
        "mod=importlib.util.module_from_spec(spec)\nspec.loader.exec_module(mod)\n"
        f"subject=bpy.context.scene.objects[{subject!r}]\n"
        "print('SIGNATURE='+json.dumps(mod.signature(subject)))\n", leaf)
    return json.loads(next(line.removeprefix("SIGNATURE=") for line in text.splitlines() if line.startswith("SIGNATURE=")))


def route(leaf, work, source, product, config, allow_preview):
    wire = leaf / "service_wire"
    wire.mkdir()
    ledger = APP.SERVICE.SETUP.new(leaf / "BUDGET.sqlite", leaf.name, CAP)
    relay.inherited.init(ledger)
    python = ARCHIVE.scene.product.BASE.PYTHON
    settings = leaf / "SERVICE_WIRE.json"
    put(settings, {"server": SERVER, "root": str(wire), "ledger": str(ledger), "cwd": str(source),
                   "downstream": [str(python), "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server",
                                  "--config", str(config)], "formal_preview_allowed": allow_preview,
                   "environment": {key:"1" for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                                                       "NUMEXPR_NUM_THREADS")}})
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": {SERVER: relay.command(work, settings, python)}, "ordinary": product["product"],
                  "scope": str(leaf), "config": pin(config)})
    return binding, ledger


def paired_picture(value, raw, required):
    need(value["status"] == "preview_view" and value["shape_unchanged_by_shading"], "No native same-draft images")
    images = value["images"]
    expected = {row["sha256"]:(row["width"],row["height"]) for row in images}
    blocks = {(entry["sha256"]):tuple(entry["size"]) for entry in media_parts(raw["content"])}
    need({row["role"] for row in images} >= set(required) and expected == blocks,
         "App image bytes/remapping differ from signed PNG sources")
    return [{key:row[key] for key in ("role","width","height","sha256","preview_ref")} for row in images]


def operation(lane, args):
    return {"session_id":target.SESSION, "op":lane, **args}


def direct_probe(ask, allow_preview):
    _, first = ask("DISCOVER", TOOL, operation("assess_shading", {}))
    source, = first["next_observations"]
    _, region = ask("CURRENT_SKIN", source["tool"], source["arguments"])
    _, measured = ask("CURRENT_SHAPE_AND_SHADING", TOOL, operation("assess_shading", {"region_ref":region["region_ref"]}))
    need(measured["writes"] == 0 and not measured["geometry_repaired"] and measured.get("shape")
         and measured.get("shading"), "No read-only separation of shape and shading")
    if not allow_preview:
        need(not measured.get("next_requests") and measured["reason"] == "registered_shading_already_matches_reference",
             "Matched direction control offered a write")
        return {"measurement": measured, "authorized_operator_trial": 0}
    need(measured["status"] == "assessed" and measured["safe_to_preview"], "Ordinary App cannot prepare current patch")
    _, trial = ask("OPERATOR_PREVIEW", TOOL, measured["next_requests"]["try_shading"])
    ref = trial["preview_ref"]
    need(trial["checks"]["status"] == "pass" and not trial["geometry_repaired"], "Unsafe actual preview")
    images = []
    for slot, required in (("complete", ("target_angle_before","target_angle_preview")),
                           ("closeup", ("closeup_before","closeup_preview"))):
        raw, report = ask("ORIGINALS_"+slot, TOOL, operation("view_preview", {"preview_ref":ref,"view_set":slot}))
        images += paired_picture(report, raw, required)
    _, returned = ask("OPERATOR_REVERT", TOOL, operation("revert", {"preview_ref":ref}))
    need(returned.get("exact_baseline_restored"), "Actual zero-model trial failed exact restore")
    return {"measurement": measured, "pictures": images, "authorized_operator_trial": 1, "revert": returned}


def service_calls(leaf):
    calls = []
    for incoming in (leaf / "service_wire").glob("*/IN.jsonl"):
        replies = {row["id"]: row for _,row in stream(incoming.with_name("OUT.jsonl"))
                   if "id" in row and "method" not in row}
        for _, req in stream(incoming):
            if req.get("method") != "tools/call" or req["id"] not in replies:
                continue
            result = replies[req["id"]].get("result") or {}
            if result.get("isError") or not result.get("content"):
                continue
            params = req["params"]
            try:
                body = ARCHIVE.body(result)
            except (AttributeError, ValueError, KeyError, TypeError):
                continue
            if params["name"] == TOOL and isinstance(body, dict):
                calls.append((params["arguments"]["op"], body))
    return calls


def natural_read(leaf):
    provider = service_calls(leaf)
    measures = {v.get("base_sha256", v.get("reason")):v for op,v in provider if op == "assess_shading" and v.get("shape")}
    pictures = {pic["sha256"]:pic for op,v in provider if op == "view_preview" for pic in v.get("images", [])}
    app = leaf / "app_protocol"
    clocks = {row["offset"]:row["at_ns"] for _,row in stream(app / "RX_TIMES.jsonl")}
    layers, media, tokens, actions = [], [], [], []
    for at, row in stream(app / "RX.jsonl"):
        meta = row.get("params") or {}
        item = meta.get("item") or {}
        kind = row.get("method")
        if kind == "thread/tokenUsage/updated":
            tokens.append({"at_ns":clocks[at],"usage":meta.get("tokenUsage"),"turn_id":meta.get("turnId")})
        if kind == "item/started" and item.get("type") == "mcpToolCall" and item.get("server") == SERVER:
            actions.append({"at_ns":clocks[at],"name":item.get("tool"),"arguments":item.get("arguments")})
        if kind != "rawResponseItem/completed" or item.get("type") not in {"custom_tool_call_output","function_call_output"}:
            continue
        parts = item.get("output") or item.get("content") or []
        if not isinstance(parts, list):
            continue
        for pic in media_parts(parts):
            match = pictures.get(pic["sha256"])
            if match:
                need(tuple(pic["size"]) == (match["width"],match["height"]), "Original image changed dimensions in model input")
                media.append({"at_ns":clocks[at],"call_id":item.get("call_id"),"role":match["role"],**pic})
        content = " ".join(block.get("text","") for block in parts if isinstance(block,dict) and isinstance(block.get("text",""),str))
        for unique, evidence in measures.items():
            if unique and unique in content and "angular_error_max_deg" in content and "center_recess_mm" in content:
                layers.append({"at_ns":clocks[at],"call_id":item.get("call_id"),"shape":evidence["shape"],
                               "shading":evidence["shading"],"identity":unique})
    return {"actual_model_input_image_blocks":media,"actual_model_input_two_native_measurements":layers,
            "actual_model_tool_starts":actions,"actual_usage_frames":tokens}


def case(leaf, slot, candidate, inputs, formal, preflight):
    leaf.mkdir(parents=True, exist_ok=False)
    rec = {"status":"pending","calls":[],"allowance":int(formal)}
    app = ledger = opened = None
    start = now()
    try:
        with owned(leaf, slot, candidate, inputs) as (owner, source, product, cfg, subject):
            try:
                work = leaf / "work"
                work.mkdir()
                allow_preview = slot == "s01"
                binding, ledger = route(leaf, work, source, product, cfg, allow_preview)
                app = prior.earlier.prior.CounterApp(leaf, work, binding, ledger=ledger)
                opened, tools = prior.open_model(app, binding, leaf)
                rec["opened"] = opened
                need({"assess_shading","preview_shading"} <= set(tools[TOOL]["inputSchema"]["properties"]["op"]["enum"]),
                     "Ordinary App did not receive shading operations")
                old = read(checked(preflight["opened"]["catalog"])) if preflight else None
                need(old is None or old == read(checked(opened["catalog"])),
                     "Natural context got a different tool catalogue")
                relay.inherited.bind_operator(ledger, opened["thread_id"])
                before = proof(owner, source, subject, leaf, "NATIVE_ORIGINAL")
                def ask(label, tool, args):
                    permit = relay.grant(ledger, tool, args)
                    raw = ARCHIVE.APP.old.invoke(app, opened, SERVER, tool, args, rec["calls"])
                    body = ARCHIVE.body(raw)
                    put(leaf / (label+".json"), {"operator_grant":permit,"request":args,"body":body,"reply":raw})
                    need(not raw["isError"], f"Ordinary App scoped operation failed: {label}")
                    return raw, body
                if not formal:
                    rec["preflight"] = direct_probe(ask, allow_preview)
                else:
                    started = now()
                    end = started + WINDOW_NS
                    need(end+20_000_000_000 < owner.deadline_ns, "Actual isolated Blender window too short")
                    relay.counter.bind_thread(ledger, opened["thread_id"])
                    app.counter_bound = True
                    APP.arm(ledger, started, end)
                    relay.inherited.transition(ledger, "setup", "formal")
                    turn = APP.ordinary_turn(app, opened["thread_id"], leaf, 1, PROMPT, end, {SERVER:set(tools)})
                    rec["turn"] = pin(leaf / "turn_1/TURN.json")
                    rec["turn_status"] = turn["status"]
                    relay.inherited.transition(ledger, "formal", "post")
                    active = None
                    for op, body in service_calls(leaf):
                        if op == "preview_shading" and body.get("status") == "previewed":
                            active = body["preview_ref"]
                        elif op == "revert" and body.get("exact_baseline_restored"):
                            active = None
                    if active:
                        _, reverted = ask("OPERATOR_CLEANUP_REVERT", TOOL, operation("revert", {"preview_ref":active}))
                        need(reverted["exact_baseline_restored"], "Unsaved model trial cleanup changed prior state")
                    rec["actual_input_audit"] = natural_read(leaf)
                after = proof(owner, source, subject, leaf, "NATIVE_AFTER")
                need(before == after and not list((leaf/"delivery").glob("*.blend")), "Original state or no-save boundary failed")
                rec.update(status="answered" if formal else "preflight_pass", native_exact_restored=True)
            except Exception:
                rec["failure"] = traceback.format_exc()
            finally:
                try:
                    prior.earlier.close(leaf, app, ledger, rec)
                except Exception:
                    rec["close_failure"] = traceback.format_exc()
                if app and app.counter_error:
                    rec["counter_failure"] = app.counter_error
                tx = leaf / "app_protocol/TX.jsonl"
                sent = [frame["params"] for _,frame in stream(tx) if frame.get("method") == "turn/start"] if tx.exists() else []
                rec["count_actual_turns"] = len(sent)
                need(len(sent) <= int(formal), "Actual prompts exceeded original sample")
                if sent:
                    need(sent[0]["threadId"] == opened["thread_id"] and sent[0]["model"] == MODEL
                         and sent[0]["effort"] == EFFORT and sent[0]["input"] == [{"type":"text","text":PROMPT,"text_elements":[]}],
                         "Natural prompt differed from frozen text")
    except Exception:
        rec["ownership_failure"] = traceback.format_exc()
    finally:
        rec["wall_ns"] = now()-start
        put(leaf / "RESULT.json", rec)
    print(slot, rec["status"], rec.get("failure") or rec.get("ownership_failure") or "", flush=True)
    return rec


def run(args):
    formal = args.phase == "formal"
    folder = ROOT / args.generation
    folder.mkdir(parents=True, exist_ok=False)
    plan = {"candidate":pin(args.candidate), "input_freeze":pin(args.inputs), "order":SLOTS, "prompt":PROMPT,
            "model":MODEL,"effort":EFFORT,"call_cap":CAP,"turn_window_ns":WINDOW_NS}
    admission = {}
    if formal:
        preflight, engineering = read(args.preflight), read(args.engineering)
        need(preflight["status"]=="pass" and preflight["plan"]==plan and engineering["status"]=="pass",
             "Real App preflight and ordinary visual/geometry acceptance are required")
        for name in SLOTS:
            admission[name] = read(checked(preflight["slots"][name]))
        put(ROOT / "FORMAL_CLAIM.json", {"plan":plan,"formal_generation":args.generation,
            "preflight":pin(args.preflight),"engineering":pin(args.engineering)})
    put(folder / "PLAN.json", plan)
    results = {}
    for slot in SLOTS:
        rec = case(folder/slot, slot, args.candidate, args.inputs, formal, admission.get(slot))
        results[slot] = pin(folder/slot/"RESULT.json")
        if rec["status"] == "pending" or not rec.get("native_exact_restored") or rec.get("close_failure"):
            break
    ok = len(results) == len(SLOTS) and all(read(checked(record))["status"] in {"answered","preflight_pass"} for record in results.values())
    put(folder / "SUMMARY.json", {"status":"pass" if ok else "held", "plan":plan,"slots":results,
        "unlaunched":[name for name in SLOTS if name not in results],
        "actual_model_turns":sum(read(checked(record)).get("count_actual_turns", 0) for record in results.values())})
    return ok


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "formal"))
    cli.add_argument("generation")
    cli.add_argument("--candidate", type=Path,required=True)
    cli.add_argument("--inputs",type=Path,required=True)
    cli.add_argument("--preflight",type=Path)
    cli.add_argument("--engineering",type=Path)
    opts = cli.parse_args()
    need(opts.phase == "preflight" or (opts.preflight and opts.engineering), "Formal run needs both pinned gates")
    raise SystemExit(0 if run(opts) else 1)
