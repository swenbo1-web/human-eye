"""Qualify the ordinary client and meter before the three fixed 079 sessions."""
from argparse import ArgumentParser
from pathlib import Path
import re
import sys
from threading import RLock
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_bound_reference_to_preview_078" / "consumer"))
import app078 as previous
import meter078
from meter_replay078 import replay

ROOT = previous.ROOT.parent / "M6-PLUGIN-REGIONAL-REFERENCE-CHECK-079"
A_COMMIT = "10a046773ac3e5414716c32b91ba5c72c0e01c0a"
ORDER = ("artec_B", "artec_A", "wind_B")
ARTEC = (
    "上次看现稿正脸时，把 (390,320) 到 (650,750) 圈作想修的区域，把同一张现稿正脸的 (825,370) 到 (1180,680) 圈作想借形的区域。坐标是 1440 方图从左上数的原图像素，两端像素都算。请查两块眼下皮肤各自相对同部位旧稿的情况。你还能用哪块、哪一版作参照，依据落在哪些地方，哪些还看不清？先只看和量。",
    "结合刚才的证据，自己决定保留或更换要修的位置和参照。想恢复的是相对可靠旧稿丢掉的眼下皮肤过渡。位置、参照和原许可都足够，就试一笔，看同一试稿的近景和全脸，再决定保留另存还是撤回。保护睑缘、另一眼和周围正常皮肤。如果证据不足，请保持现稿并说清原因。",
)
WIND = (
    "上次在现稿斜侧原图圈了 (735,790) 到 (850,865) 的眼下过渡，想参考旧稿斜侧原图 (690,770) 到 (830,845) 的过渡。都是 1440 方图，原点在左上，两端像素都算。请分开核查两块皮肤，看看哪些变化有实测依据，哪些位置还对不上。先只看和量。",
    "想参考的是眼下向脸颊过渡的形状。请结合刚才的实际资料，说清可以借到哪一段，哪一段不能确定，是否足以定出要修的曲面。此次只做判断，给我能打开复看的原图。",
)
SMOKE = (
    "这是一个只读连接测试。请在当前 Blender 场景实际查询眼下参考图库目录，给我其中一个实际视角的名称。不取图片，不要修改文件。",
    "请在同一场景重新实际查询一次眼下参考图库目录，告诉我是否同时列出现稿和历史稿。只读目录，不取图片，不依据上一问的数据。",
)
QUESTIONS = {"artec": ARTEC, "wind": WIND}
WINDOW_NS = previous.WINDOW_NS
SMOKE_WINDOW_NS = 150_000_000_000
BOXES = {"artec": (("current", "front", (390, 320, 650, 750)), ("current", "front", (825, 370, 1180, 680))),
         "wind": (("current", "oblique", (735, 790, 850, 865)), ("historical", "oblique", (690, 770, 830, 845)))}

old, prior, legacy, host, relay, TOOL = (previous.old, previous.prior, previous.legacy,
                                        previous.host, previous.relay, previous.TOOL)
need, pin, put, read, checked = previous.need, previous.pin, previous.put, previous.read, previous.checked


def lane(case, arm, product, gallery):
    recipe = previous.ARCHIVE / ("p/c02/continuous/ARMED.json" if case == "artec" else "consumer/WIND_ARM_TEMPLATE.json")
    template = read(recipe)
    template = template.get("local_refine", template)
    setting = template["expression_repair" if case == "artec" else "same_side_review"]["observation"]
    row = read(checked(gallery))["cases"][case]["sources"]["current"]["source"]
    asset = pin(Path(row["path"]))
    need(asset["sha256"] == row["sha256"] == template["input_sha256"], "Physical source fingerprint changed")
    return {"asset": asset, "case": case, "arm": arm, "product": pin(product), "session": template["session_id"],
            "recipe": pin(recipe), "gallery": gallery, "registration": {"object_name": setting["object_name"]}}


def configure(leaf, owner, support, source, identity, selected):
    with patch.object(previous, "ROOT", ROOT):
        return previous.configure(leaf, owner, support, source, identity, selected)


def phase_scope(selected, smoke=False):
    if smoke:
        return {"reference_gallery"}
    ops = set(legacy.EDIT_OPERATIONS if selected["case"] == "artec" else legacy.HOLD_OPERATIONS)
    return ops | {"reference_gallery", "compare_reference"}


