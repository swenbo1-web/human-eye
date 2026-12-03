"""Zero-turn ordinary App qualification and one natural review per frozen 070 slot."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
from time import perf_counter_ns as now
import traceback
from unittest.mock import patch

import relay070 as relay

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "m6_plugin_eye_local_shading_repair_069" / "consumer")]
import consumer069 as established
from summarize069 import all_images, trace

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070") / "consumer"
APP, ARCHIVE, SERVER, TOOL = established.APP, established.ARCHIVE, established.SERVER, established.TOOL
MODEL, EFFORT, WINDOW_NS = established.MODEL, established.EFFORT, established.WINDOW_NS
need, read, put, pin, checked = established.need, established.read, established.put, established.pin, established.checked
media_parts, stream = established.media_parts, established.stream
SLOTS = {"s01": "yunhex_normal_only", "s02": "yunhex_lighting_only"}
PROMPT = ("请复核刚才登记的这块皮肤。它看起来像折进去，先说中心相对两端连起来的线往哪边、差多少，"
          "再说现在能判断这是形状、着色方向、光照，还是证据不足。请实际查看同一状态的大图。"
          "如果已经有试稿，就判断保留还是撤回，并按你的决定处理。保住后来加的表情，不要创建新试稿或保存文件。")


def pose(owner, leaf, subject, tag, *, local_corners=None):
    source = HERE / "native_pose070.py"
    mode = "prepare" if local_corners is not None else "snapshot"
    code = f"import runpy\nrunpy.run_path({str(source)!r}, run_name='__main__', " \
           f"init_globals={{'SUBJECT':{subject!r}, 'MODE':{mode!r}, 'LOCAL_CORNERS':{local_corners!r}}})\n"
    response = established.OLD.base.gui_qa(owner, tag, code, leaf)
    return json.loads(next(line.removeprefix("M6_PROOF=") for line in response.splitlines()
                           if line.startswith("M6_PROOF=")))


def assessment(ask, positive):
    _, discovery = ask("DISCOVER", TOOL, established.operation("assess_shading", {}))
    selected, = discovery["next_observations"]
    _, region = ask("CURRENT_SKIN", selected["tool"], selected["arguments"])
    _, measured = ask("CURRENT_SHAPE_AND_SHADING", TOOL,
                      established.operation("assess_shading", {"region_ref": region["region_ref"]}))
    chord = measured["shape"]["chord_comparison"]
    need(chord["direction"] == "outward" and chord["magnitude_mm"] > 0 and bool(chord["reference"])
         and bool(chord["coverage"]) and measured["shape"]["center_recess_mm"] < 0,
         "Actual Yunhex chord must retain its signed compatibility value and explicit outward reading")
    need(measured["writes"] == 0 and not measured["geometry_repaired"] and measured.get("shading"),
         "Assessment changed geometry or did not separate shape and shading")
    if not positive:
        need(measured["reason"] == "registered_shading_already_matches_reference" and not measured.get("next_requests"),
             "Real lighting control acquired a write allowance")
    return measured


def activate(leaf, ask, measured):
    need(measured["status"] == "assessed" and measured["safe_to_preview"], "Frozen positive cannot preview")
    _, trial = ask("OPERATOR_PREVIEW_HALF", TOOL, {**measured["next_requests"]["try_shading"], "amount": "half"})
    preview_ref = trial["preview_ref"]
    need(trial["checks"]["status"] == "pass" and not trial["geometry_repaired"], "Unsafe active preview")
    put(leaf / "FORMAL_ACTIVE_TRIAL.json", {"preview_ref": preview_ref, "operator_amount": "half",
                                           "provider_receipt": pin(leaf/"OPERATOR_PREVIEW_HALF.json")})
    return preview_ref


def verify_active_app(ask, trial, measured):
    _, current = ask("CURRENT_ACTIVE_TRIAL", TOOL, established.operation("assess_shading", {}))
    need(current["status"] == "current_shading_trial" and current["preview_ref"] == trial
         and current["shape"]["chord_comparison"] == measured["shape"]["chord_comparison"]
         and bool(current.get("shading")), "Normal discovery omitted the exact active draft or its directional metrics")
    photos = []
    for shot, required in (("complete", ("target_angle_before", "target_angle_preview")),
                           ("closeup", ("closeup_before", "closeup_preview"))):
        raw, view = ask("ORIGINALS_" + shot, TOOL,
                        established.operation("view_preview", {"preview_ref": trial, "view_set": shot}))
        photos.extend(established.paired_picture(view, raw, required))
    return photos


def model_receipts(leaf):
    provider = defaultdict(list)
    for op, body in established.service_calls(leaf):
        if op == "assess_shading" and body.get("shape") and body.get("shading"):
            provider[(body.get("preview_ref"), body.get("base_sha256", body.get("reason")))].append(body)
    shade_photos = defaultdict(list)
    for op, body in established.service_calls(leaf):
        if op == "view_preview":
            for row in body.get("images", []):
                proof = {key: row[key] for key in ("role", "width", "height", "preview_ref")}
                if proof not in shade_photos[row["sha256"]]:
                    shade_photos[row["sha256"]].append(proof)
    app = leaf / "app_protocol"
    clocks = {row["offset"]: row["at_ns"] for _, row in stream(app/"RX_TIMES.jsonl")}
    measures, photos, actions, usage = [], [], [], []
    for offset, row in stream(app/"RX.jsonl"):
        payload = row.get("params") or {}
        item = payload.get("item") or {}
        kind = row.get("method")
        at = clocks[offset]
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
            roles = shade_photos.get(image["sha256"], [])
            if roles:
                need(all(tuple(image["size"]) == (role["width"], role["height"]) for role in roles),
                     "App image departed from original native dimensions")
                photos.append({**image, "at_ns": at, "call_id": item.get("call_id"), "possible_roles": roles})
        for part in parts:
            if not isinstance(part, dict) or not isinstance(part.get("text"), str):
                continue
            try:
                body = json.loads(part["text"])
            except (ValueError, TypeError):
                continue
            if not isinstance(body, dict):
                continue
            identity = body.get("preview_ref"), body.get("base_sha256", body.get("reason"))
            previous = provider.get(identity, ())
            if body in previous:
                measures.append({"at_ns": at, "call_id": item.get("call_id"), "preview_ref": identity[0],
                                 "shape": body["shape"], "shading": body["shading"], "status": body["status"]})
    return {"actual_model_input_image_blocks": photos, "actual_model_input_two_native_measurements": measures,
            "actual_model_tool_starts": actions, "actual_usage_frames": usage}


def control_turn(leaf, app, ledger, opened, tools, owner):
    start = now()
    end = start + WINDOW_NS
    need(end + 20_000_000_000 < owner.deadline_ns, "Isolated owner is missing its usual App release window")
    relay.counter.bind_thread(ledger, opened["thread_id"])
    app.counter_bound = True
    APP.arm(ledger, start, end)
    relay.inherited.transition(ledger, "setup", "formal")
    try:
        return APP.ordinary_turn(app, opened["thread_id"], leaf, 1, PROMPT, end, {SERVER: set(tools)})
    finally:
        relay.inherited.transition(ledger, "formal", "post")


def case(leaf, slot, candidate, inputs, formal, preflight):
    leaf.mkdir(parents=True, exist_ok=False)
    started = now()
    record = {"status": "pending", "calls": [], "allowance": int(formal)}
    app = ledger = opened = None
    positive = slot == "s01"
    try:
        with established.owned(leaf, slot, candidate, inputs) as (owner, source, product, config, subject):
            try:
                lane = read(inputs)["cases"][SLOTS[slot]]
                owned_corners = lane["patches"][0]["permission"]["loops"]
                record["later_native_expression"] = pose(owner, leaf, subject, "ADD_NATIVE_EXPRESSION",
                                                          local_corners=owned_corners)
                before = pose(owner, leaf, subject, "NATIVE_BEFORE_TRIAL")
                work = leaf / "work"
                work.mkdir()
                binding, ledger = established.route(leaf, work, source, product, config, positive)
                app = established.prior.earlier.prior.CounterApp(leaf, work, binding, ledger=ledger)
                opened, tools = established.prior.open_model(app, binding, leaf)
                record["opened"] = opened
                need({"assess_shading","preview_shading"} <= set(tools[TOOL]["inputSchema"]["properties"]["op"]["enum"]),
                     "Normal App did not see registered shading operations")
                if preflight:
                    need(read(checked(preflight["opened"]["catalog"])) == read(checked(opened["catalog"])),
                         "Real App catalog differs from the zero-turn qualification")
                relay.inherited.bind_operator(ledger, opened["thread_id"])

                def ask(tag, tool, args):
                    grant = relay.grant(ledger, tool, args)
                    raw = ARCHIVE.APP.old.invoke(app, opened, SERVER, tool, args, record["calls"])
                    body = ARCHIVE.body(raw)
                    put(leaf/(tag+".json"), {"operator_grant": grant, "request": args, "reply": raw, "body": body})
                    need(not raw["isError"], f"Ordinary App scoped operation failed: {tag}")
                    return raw, body

                measured = assessment(ask, positive)
                trial = activate(leaf, ask, measured) if positive else None
                active = pose(owner, leaf, subject, "NATIVE_PREPARED_TRIAL")
                need(active["geometry"] == before["geometry"] and (active["shading"] != before["shading"]) == positive,
                     "Prepared trial did not preserve the actual expression or changed the control")
                if not formal:
                    record["preflight_originals"] = verify_active_app(ask, trial, measured) if trial else []
                    record["native_before_cleanup"] = "prepared_active" if trial else "unchanged_control"
                else:
                    turn = control_turn(leaf, app, ledger, opened, tools, owner)
                    record["turn"], record["turn_status"] = pin(leaf/"turn_1/TURN.json"), turn["status"]
                    record["actual_input_audit"] = model_receipts(leaf)
                    present = pose(owner, leaf, subject, "NATIVE_AFTER_MODEL_BEFORE_CLEANUP")
                    need(present["geometry"] == before["geometry"] and (present == before or present == active),
                         "Actual model changed the expression, geometry, or unauthorized shading")
                    record["native_before_cleanup"] = ("model_restored_base" if trial and present == before
                                                        else "prepared_active" if trial else "unchanged_control")
                if record["native_before_cleanup"] == "prepared_active":
                    _, restored = ask("OPERATOR_CLEANUP_REVERT", TOOL, established.operation("revert", {"preview_ref": trial}))
                    need(restored["exact_baseline_restored"], "Operator restore failed on its own persisted trial")
                after = pose(owner, leaf, subject, "NATIVE_AFTER_CLEANUP")
                need(after == before and not list((leaf/"delivery").glob("*.blend")), "Native source pose or no-save boundary failed")
                record.update(status="answered" if formal and record.get("turn_status") == "pass"
                              else "formal_terminal" if formal else "preflight_pass", native_exact_restored=True)
            except Exception:
                record["failure"] = traceback.format_exc()
            finally:
                try:
                    established.prior.earlier.close(leaf, app, ledger, record)
                except Exception:
                    record["close_failure"] = traceback.format_exc()
                if app and app.counter_error:
                    record["counter_failure"] = app.counter_error
                tx = leaf/"app_protocol/TX.jsonl"
                sends = [frame["params"] for _, frame in stream(tx) if frame.get("method") == "turn/start"] if tx.exists() else []
                record["count_actual_turns"] = len(sends)
                need(len(sends) <= int(formal), "Ordinary App initiated more than its authorized single prompt")
                if sends:
                    need(sends[0]["threadId"] == opened["thread_id"] and sends[0]["model"] == MODEL
                         and sends[0]["effort"] == EFFORT and
                         sends[0]["input"] == [{"type": "text", "text": PROMPT, "text_elements": []}],
                         "Natural App prompt did not match frozen text and original model")
    except Exception:
        record["ownership_failure"] = traceback.format_exc()
    finally:
        record["wall_ns"] = now() - started
        put(leaf/"RESULT.json", record)
    print(slot, record["status"], record.get("failure") or record.get("ownership_failure") or "", flush=True)
    return record


def summarize(generation):
    folder = ROOT / generation
    status = read(folder/"SUMMARY.json")
    for filename, collector in (("MODEL_EVIDENCE.json", trace), ("MODEL_ALL_IMAGES.json", all_images)):
        results = {}
        for slot, pinned in status["slots"].items():
            leaf = checked(pinned).parent
            if filename == "MODEL_EVIDENCE.json" or (leaf/"turn_1/TURN.json").exists():
                results[slot] = collector(leaf)
                if filename == "MODEL_EVIDENCE.json":
                    native = read(leaf/"RESULT.json")
                    results[slot].update(
                        native_before_operator_cleanup=native.get("native_before_cleanup"),
                        later_native_expression=native.get("later_native_expression"),
                        operator_cleanup=pin(leaf/"OPERATOR_CLEANUP_REVERT.json")
                        if (leaf/"OPERATOR_CLEANUP_REVERT.json").exists() else None,
                    )
        put(folder/filename, {"run": pin(folder/"SUMMARY.json"), "slots": results})


def run(args):
    import run070 as target

    with patch.object(established, "target", target), patch.multiple(
            established, ROOT=ROOT, PROMPT=PROMPT, SLOTS=SLOTS, relay=relay, case=case):
        return established.run(args)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "formal", "summarize"))
    cli.add_argument("generation")
    cli.add_argument("--candidate", type=Path)
    cli.add_argument("--inputs", type=Path)
    cli.add_argument("--preflight", type=Path)
    cli.add_argument("--engineering", type=Path)
    args = cli.parse_args()
    if args.phase == "summarize":
        summarize(args.generation)
    else:
        need(args.candidate and args.inputs and (args.phase != "formal" or (args.preflight and args.engineering)),
             "Actual candidate and lane pins required, plus both gates for a formal run")
        raise SystemExit(0 if run(args) else 1)
