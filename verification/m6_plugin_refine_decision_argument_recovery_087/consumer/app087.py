"""Exercise the exact 087 argument recovery through the real ordinary App and product."""
from argparse import ArgumentParser
from contextlib import nullcontext
from pathlib import Path
import re
from threading import RLock
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import handoff087 as handoff
from replay087 import CASEBOOK, ROOT, checked, need, pin, prior, put, read

carrier, previous, relay = prior.carrier, prior.previous, prior.relay
MODE, old, production = prior.MODE, prior.old, prior.production
NATIVE, M4, TOOL = prior.NATIVE, prior.M4, prior.TOOL
ORDER = tuple(CASEBOOK["formal"]["order"])
BASELINE = ROOT / "product_086/PRODUCT.json"
MODES = {"recovery_A": "prepared", "recovery_B": "prepared", "artec_full_B": "end_to_end", "wind_readonly_B": "wind"}
BRIDGE = {**carrier.CASEBOOK, "cycle_id": CASEBOOK["cycle_id"]}
SEED = CASEBOOK["formal"]["recovery"]["seed_face_operator_only"]


def intake(slot, product):
    mode = MODES[slot]
    case = "wind" if mode == "wind" else "artec"
    asset = old.lane(case, "B", product, pin(ROOT / "fixture/GALLERY.json"))
    production_id = read(product)["product"]
    fixed = MODE.CASEBOOK["source_files"][case]["current"]
    need(all(asset["asset"][key] == fixed[key] for key in ("sha256", "bytes")) and
         carrier.hook.COMMIT == CASEBOOK["m4_fixed"]["commit"] and
         carrier.hook.SOURCE == CASEBOOK["m4_fixed"]["runtime_sha256"], "087 bundle escaped the fixed physical source or M4")
    if slot.endswith("_A"):
        need(production_id["commit"] == CASEBOOK["stock"]["commit"] and
             production_id["identity"]["source_sha256"] == CASEBOOK["stock"]["hash"], "Wrong frozen A product export")
    return {**asset, "arm": slot[-1], "mode": mode, "operator_m4": case == "artec", "reinspection": case == "artec",
            "reviewed_draft_decision": True, "continuation_actions": True, "observation_to_trial": True,
            "cap": 6 if mode == "prepared" else 18, "window_ns": (240 if mode == "prepared" else 480) * 1_000_000_000,
            "new_trials": int(mode == "end_to_end")}


def questions(mode):
    frozen = CASEBOOK["formal"]
    if mode == "prepared":
        return (frozen["recovery"]["question"],)
    return tuple(frozen["artec" if mode == "end_to_end" else "wind"]["questions"])


def snapshot(leaf):
    return {str(path.relative_to(leaf / "delivery")): pin(path)
            for path in sorted((leaf / "delivery").rglob("*")) if path.is_file()}


def seed_plain(leaf, ask, asset, owner, source, subject, ledger, before, replay, face):
    if face == SEED:
        return prior.seed(leaf, ask, asset, owner, source, subject, ledger, before,
                          {"seed_protocol": replay["engineering_only"][str(SEED)]})
    args = replay["engineering_only"][str(face)]
    started, count = perf_counter_ns(), previous.live_counts(ledger)["combined"]
    refs = [args[key]["image_ref"] for key in ("target", "reference")]
    raw, originals = ask("OPERATOR_SETUP_AUTHENTIC_ORIGINALS", TOOL, {
        "op": "reference_gallery", "session_id": asset["session"], "image_refs": refs})
    originals = previous.ordinary_originals(raw, originals, refs)
    raw, prep = ask("OPERATOR_SETUP_EXPLICIT_PREPARE", TOOL, args)
    need(not raw["isError"] and prep["status"] == "prepared" and prep["writes"] == 0 and
         prep["source_region"]["region_ref"]["source_triangle_indices"] == [face] and
         old.host.proof(owner, source, subject, leaf, "NATIVE_PREPARATION_STILL_ZERO") == before,
         "Second real point preparation changed source or performed an edit")
    action = previous.read_action(prep["next_actions"]["preview"], "preview")
    raw, draft = ask("OPERATOR_SETUP_ACTUAL_MODERATE_PREVIEW", TOOL, action)
    need(not raw["isError"] and draft["status"] == "previewed" and args["strength"] == "moderate", "Second native moderate preview absent")
    active = old.host.proof(owner, source, subject, leaf, "NATIVE_SEEDED_ACTIVE_DRAFT")
    relay.prepared_identity(ledger, draft["preview_ref"])
    used = previous.live_counts(ledger)["combined"] - count
    need(active["points_sha256"] != before["points_sha256"] and active["shape_key_sha256"] != before["shape_key_sha256"]
         and active["base_raw_sha256"] == before["base_raw_sha256"] and used == 3, "Wrong second real ordinary active geometry")
    return {"preview_ref": draft["preview_ref"], "native_before": before, "native_active": active,
            "actual_draft": pin(leaf / "OPERATOR_SETUP_ACTUAL_MODERATE_PREVIEW.json"), "physical_source_triangle": face,
            "originals": originals, "strength": args["strength"], "setup_business": used,
            "setup_elapsed_ns": perf_counter_ns() - started, "operator_prepared_only": True, "selected_by_model": False}