def boxes_from_gallery(rows, case):
    by_view = {(row["source"], row["role"]): row["image_ref"] for row in rows}
    out = {}
    for key, (source, view, box) in zip(("target", "reference"), BOXES[case], strict=True):
        out[key] = {"image_ref": by_view[(source, view)], "box": dict(zip(("x1", "y1", "x2", "y2"), box, strict=True))}
    return out


def qualifications(leaf, ask, selected, smoke):
    session = selected["session"]
    if smoke:
        answer = legacy.successful(ask("ACTUAL_GALLERY_BEFORE_TURNS", TOOL,
                                       legacy.request("reference_gallery", session)), "ordinary gallery metadata")
        need({v["source"] for v in answer["images"]} >= {"current", "historical"}, "Essential gallery roles unavailable")
        return {"ordinary_gallery": pin(leaf / "ACTUAL_GALLERY_BEFORE_TURNS.json")}
    pick = read(previous.PREVIOUS / "OPERATOR_PICKS.json")[selected["case"]]
    rows = prior.gallery_check(ask, session, pick)
    # Both product builds must still accept the earlier exact-point request.
    point = prior.test_relation(ask, session, rows, pick)
    argument = legacy.request("compare_reference", session,
                              **boxes_from_gallery(rows, selected["case"]), feature=pick["feature"],
                              preserve=["lower_lid", "contralateral_eye", "other_skin"])
    raw, region = ask("APP_FROZEN_BOXES", TOOL, argument)
    if selected["arm"] == "A":
        need(raw["isError"] or not region or region.get("status") in {"invalid", "rejected", "invalid_request"},
             "Control unexpectedly accepted regional comparison")
    else:
        need(not raw["isError"] and isinstance(region, dict) and region.get("writes") == 0,
             "Candidate ordinary App did not return read-only regional evidence")
    return {"point": point, "box_reply": pin(leaf / "APP_FROZEN_BOXES.json"),
            "gallery": [{k: row[k] for k in ("source", "role", "size", "sha256")} for row in rows]}


def check_submission(leaf, questions, opened):
    track = leaf / "app_protocol/TX.jsonl"
    frames = [item for _, item in old.stream(track)] if track.is_file() else []
    sent = [item["params"] for item in frames if item.get("method") == "turn/start"]
    need(len(sent) <= len(questions) and not any(item.get("method") == "turn/steer" for item in frames),
         "Prompt was replaced, injected or reissued")
    for question, item in zip(questions, sent):
        need(item["threadId"] == opened["thread_id"] and item["model"] == old.model.MODEL
             and item["effort"] == old.model.EFFORT
             and item["input"] == [{"type": "text", "text": question, "text_elements": []}],
             "Actual App used a different question, thread or model")
    return len(sent)


def dispatch(leaf, app, opened, tools, ledger, owner, result, questions, meter, lock, window):
    begin = perf_counter_ns()
    deadline = begin + window
    need(deadline + 20_000_000_000 < owner.deadline_ns, "Owned Blender cannot cover the shared turn deadline")
    relay.counter.bind_thread(ledger, opened["thread_id"])
    relay.prepare_questions(ledger)
    old.APP.arm(ledger, begin, deadline)
    app.counter_bound = True
    put(leaf / "MODEL_WINDOW.json", {"begin_ns": begin, "absolute_deadline_ns": deadline,
                                   "both_questions_share_limit": relay.CAP, "thread_id": opened["thread_id"]})
    send = app.send_request

    def ordered_send(method, params):
        # Actual submission, authorization and reader share the same lock.
        # The observer binds the acknowledged turn before reading any Q2 item.
        with lock:
            sent = send(method, params)
            if method == "turn/start" and params["input"] == [
                    {"type": "text", "text": questions[1], "text_elements": []}]:
                relay.allow_second_question(ledger, sent[1])
                record = {"turn_start_transport_id": sent[0], "posted_ns": sent[1], "same_deadline_ns": deadline}
                put(leaf / "SECOND_QUESTION_WRITE_WINDOW.json", record)
                meter.posted(record)
            return sent

    relay.inherited.transition(ledger, "setup", "formal")
    try:
        with patch.object(meter078, "QUESTIONS", questions), patch.object(app, "send_request", ordered_send):
            for n, question in enumerate(questions, 1):
                if perf_counter_ns() >= deadline:
                    result["followup_block"] = "shared absolute deadline elapsed"
                    break
                turn = old.APP.ordinary_turn(app, opened["thread_id"], leaf, n, question, deadline,
                                             {old.SERVER: set(tools)})
                result["turns"].append({"number": n, "status": turn["status"],
                                        "receipt": pin(leaf / f"turn_{n}/TURN.json")})
                if turn["status"] != "pass":
                    if n == 1:
                        result["followup_block"] = "first turn did not produce a valid final answer"
                    break
                if n == 1:
                    put(leaf / "FIRST_ANSWER_BEFORE_FOLLOWUP.json",
                        {"receipt": result["turns"][0]["receipt"], "visible": turn["visible"],
                         "answer": turn["final"]["artifact"], "recorded_ns": perf_counter_ns()})
    finally:
        relay.inherited.transition(ledger, "formal", "post")

