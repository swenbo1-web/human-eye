"""Drive the ordinary App through the frozen 078 same-thread comparison."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_model_guided_reference_077" / "consumer"))
import app077 as prior
import relay078 as relay


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-BOUND-REFERENCE-TO-PREVIEW-078")
PREVIOUS = ROOT.parent / "M6-PLUGIN-MODEL-GUIDED-REFERENCE-077"
ARCHIVE = prior.ARCHIVE
ORDER = ("artec_A", "artec_B", "wind_B")
QUESTIONS = (
    "先看看这个角色现稿和参考资料里的眼下皮肤，自己找一处最值得复看的起伏或过渡。你想借哪张图、哪块皮肤的什么形状？请指出在各自原图上能重找的位置，可以给点或小框。可以放大看两个眼睛。看不清就说明还缺什么。先记下你从图上看到的位置，再看插件的定位建议。",
    "现在用插件核对你选的部位和参照。你可以换参照，也可以保留原判断。有可验证的目标且在许可内，就试一笔，看同一稿的全脸和近景再决定保留还是撤回。依据不足就保持现稿并说明原因。保护睑缘、另一眼和周围正常皮肤。",
)
WINDOW_NS = 480_000_000_000
old, legacy, host, TOOL = prior.old, prior.legacy, prior.host, prior.TOOL
need, pin, put, read, checked = prior.need, prior.pin, prior.put, prior.read, prior.checked


def plan_for(args):
    gate = read(args.engineering)
    need(gate["status"] == "passed", "Only an actual ordinary-Blender engineering gate can start App preflight")
    templates = {"artec": args.artec_recipe, "wind": args.wind_recipe}
    gallery = pin(args.gallery)
    prior_gallery = read(PREVIOUS / "RAW_INVENTORY.json")
    gallery_identity = next(row for row in prior_gallery["files"] if row["relative"] == "gallery/GALLERY.json")
    need(gallery["sha256"] == gallery_identity["sha256"] and gallery["bytes"] == gallery_identity["bytes"],
         "The 078 image catalogue differs from the 077 frozen public view set")
    gallery_case = read(checked(gallery))["cases"]
    order = ORDER[:1] if args.early_baseline else ORDER
    products = {"A": pin(args.baseline)}
    if not args.early_baseline:
        products["B"] = pin(args.candidate)
    fixed_a = "6d72a6fbdc46857e3552124027ffdffcee10ca50"
    need(read(checked(products["A"]))["product"]["commit"] == fixed_a, "Experimental A was not frozen 077")
    if "B" in products:
        need(read(checked(products["B"]))["product"]["commit"] != fixed_a, "B is not the qualified candidate")
    cases = {}
    for slot in order:
        case, arm = slot.split("_")
        recipe = pin(templates[case])
        template = read(checked(recipe))
        template = template.get("local_refine", template)
        setting = template["expression_repair" if case == "artec" else "same_side_review"]["observation"]
        source = gallery_case[case]["sources"]["current"]["source"]
        asset = pin(Path(source["path"]))
        need(asset["sha256"] == source["sha256"] == template["input_sha256"],
             "The live case differs from the pinned gallery or the physical registration")
        cases[slot] = {"asset": asset, "case": case, "arm": arm, "product": products[arm],
                       "session": template["session_id"], "recipe": recipe, "gallery": gallery,
                       "registration": {"object_name": setting["object_name"]}}
    return {"order": list(order), "cases": cases, "engineering": pin(args.engineering),
            "operator_picks": pin(args.operator_picks), "questions": list(QUESTIONS),
            "model": old.model.MODEL, "effort": old.model.EFFORT,
            "tool_budget": relay.CAP, "absolute_window_ns": WINDOW_NS}


def configure(leaf, owner, support, source, identity, lane):
    # In 078 both Artec arms have 077's explicit comparison. Only their actual
    # pinned product differs. Wind never receives scene-mutation capability.
    with patch.object(prior, "ROOT", ROOT):
        return prior.configure(leaf, owner, support, source, identity, {**lane, "arm": "B"})


def dispatch_questions(leaf, app, opened, tools, ledger, owner, result, meter):
    begin = perf_counter_ns()
    deadline = begin + WINDOW_NS
    need(deadline + 20_000_000_000 < owner.deadline_ns, "Owned Blender window cannot cover the two turns")
    relay.counter.bind_thread(ledger, opened["thread_id"])
    app.counter_bound = True
    relay.prepare_questions(ledger)
    old.APP.arm(ledger, begin, deadline)
    put(leaf / "MODEL_WINDOW.json", {"begin_ns": begin, "absolute_deadline_ns": deadline,
                                   "both_questions_share_limit": relay.CAP,
                                   "thread_id": opened["thread_id"]})
    ordinary_send = app.send_request

    def send(method, params):
        sent = ordinary_send(method, params)
        if method == "turn/start" and params["input"] == [
            {"type": "text", "text": QUESTIONS[1], "text_elements": []}
        ]:
            relay.allow_second_question(ledger, sent[1])
            receipt = {"turn_start_transport_id": sent[0], "posted_ns": sent[1], "same_deadline_ns": deadline}
            put(leaf / "SECOND_QUESTION_WRITE_WINDOW.json", receipt)
            meter.posted(receipt)
        return sent

    relay.inherited.transition(ledger, "setup", "formal")
    try:
        with patch.object(app, "send_request", send):
            for n, question in enumerate(QUESTIONS, 1):
                if perf_counter_ns() >= deadline:
                    result["followup_block"] = "the shared absolute window expired"
                    break
                received = old.APP.ordinary_turn(app, opened["thread_id"], leaf, n, question, deadline,
                                                 {old.SERVER: set(tools)})
                result["turns"].append({"number": n, "status": received["status"],
                                        "receipt": pin(leaf / f"turn_{n}/TURN.json")})
                if received["status"] != "pass":
                    if n == 1:
                        result["followup_block"] = "first turn did not produce a valid final answer"
                    break
                if n == 1:
                    put(leaf / "FIRST_ANSWER_BEFORE_FOLLOWUP.json",
                        {"receipt": result["turns"][0]["receipt"], "visible": received["visible"],
                         "answer": received["final"]["artifact"], "recorded_ns": perf_counter_ns(),
                         "operator_did_not_submit_a_point": True})
    finally:
        relay.inherited.transition(ledger, "formal", "post")


def check_submission(leaf, formal, opened):
    track = leaf / "app_protocol/TX.jsonl"
    frames = [item for _, item in old.stream(track)] if track.is_file() else []
    need(all(item.get("method") != "turn/steer" for item in frames), "An unexpected steering prompt was sent")
    sent = [item["params"] for item in frames if item.get("method") == "turn/start"]
    need(len(sent) <= (len(QUESTIONS) if formal else 0), "The fixed question denominator changed")
    for question, item in zip(QUESTIONS, sent):
        need(item["threadId"] == opened["thread_id"] and item["model"] == old.model.MODEL
             and item["effort"] == old.model.EFFORT
             and item["input"] == [{"type": "text", "text": question, "text_elements": []}],
             "The live App received different text, context, model or thread")
    return len(sent)


def preflight(leaf, ask, lane, picks):
    session = lane["session"]
    pick = picks[lane["case"]]
    rows = prior.gallery_check(ask, session, pick)
    result = {"gallery": [{k: row[k] for k in ("image_ref", "source", "role", "size", "sha256")} for row in rows]}
    if lane["case"] == "wind":
        result["comparison"] = prior.test_relation(ask, session, rows, pick)
        result["readback"] = legacy.read_preflight(leaf, ask, session)
        return result

    if lane["arm"] == "A":
        # An otherwise legal 077 request is admitted before old scope registration.
        result["comparison"] = prior.test_relation(ask, session, rows, pick)

        def routed(tag, tool, args):
            if tag == "FIND_ACTUAL_SCOPE":
                return legacy.follow(ask, tag, result["comparison"]["next_actions"]["locate"])
            return ask(tag, tool, args)
    else:
        # Confirm the real App can compare against an existing ordinary binding,
        # then send the native assessment and trial actions returned by this call.
        def routed(tag, tool, args):
            if tag != "ASSESS_HISTORY_AND_CURRENT":
                return ask(tag, tool, args)
            relation = prior.test_relation(ask, session, rows, pick)
            result["comparison"] = relation
            action = relation["next_actions"]["assess"]
            raw, body = legacy.follow(ask, tag, action)
            readiness = body["trial_readiness"]
            need(body["writes"] == 0 and readiness["can_start_reversible_preview"] is True
                 and "preview" in body["next_actions"], "Candidate App returned no executable trial from the selected relation")
            result["trial_readiness"] = readiness
            return raw, body
    result["edit"] = legacy.edit_preflight(leaf, routed, session, "moderate")
    result["neutral_closeup"] = prior.verify_neutral_closeups(result["edit"]["images"])
    return result


def run_cell(leaf, slot, plan, plan_pin, ready=None):
    start = perf_counter_ns()
    lane = plan["cases"][slot]
    formal = ready is not None
    leaf.mkdir(exist_ok=False)
    result = {"status": "failed", "slot": slot, "case": lane["case"], "arm": lane["arm"],
              "mode": "edit" if lane["case"] == "artec" else "hold", "candidate": lane["product"],
              "plan": plan_pin, "turns": [], "count_actual_turns": 0}
    intake = leaf / "OWNED_INPUT.json"
    put(intake, {"cases": {slot: lane}})
    engine = SimpleNamespace(ROOT=ROOT, SESSION=lane["session"], configure=configure)
    operations = set(legacy.EDIT_OPERATIONS if lane["case"] == "artec" else legacy.HOLD_OPERATIONS)
    operations.update(("reference_gallery", "compare_reference"))
    from meter078 import SecondTurnObserver

    meter = SecondTurnObserver(leaf, relay.counter.observe)
    try:
        with patch.object(host, "target", engine), patch.multiple(host, SLOTS={"s01": slot}, CAP=relay.CAP), \
             patch.multiple(old, relay=relay, CAP=relay.CAP, WINDOW_NS=WINDOW_NS), \
             patch.multiple(relay.counter, CAP=relay.CAP, observe=meter), \
             host.owned(leaf, "s01", checked(lane["product"]), intake) as (owner, source, actual, config, subject):
            before = host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            result["native_before"] = before
            with old.ordinary(leaf, source, actual["product"], config, operations, result) as (ask, app, opened, tools, ledger):
                prior.check_catalog(tools, {**lane, "arm": "B"})
                if formal:
                    need(read(checked(opened["catalog"])) == read(checked(ready["opened"]["catalog"])),
                         "The actual model catalogue differs from the qualified ordinary App")
                    dispatch_questions(leaf, app, opened, tools, ledger, owner, result, meter)
                    prior.settle_after_turn(leaf, ask, lane, result)
                else:
                    result["preflight"] = preflight(leaf, ask, lane, read(checked(plan["operator_picks"])))
            after = host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            result["native_after"] = after
            if not (result.get("model_saved") or (not formal and lane["case"] == "artec")):
                need(before == after and not list((leaf / "delivery").glob("*.blend")),
                     "An unselected or read-only case changed native geometry or wrote an output")
        if formal:
            result["status"] = ("formal_slot_completed" if len(result["turns"]) == 2
                                and all(row["status"] == "pass" for row in result["turns"]) else "formal_turn_incomplete")
        else:
            result["status"] = "preflight_pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = check_submission(leaf, formal, result.get("opened"))
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns() - start
        put(leaf / "RESULT.json", result)
        print(slot, result["status"], result.get("failure", ""), flush=True)
    return result


def run(args):
    formal = args.phase == "formal"
    if formal:
        need(args.approve and args.preflight, "Exact genuine zero-model preflight and explicit approval are required")
        qualification = read(args.preflight)
        ready = {k: read(checked(pin_row)) for k, pin_row in qualification["slots"].items()}
        plan = read(checked(qualification["plan"]))
        need(tuple(plan["order"]) == ORDER and plan["questions"] == list(QUESTIONS)
             and plan["tool_budget"] == relay.CAP and plan["absolute_window_ns"] == WINDOW_NS
             and read(checked(plan["engineering"]))["status"] == "passed",
             "Frozen plan differs from the actual qualified input")
        need(any(row["status"] == "preflight_pass" for row in ready.values()), "No real App case qualified")
        claim = ROOT / "consumer/FORMAL_CLAIM.json"
        put(claim, {"preflight": pin(args.preflight), "order": list(ORDER), "plan": qualification["plan"]})
    else:
        plan, ready = plan_for(args), {}
        if args.retained_baseline:
            earlier = read(args.retained_baseline)
            tested = read(checked(earlier["slots"]["artec_A"]))
            previous = read(checked(earlier["plan"]))
            need(tested["status"] == "preflight_pass" and tested["count_actual_turns"] == 0
                 and previous["cases"]["artec_A"] == plan["cases"]["artec_A"]
                 and previous["questions"] == plan["questions"], "The prior baseline had a different App or frozen source")
            ready["artec_A"] = earlier["slots"]["artec_A"]
    out = ROOT / "consumer" / args.generation
    out.mkdir(parents=True, exist_ok=False)
    plan_pin = put(out / "PLAN.json", plan)
    outputs, omitted = {}, {}
    for slot in plan["order"]:
        qualified = ready.get(slot)
        if not formal and qualified:
            outputs[slot] = qualified
            continue
        if formal and not (qualified and qualified["status"] == "preflight_pass" and qualified["count_actual_turns"] == 0):
            omitted[slot] = "actual ordinary App preflight not qualified"
            continue
        path = out / slot
        outcome = run_cell(path, slot, plan, plan_pin, qualified)
        outputs[slot] = pin(path / "RESULT.json")
        if outcome.get("app_close", {}).get("forced") or outcome.get("app_close", {}).get("pids"):
            break
        owner_exit = path / "OWNER_EXIT.json"
        if owner_exit.exists() and read(owner_exit).get("status") != "pass":
            break
    cells = {k: read(checked(row)) for k, row in outputs.items()}
    expected = "formal_slot_completed" if formal else "preflight_pass"
    done = len(cells) == len(plan["order"]) and all(cell["status"] == expected for cell in cells.values())
    if not formal and all(cells.get(a, {}).get("status") == "preflight_pass" for a in ("artec_A", "artec_B")):
        need(cells["artec_A"]["preflight"]["gallery"] == cells["artec_B"]["preflight"]["gallery"],
             "Actual 078 views differed between the two Artec clients")
    put(out / "SUMMARY.json", {"status": expected if done else "partial_or_failed", "slots": outputs,
                              "unlaunched": [slot for slot in plan["order"] if slot not in outputs], "omitted": omitted,
                              "plan": plan_pin, "actual_turns": sum(d["count_actual_turns"] for d in cells.values())})
    return done


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("preflight", "formal"))
    cli.add_argument("generation")
    cli.add_argument("--baseline", type=Path, default=ROOT / "product_077/PRODUCT.json")
    cli.add_argument("--gallery", type=Path, default=ROOT / "fixture/GALLERY.json")
    cli.add_argument("--operator-picks", type=Path, default=PREVIOUS / "OPERATOR_PICKS.json")
    cli.add_argument("--artec-recipe", type=Path, default=ARCHIVE / "p/c02/continuous/ARMED.json")
    cli.add_argument("--wind-recipe", type=Path, default=ARCHIVE / "consumer/WIND_ARM_TEMPLATE.json")
    for field in ("candidate", "engineering", "preflight"):
        cli.add_argument("--" + field, type=Path)
    cli.add_argument("--approve", action="store_true")
    cli.add_argument("--early-baseline", action="store_true")
    cli.add_argument("--retained-baseline", type=Path)
    raise SystemExit(0 if run(cli.parse_args()) else 1)