def recovery_handoff(leaf, ask, asset, owner, source, subject, ledger, draft):
    stage_start, stage_count = perf_counter_ns(), previous.live_counts(ledger)["combined"]
    session, ref, face = asset["session"], draft["preview_ref"], draft["physical_source_triangle"]
    known = CASEBOOK["historical_requests_engineering_only"]["prepared_B" if face == SEED else "end_to_end_B"]
    raw, view = ask("OPERATOR_ACTUAL_SAME_DRAFT_DECISION_VIEW", TOOL, {
        "op": "view_preview", "view_set": "decision", "session_id": session, "preview_ref": ref})
    need(not raw["isError"], "Actual 087 App gave no same-draft decision view")
    pictures = previous.open_four_photos(raw, view, read(checked(draft["actual_draft"]))["body"])
    need({role: row["actual_app_sha256"] for role, row in pictures.items()} == known["required_originals"],
         "This real comparison did not have the matching source, camera and trial pixels")
    issued = view["reviewed_draft"]["choices"]["retain_and_verify"]
    good = previous.read_action(issued, relay.DECIDE)
    changes = {"preview_ref": ref, "decision_ref": view["reviewed_draft"]["decision_ref"]}
    attempted = {**known["error_request"], **changes}
    expected = {**known["issued_correct_request"], **changes}
    need(expected == good and set(attempted)-set(good) == {"delivery"}, "More than the two actual fresh references changed")
    inventory_before = snapshot(leaf)
    before = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_OPERATOR_REJECTED_ARGUMENT")
    need(before == draft["native_active"], "Same-draft App view moved the active geometry")
    started = perf_counter_ns()
    rejection, body = ask("OPERATOR_ACTUAL_REJECTED_RETAIN_REQUEST", TOOL, attempted)
    rejection_wall = perf_counter_ns() - started
    after = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_OPERATOR_REJECTED_ARGUMENT")
    need(rejection["isError"] and body.get("executed") is False and body.get("automatic_retry") is False and
         body.get("host_mutation_started") is False and body.get("connector_state_write_attempts") == 0 and
         not body.get("retry_authorized") and before == after and inventory_before == snapshot(leaf) and
         not list((leaf / "delivery").glob("*.blend")), "Ordinary wrong argument wrote state, moved geometry or saved")
    guidance = body.get("decision_argument_recovery")
    if asset["arm"] == "B":
        need(guidance and guidance["status"] == "same_draft_request_available" and
             guidance["next_request"] == issued and body.get("writes") == 0 and guidance.get("native_read_requests", body.get("native_read_requests")) == 1,
             "Actual B refusal did not name its original executable current choice and one read-only native validation")
    else:
        need(body == known["error_reply"] and guidance is None, "The exact 086 control's first real refusal changed")
    records = {"ordinary_view": pin(leaf / "OPERATOR_ACTUAL_SAME_DRAFT_DECISION_VIEW.json"),
               "ordinary_rejection": pin(leaf / "OPERATOR_ACTUAL_REJECTED_RETAIN_REQUEST.json")}
    bundle = handoff.stage(leaf, ref, view, pictures, attempted, rejection, records)
    used = previous.live_counts(ledger)["combined"] - stage_count
    need(used == 2, "The controlled hand-off did not take exactly two additional actual setup requests")
    return {**draft, **records, "handoff_parts": bundle, "operator_rejected_argument_not_model_error": True,
            "rejection_ordinary_roundtrip_ns": rejection_wall, "rejection_native_read_requests": 1 if guidance else 0,
            "operator_handoff_elapsed_ns": perf_counter_ns()-stage_start, "operator_handoff_business": used,
            "actual_total_operator_setup": draft["setup_business"] + used,
            "operator_confirmed_retain": True, "actual_reviewed_picture_roles": pictures}, view, (guidance["next_request"] if guidance else issued)