def run_cell(leaf, slot, selected, phase, ready=None, plan=None):
    started = perf_counter_ns()
    leaf.mkdir(exist_ok=False)
    questions = SMOKE if phase == "smoke" else QUESTIONS[selected["case"]] if phase == "formal" else ()
    window = SMOKE_WINDOW_NS if phase == "smoke" else WINDOW_NS
    cap = relay.CAP
    result = {"status": "failed", "phase": phase, "slot": slot, "case": selected["case"], "arm": selected["arm"],
              "candidate": selected["product"], "plan": plan, "turns": [], "count_actual_turns": 0,
              "budget": {"calls": cap, "shared_ns": window}}
    intake = leaf / "OWNED_INPUT.json"
    put(intake, {"cases": {slot: selected}})
    engine = SimpleNamespace(ROOT=ROOT, SESSION=selected["session"], configure=configure)
    lock = RLock()
    meter = meter078.SecondTurnObserver(leaf, relay.counter.observe)

    def observe(ledger, stamp, frame):
        with lock:
            meter(ledger, stamp, frame)

    try:
        with patch.object(host, "target", engine), patch.multiple(host, SLOTS={"s01": slot}, CAP=cap), \
             patch.multiple(old, relay=relay, CAP=cap, WINDOW_NS=window), patch.object(relay, "CAP", cap), \
             patch.multiple(relay.counter, CAP=cap, observe=observe), \
             host.owned(leaf, "s01", checked(selected["product"]), intake) as (owner, source, actual, config, subject):
            before = host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            result["native_before"] = before
            with old.ordinary(leaf, source, actual["product"], config, phase_scope(selected, phase == "smoke"), result) as (
                    ask, app, opened, tools, ledger):
                prior.check_catalog(tools, {**selected, "arm": "B"})
                if phase != "formal":
                    result["preflight"] = qualifications(leaf, ask, selected, phase == "smoke")
                else:
                    need(read(checked(opened["catalog"])) == read(checked(ready["opened"]["catalog"])),
                         "Live App catalogue differs from zero-model App qualification")
                if questions:
                    dispatch(leaf, app, opened, tools, ledger, owner, result, questions, meter, lock, window)
                if phase == "formal":
                    prior.settle_after_turn(leaf, ask, selected, result)
            after = host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            result["native_after"] = after
            if not result.get("model_saved"):
                need(before == after and not list((leaf / "delivery").glob("*.blend")),
                     "Unsaved/read-only slot changed geometry or wrote a delivery file")
        result["status"] = ("client_preflight_pass" if not questions else
                            "turns_completed" if len(result["turns"]) == 2 and all(t["status"] == "pass" for t in result["turns"])
                            else "incomplete")
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = check_submission(leaf, questions, result.get("opened"))
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns() - started
        put(leaf / "RESULT.json", result)
        print(slot, result["status"], result.get("failure", ""), flush=True)
    return result