def qualify_recovery(leaf, ask, app, opened, bundle, view, corrected, ledger):
    recipient = handoff.zero_model_recipient(app, opened, leaf, bundle["handoff_parts"])
    start, used = perf_counter_ns(), previous.live_counts(ledger)["combined"]
    request = previous.read_action(corrected, relay.DECIDE)
    raw, body = ask("ORDINARY_APP_EXPLICIT_CORRECTED_RETAIN", TOOL, request)
    need(not raw["isError"] and body["status"] == "verified" and body["decision_stages"]["native_host_requests"] == 1 and
         previous.live_counts(ledger)["combined"] - used == 1, "Explicitly forwarded real correction did not verify the editable draft")
    proof = previous.decision_verified(leaf, body["save_receipt"], body, view)
    return {"operator_only": True, "genuine_app_receiver": recipient,
            "actual_corrected_receipt": pin(leaf / "ORDINARY_APP_EXPLICIT_CORRECTED_RETAIN.json"),
            "actual_corrected_roundtrip_ns": perf_counter_ns()-start, "decision_stages": body["decision_stages"],
            "verified": proof, "new_model_turns": 0}


def submitted(leaf, result, frozen, image, bundle):
    tx = leaf / "app_protocol/TX.jsonl"
    frames = [row for _, row in production.stream(tx)] if tx.exists() else []
    sent = [row["params"] for row in frames if row.get("method") == "turn/start"]
    need(len(sent) <= len(frozen) and not any(row.get("method") == "turn/steer" for row in frames), "Private turn replaced or steered")
    if frozen:
        need(not any(row.get("method") == "thread/inject_items" for row in frames), "The real formal chat received engineered history")
    for index, (prompt, actual) in enumerate(zip(frozen, sent)):
        parts = [{"type": "text", "text": prompt, "text_elements": []}]
        if index == 0 and image:
            parts.append({"type": "localImage", "path": image["path"]})
        if index == 0 and bundle:
            parts.extend(handoff.native_turn_parts(bundle["handoff_parts"]))
        need(actual["input"] == parts and actual["threadId"] == result["opened"]["thread_id"] and
             actual["model"] == production.model.MODEL and actual["effort"] == production.model.EFFORT,
             "Actual first or second user request drifted from its frozen evidence, model, thread or prompt")
    return len(sent)