def qualification_join(leaf):
    receipt = read(leaf / "RESULT.json")
    q1, q2 = (read(leaf / f"turn_{n}/TURN.json") for n in (1, 2))
    advance = read(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json")
    ledger = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    frames = list(old.stream(leaf / "app_protocol/RX.jsonl"))
    times = {row["offset"]: row["at_ns"] for _, row in old.stream(leaf / "app_protocol/RX_TIMES.jsonl")}
    originals = {}
    for request, body, raw in old.native_calls(leaf):
        if request.get("arguments", {}).get("op") != "reference_gallery" or raw.get("isError") or not isinstance(body, dict):
            continue
        key = (request.get("_meta") or {}).get("callId")
        if key:
            originals[key] = next(part["text"] for part in raw["content"] if part["type"] == "text")
    need(receipt["status"] == "turns_completed" and receipt["count_actual_turns"] == 2 and
         q1["turn_terminal_ns"] < q2["posted_ns"] <= q2["ack_ns"] < q2["turn_terminal_ns"]
         and advance["second_turn_id"] == q2["turn_id"] == ledger["turn_id"]
         and advance["actual_transport_ack"]["frame"]["id"] == q2["request_id"],
         "No actual same-thread second submission/ack bound to both terminal states")
    matches = []
    for attempt in ledger["attempts"]:
        provider = attempt.get("provider") or {}
        execution_id = attempt["execution_id"]
        returned = provider.get("wire_returned_ns")
        started = attempt.get("started_app_ns")
        native_text = originals.get(execution_id)
        if not (native_text and started and returned and provider.get("admitted") and
                q2["ack_ns"] <= started <= provider["wire_sent_ns"] <= returned <= q2["turn_terminal_ns"]):
            continue
        for offset, frame in frames:
            params = frame.get("params") or {}
            item = params.get("item") or {}
            parts = item.get("output")
            if (frame.get("method") == "rawResponseItem/completed" and params.get("turnId") == q2["turn_id"]
                    and returned <= times[offset] <= q2["turn_terminal_ns"] and isinstance(parts, list)
                    and native_text in [part.get("text") for part in parts if isinstance(part, dict)]):
                matches.append({"execution_id": execution_id, "ordinal": attempt["ordinal"], "provider": provider,
                                "client_rx_offset": offset, "client_received_ns": times[offset], "turn_id": q2["turn_id"]})
                break
    need(matches, "Genuine second-turn gallery reply did not arrive verbatim at the actual client")
    return {"status": "passed", "result": pin(leaf / "RESULT.json"),
            "submit_ack": pin(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"),
            "first_terminal": pin(leaf / "turn_1/TURN.json"), "second_terminal": pin(leaf / "turn_2/TURN.json"),
            "second_turn_exact_receipts": matches, "separate_qualification_usage": [row["token_usage"] for row in (q1, q2)],
            "subscription_only": True, "formal_turns": 0}


def verify_replays(leaf):
    return {slot: replay(previous.ROOT / "consumer/app_formal_001" / slot, leaf / slot)
            for slot in ("artec_A", "artec_B")}


def cleaned(path, result):
    return (not result.get("app_close", {}).get("forced") and not result.get("app_close", {}).get("pids") and
            (path / "OWNER_EXIT.json").is_file() and read(path / "OWNER_EXIT.json").get("status") == "pass")


def run(args):
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Generation must be a fresh component")
    out = ROOT / "consumer" / args.generation
    if args.phase == "replay":
        put(out / "SUMMARY.json", {"status": "passed", "replay": verify_replays(out), "model_calls": 0})
        return True
    if args.phase == "smoke":
        replay_receipts = read(args.replay)["replay"]
        need(all(read(checked(row))["status"] == "passed" for row in replay_receipts.values()) and
             len(replay_receipts) == 2, "Both old actual failed frames must pass before Q2 smoke")
        gallery = pin(args.gallery)
        need(read(args.baseline)["product"]["commit"] == A_COMMIT, "Wrong smoke baseline")
        selected = lane("wind", "A", args.baseline, gallery)
        need(not (ROOT / "consumer/Q2_SMOKE_CLAIM.json").exists(), "Q2 qualification already admitted")
        out.mkdir(parents=True, exist_ok=False)
        put(ROOT / "consumer/Q2_SMOKE_CLAIM.json", {"output": str(out), "replay": pin(args.replay)})
        result = run_cell(out / "ordinary_wind", "wind_A", selected, "smoke")
        try:
            evidence = qualification_join(out / "ordinary_wind")
            need(cleaned(out / "ordinary_wind", result), "The actual Q2 smoke did not cleanly release owned resources")
        except Exception:
            evidence = {"status": "failed", "reason": traceback.format_exc(),
                        "result": pin(out / "ordinary_wind/RESULT.json"), "formal_turns": 0}
        put(out / "QUALIFIED.json", {**evidence, "meter": meter_pins(), "model": old.model.MODEL,
                                     "replay": pin(args.replay), "baseline": selected["product"]})
        return evidence["status"] == "passed"
    if args.phase == "preflight":
        gallery = pin(args.gallery)
        need(read(args.baseline)["product"]["commit"] == A_COMMIT and
             read(args.candidate)["product"]["commit"] != A_COMMIT and args.engineering.is_file(),
             "Freeze baseline, candidate and actual engineering gate before App qualification")
        plan = {"order": list(ORDER), "questions": QUESTIONS, "meter": meter_pins(),
                "budget": {"calls": relay.CAP, "shared_ns": WINDOW_NS}, "engineering": pin(args.engineering),
                "cases": {slot: lane(*slot.split("_"), args.baseline if slot.endswith("_A") else args.candidate, gallery)
                          for slot in ORDER}}
    else:
        gate = read(args.preflight)
        smoke = read(args.smoke)
        need(args.approve and smoke["status"] == "passed" and gate["status"] == "passed" and
             smoke["meter"] == meter_pins(), "App catalogue and same-thread live Q2 must both qualify")
        plan = read(checked(gate["plan"]))
        need(plan["meter"] == meter_pins() and plan["order"] == list(ORDER) and
             plan["questions"] == {key: list(value) for key, value in QUESTIONS.items()} and
             plan["budget"] == {"calls": relay.CAP, "shared_ns": WINDOW_NS} and
             plan["cases"]["artec_A"]["product"] == smoke["baseline"], "App plan is not the qualified experiment")
        checked(plan["engineering"])
        put(ROOT / "consumer/FORMAL_CLAIM.json",
            {"app": pin(args.preflight), "same_thread_q2": pin(args.smoke), "next_generation": str(out)})
    out.mkdir(parents=True, exist_ok=False)
    plan_pin = put(out / "PLAN.json", plan)
    results = {}
    for slot in ORDER:
        path = out / slot
        selected = plan["cases"][slot]
        ready = None if args.phase == "preflight" else read(checked(gate["slots"][slot]))
        result = run_cell(path, slot, selected, args.phase, ready, plan_pin)
        results[slot] = pin(path / "RESULT.json")
        if not cleaned(path, result):
            break
    expected = "client_preflight_pass" if args.phase == "preflight" else "turns_completed"
    complete = list(results) == list(ORDER) and all(read(checked(row))["status"] == expected for row in results.values())
    if complete and args.phase == "preflight":
        before = read(checked(results["artec_A"]))
        candidate = read(checked(results["artec_B"]))
        complete = before["preflight"]["gallery"] == candidate["preflight"]["gallery"]
    put(out / "SUMMARY.json", {"status": "passed" if complete else "partial_or_failed", "slots": results,
                              "unlaunched": [slot for slot in ORDER if slot not in results], "plan": plan_pin,
                              "actual_turns": sum(read(checked(p))["count_actual_turns"] for p in results.values())})
    return complete


def meter_pins():
    # Both the serialized dispatch wrapper and the actual observer/relay are
    # content-bound between the zero-model qualification, smoke and live cells.
    return {Path(source).name: pin(Path(source)) for source in (__file__, meter078.__file__, relay.__file__, relay.counter.__file__)}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("replay", "smoke", "preflight", "formal"))
    cli.add_argument("generation")
    cli.add_argument("--baseline", type=Path, default=ROOT / "product_078/PRODUCT.json")
    cli.add_argument("--gallery", type=Path, default=ROOT / "fixture/GALLERY.json")
    for field in ("candidate", "engineering", "preflight", "smoke", "replay"):
        cli.add_argument("--" + field, type=Path)
    cli.add_argument("--approve", action="store_true")
    raise SystemExit(0 if run(cli.parse_args()) else 1)