def execute(leaf, slot, asset, replay, phase, ready=None, plan=None, face=SEED):
    start = perf_counter_ns()
    leaf.mkdir(parents=True, exist_ok=False)
    cap, duration, mode = asset["cap"], asset["window_ns"], asset["mode"]
    formal = phase == "formal"
    frozen = questions(mode) if formal else ()
    need(not formal or face == SEED, "The second historical spot is engineering only")
    result = {"status": "failed", "phase": phase, "slot": slot, "case": asset["case"], "arm": asset["arm"],
              "mode": mode, "candidate": asset["product"], "turns": [], "count_actual_turns": 0, "plan": plan}
    owned = leaf / "OWNED_INPUT.json"
    put(owned, {"cases": {slot: asset}})
    engine = SimpleNamespace(ROOT=ROOT, SESSION=asset["session"], configure=prior.configure)
    providers = {NATIVE, M4} if asset["operator_m4"] else {NATIVE}
    lock = RLock()
    meter = carrier.meter078.SecondTurnObserver(leaf, lambda db, t, frame: relay.stock.app_observe(db, t, frame, providers))
    image = bundle = None

    def observe(ledger, stamp, event):
        with lock:
            meter(ledger, stamp, event)

    def route(work, config, python, server):
        return relay.command(work, config, python, server, cap, mode)

    try:
        with (patch.multiple(carrier, ROOT=ROOT, CASEBOOK=BRIDGE, CAP=cap, WINDOW_NS=duration),
              patch.object(old, "ROOT", ROOT), patch.object(old.host, "target", engine),
              patch.multiple(old.host, SLOTS={"s01": slot}, CAP=cap), patch.object(MODE, "CAP", cap),
              patch.multiple(production, relay=relay.stock.m6, CAP=cap),
              patch.multiple(relay.counter, CAP=cap, observe=observe),
              patch.multiple(carrier.relay, command=route, initialize=relay.initialize),
              patch.object(MODE, "make_routes", carrier.make_routes), patch.object(MODE, "state_audit", carrier.relay.audit),
              patch.object(MODE.prior, "phase_scope", prior.scope),
              old.host.owned(leaf, "s01", checked(asset["product"]), owned) as (owner, source, actual, config, subject)):
            result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            companion = carrier.owned_m4(leaf, owner, asset) if asset["operator_m4"] else nullcontext()
            with companion as m4:
                with MODE.ordinary(leaf, owner, source, actual["product"], config, asset, result, carrier.hook.stage_m4, m4, "preflight") as (
                        ask, _, app, opened, catalog, ledger):
                    offered = catalog[NATIVE][TOOL]["inputSchema"]["properties"]["op"]
                    need(set(catalog) == providers and (relay.DECIDE in offered.get("enum", [offered.get("const")])) == (mode != "wind"),
                         "Real App capabilities did not preserve editable and read-only boundaries")
                    if ready:
                        need(catalog == read(checked(ready["opened"]["catalog"])), "Formal product differs from actual App zero-model proof")
                    if mode == "prepared":
                        draft = seed_plain(leaf, ask, asset, owner, source, subject, ledger, result["native_before"], replay, face)
                        bundle, view, corrected = recovery_handoff(leaf, ask, asset, owner, source, subject, ledger, draft)
                        result["prepared_handoff"] = put(leaf / "PREPARED_DRAFT_HANDOFF.json", bundle)
                    elif mode == "end_to_end":
                        image = MODE.stage_attachment(leaf)
                        result["front_attachment"] = put(leaf / "FRONT_ATTACHMENT.json", {"asset": image, "original": MODE.photo_pin(),
                            "frame": MODE.CASEBOOK["m6_first_user_image_artec_both_arms"]["image_ref"], "submitted_first_turn_only": True})

                    if formal:
                        send = app.send_request

                        def add_evidence(method, params):
                            if bundle and method == "turn/start":
                                params = {**params, "input": [*params["input"], *handoff.native_turn_parts(bundle["handoff_parts"])]}
                            return send(method, params)

                        with patch.object(app, "send_request", add_evidence):
                            carrier.dispatch(leaf, app, opened, catalog, ledger, owner, result, frozen, lock, meter, image)
                    elif mode == "prepared":
                        result["preflight"] = qualify_recovery(leaf, ask, app, opened, bundle, view, corrected, ledger)
                    else:
                        result["preflight"] = MODE.initial_preflight(leaf, asset, ask, image)
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            if mode == "wind":
                need(result["native_before"] == result["native_after"] and not list((leaf / "delivery").glob("*.blend")),
                     "Wind ordinary readonly state changed")
                result["wind_scope"] = {"read_only_in_both_questions": True, "actual_native_state_unchanged": True,
                    "second_question_marker_authorizes_writes": False, "new_strokes": 0}
            if mode == "prepared" and not formal:
                need(bundle["native_active"] == result["native_after"], "Ordinary restorable saved draft moved after the correct request")
        result["status"] = ("client_preflight_pass" if not formal else "turns_completed" if len(result["turns"]) == len(frozen)
                            and all(turn["status"] == "pass" for turn in result["turns"]) else "incomplete")
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = submitted(leaf, result, frozen, image, bundle)
            if not formal and bundle and result.get("preflight"):
                result["actual_zero_model_handoff"] = handoff.assert_recipient(leaf, result["preflight"]["genuine_app_receiver"], bundle["handoff_parts"])
            if formal and bundle and result["count_actual_turns"] and (leaf / "turn_1/TURN.json").exists():
                result["actual_model_recovery_input"] = handoff.actual_model_receipt(leaf, bundle["handoff_parts"], frozen[0])
            if image and result["count_actual_turns"]:
                result["actual_model_user_front"] = MODE.actual_attachment(leaf, image)
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        if (leaf / "BUDGET.sqlite").is_file():
            try:
                with patch.object(relay.counter, "CAP", cap):
                    nested = carrier.budget083.snapshot(leaf / "BUDGET.sqlite")
                nested["stock_wires"] = [pin(path) for path in sorted((leaf / "inside_m4").glob("*/*")) if path.is_file()]
                result["native_business"] = put(leaf / "INTERNAL_M4_BUSINESS.json", nested)
            except Exception:
                result["native_business_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns()-start
        put(leaf / "RESULT.json", result)
    print(slot, result["status"], result.get("failure", result.get("submission_audit_failed", "")), flush=True)
    return result


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--slot", choices=ORDER, required=True)
    cli.add_argument("--product", type=Path, required=True)
    cli.add_argument("--replay", type=Path, required=True)
    cli.add_argument("--face", type=int, choices=(SEED, 73260), default=SEED)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation must remain in the 087 run root")
    leaf = ROOT / "consumer" / args.generation / args.slot
    report = execute(leaf, args.slot, intake(args.slot, args.product), read(args.replay), "preflight", face=args.face)
    raise SystemExit(0 if report["status"] == "client_preflight_pass" and not report.get("submission_audit_failed")
                     and prior.closed(leaf, report) else 1)
