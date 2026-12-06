"""Open one actual ordinary App owner, with or without a separately built draft."""
from argparse import ArgumentParser
from contextlib import nullcontext
from pathlib import Path
import re
from threading import RLock
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from replay086 import CASEBOOK, HERE, ROOT, checked, last, need, pin, put, read
import relay086 as relay

carrier, previous = last.carrier, last.previous
MODE, old, production = last.MODE, last.old, last.production
NATIVE, M4, TOOL = last.NATIVE, last.M4, last.TOOL
ORDER = tuple(CASEBOOK["formal"]["slot_order"])
BASELINE = ROOT / "product_085/PRODUCT.json"
ORDER_MODES = {"prepared_A": "prepared", "prepared_B": "prepared", "end_to_end_B": "end_to_end", "wind_B": "wind"}
BRIDGE = {**carrier.CASEBOOK, "cycle_id": CASEBOOK["cycle_id"]}


def intake(slot, product):
    mode = ORDER_MODES[slot]
    arm = slot[-1]
    case = "wind" if mode == "wind" else "artec"
    asset = old.lane(case, "B", product, pin(ROOT / "fixture/GALLERY.json"))
    fixed = MODE.CASEBOOK["source_files"][case]["current"]
    cap = CASEBOOK["formal"]["prepared_each" if mode == "prepared" else mode]
    need(all(asset["asset"][k] == fixed[k] for k in ("sha256", "bytes"))
         and carrier.hook.COMMIT == CASEBOOK["unchanged_m4"]["commit"]
         and carrier.hook.SOURCE == CASEBOOK["unchanged_m4"]["runtime_sha256"], "086 physical source or M4 identity changed")
    if arm == "A":
        exact = read(product)["product"]
        need(exact["commit"] == CASEBOOK["baseline_product"]["commit"] and
             exact["identity"]["source_sha256"] == CASEBOOK["baseline_product"]["source_sha256"],
             "086 A differs from the fixed 085 final control")
    return {**asset, "arm": arm, "mode": mode, "operator_m4": case == "artec", "reinspection": case == "artec",
            "continuation_actions": True, "observation_to_trial": True, "reviewed_draft_decision": arm == "B",
            "cap": cap["scene_calls"], "window_ns": cap["wall_s"] * 1_000_000_000, "new_trials": cap["new_trials"]}


def questions(mode):
    frozen = CASEBOOK["formal"]
    if mode == "prepared":
        return (frozen["prepared_question"],)
    name = "artec_questions" if mode == "end_to_end" else "wind_questions"
    return tuple(frozen["end_to_end_and_wind"][name])


def configure(leaf, owner, support, source, identity, asset):
    base = last.configure(leaf, owner, support, source, identity, asset)
    if not asset["reviewed_draft_decision"]:
        return base
    settings = read(base)
    settings["local_refine"]["guided_reference"]["reviewed_draft_decision"] = True
    config = leaf / "ARMED_REVIEWED_DRAFT_DECISION.json"
    put(config, settings)
    return config


def scope(asset):
    base = carrier.scope(asset)
    return base | {relay.DECIDE} if asset["reviewed_draft_decision"] and asset["case"] == "artec" else base


def seed(leaf, ask, asset, owner, source, subject, ledger, before, archived):
    start = perf_counter_ns()
    args = archived["seed_protocol"]
    need(args["session_id"] == asset["session"], "Actual seed session differs")
    start_counts = previous.live_counts(ledger)
    refs = [args[k]["image_ref"] for k in ("target", "reference")]
    raw, gallery = ask("OPERATOR_SETUP_AUTHENTIC_ORIGINALS", TOOL, {"op": "reference_gallery", "session_id": asset["session"], "image_refs": refs})
    originals = previous.ordinary_originals(raw, gallery, refs)
    raw, prep = ask("OPERATOR_SETUP_EXPLICIT_PREPARE", TOOL, args)
    need(not raw["isError"] and prep["status"] == "prepared" and prep["writes"] == 0
         and prep["trial_attempts_remaining"] == 1 and prep["source_region"]["region_ref"]["source_triangle_indices"] == [73271]
         and old.host.proof(owner, source, subject, leaf, "NATIVE_PREPARATION_STILL_ZERO") == before,
         "Ordinary operator setup did not retain exact active original and point")
    action = previous.read_action(prep["next_actions"]["preview"], "preview")
    raw, draft = ask("OPERATOR_SETUP_ACTUAL_MODERATE_PREVIEW", TOOL, action)
    need(not raw["isError"] and draft["status"] == "previewed" and args["strength"] == "moderate",
         "Ordinary operator failed to create the sole actual seed draft")
    live = old.host.proof(owner, source, subject, leaf, "NATIVE_SEEDED_ACTIVE_DRAFT")
    reference = draft["preview_ref"]
    relay.prepared_identity(ledger, reference)
    counts = previous.live_counts(ledger)
    need(live["points_sha256"] != before["points_sha256"] and live["shape_key_sha256"] != before["shape_key_sha256"]
         and live["base_raw_sha256"] == before["base_raw_sha256"] and counts["combined"]-start_counts["combined"] == 3,
         "Seed was not a real separately metered private preview")
    return {"preview_ref": reference, "actual_draft": pin(leaf / "OPERATOR_SETUP_ACTUAL_MODERATE_PREVIEW.json"),
            "operator_prepared_only": True, "selected_by_model": False, "native_before": before, "native_active": live,
            "physical_source_triangle": 73271, "strength": args["strength"], "originals": originals,
            "setup_elapsed_ns": perf_counter_ns()-start, "setup_business": counts["combined"]-start_counts["combined"],
            "new_trials_in_formal": 0, "decision_not_given": True}


def handoff_text(seed_draft):
    return {"type": "text", "text": "preview_ref: " + seed_draft["preview_ref"], "text_elements": []}


def submit_audit(leaf, result, prompts, image, draft):
    tx = leaf / "app_protocol/TX.jsonl"
    frames = [row for _, row in production.stream(tx)] if tx.is_file() else []
    need(not any(row.get("method") == "turn/steer" for row in frames), "Frozen user prompts were supplemented")
    sent = [row["params"] for row in frames if row.get("method") == "turn/start"]
    need(len(sent) <= len(prompts), "Ordinary formal question is limited to one submission")
    for index, (prompt, actual) in enumerate(zip(prompts, sent)):
        inp = [{"type": "text", "text": prompt, "text_elements": []}]
        if index == 0 and image:
            inp.append({"type": "localImage", "path": image["path"]})
        if index == 0 and draft:
            inp.append(handoff_text(draft))
        need(inp == actual["input"] and actual["threadId"] == result["opened"]["thread_id"]
             and actual["model"] == production.model.MODEL and actual["effort"] == production.model.EFFORT,
             "Actual App dispatched something beyond the exact frozen question and current evidence handoff")
    return len(sent)


def execute(leaf, slot, asset, replay, phase, ready=None, plan=None, choice=None):
    start = perf_counter_ns()
    leaf.mkdir(parents=True, exist_ok=False)
    cap, duration = asset["cap"], asset["window_ns"]
    mode = asset["mode"]
    formal = phase == "formal"
    prompts = questions(mode) if formal else ()
    result = {"status": "failed", "phase": phase, "slot": slot, "case": asset["case"], "arm": asset["arm"],
              "mode": mode, "candidate": asset["product"], "turns": [], "count_actual_turns": 0, "plan": plan}
    owned = leaf / "OWNED_INPUT.json"
    put(owned, {"cases": {slot: asset}})
    engine = SimpleNamespace(ROOT=ROOT, SESSION=asset["session"], configure=configure)
    providers = {NATIVE, M4} if asset["operator_m4"] else {NATIVE}
    lock = RLock()
    meter = carrier.meter078.SecondTurnObserver(leaf, lambda db, stamp, packet: relay.stock.app_observe(db, stamp, packet, providers))
    image = draft = None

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
              patch.object(MODE.prior, "phase_scope", scope),
              old.host.owned(leaf, "s01", checked(asset["product"]), owned) as (owner, source, actual, config, subject)):
            result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            ownership = carrier.owned_m4(leaf, owner, asset) if asset["operator_m4"] else nullcontext()
            with ownership as companion:
                with MODE.ordinary(leaf, owner, source, actual["product"], config, asset, result, carrier.hook.stage_m4,
                                   companion, "preflight") as (ask, _, app, opened, catalog, ledger):
                    ops = catalog[NATIVE][TOOL]["inputSchema"]["properties"]["op"]
                    offered = set(ops.get("enum", [ops.get("const")]))
                    need(set(catalog) == providers and (relay.DECIDE in offered) == (asset["reviewed_draft_decision"] and mode != "wind"),
                         "Actual ordinary App tools changed authority or arm exposure")
                    if ready:
                        need(catalog == read(checked(ready["opened"]["catalog"])), "Formal actual App differs from gated tools")
                    if mode == "prepared":
                        draft = seed(leaf, ask, asset, owner, source, subject, ledger, result["native_before"], replay)
                        result["prepared_handoff"] = put(leaf / "PREPARED_DRAFT_HANDOFF.json", draft)
                    elif mode == "end_to_end":
                        image = MODE.stage_attachment(leaf)
                        result["front_attachment"] = put(leaf / "FRONT_ATTACHMENT.json", {"asset": image, "original": MODE.photo_pin(),
                            "frame": MODE.CASEBOOK["m6_first_user_image_artec_both_arms"]["image_ref"], "submitted_first_turn_only": True})
                    if formal:
                        send = app.send_request

                        def add_handoff(method, params):
                            if draft and method == "turn/start":
                                params = {**params, "input": [*params["input"], handoff_text(draft)]}
                            return send(method, params)

                        with patch.object(app, "send_request", add_handoff):
                            carrier.dispatch(leaf, app, opened, catalog, ledger, owner, result, prompts, lock, meter, image)
                    else:
                        result["preflight"] = qualify(leaf, ask, asset, draft, result["native_before"], owner, source, subject, ledger, choice, image)
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            if mode == "wind":
                need(result["native_before"] == result["native_after"] and not list((leaf / "delivery").glob("*.blend")),
                     "Readonly actual Wind surface changed")
        result["status"] = ("client_preflight_pass" if not formal else "turns_completed" if len(result["turns"]) == len(prompts)
                            and all(t["status"] == "pass" for t in result["turns"]) else "incomplete")
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = submit_audit(leaf, result, prompts, image, draft)
            if image and result["count_actual_turns"]:
                result["actual_model_user_front"] = MODE.actual_attachment(leaf, image)
            if (leaf / "BUDGET.sqlite").is_file():
                with patch.object(relay.counter, "CAP", cap):
                    nested = carrier.budget083.snapshot(leaf / "BUDGET.sqlite")
                nested["stock_wires"] = [pin(p) for p in sorted((leaf / "inside_m4").glob("*/*")) if p.is_file()]
                result["native_business"] = put(leaf / "INTERNAL_M4_BUSINESS.json", nested)
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns()-start
        put(leaf / "RESULT.json", result)
    print(slot, result["status"], result.get("failure", result.get("submission_audit_failed", "")), flush=True)
    return result


def closed(leaf, result):
    return carrier.cleaned(leaf, result) if result["mode"] == "wind" else previous.closed(leaf, result)


def qualify_b_choice(call, leaf, ref, session, view, photos, choice):
    readable = view["reviewed_draft"]
    menu = readable["choices"]
    need(readable["preview_ref"] == ref and readable["required_roles"] == CASEBOOK["requested_picture_roles"]
         and {r["role"]: r["sha256"] for r in readable["pictures"]} ==
         {name: row["actual_app_sha256"] for name, row in photos.items()}
         and set(menu) == {"retain_and_verify", "revert_and_verify"}
         and not readable.get("selected"), "Actual ordinary draft response did not offer both explicit choices with all four originals")
    arguments = {name: previous.read_action(menu[name + "_and_verify"], relay.DECIDE, {
        "op": relay.DECIDE, "session_id": session, "preview_ref": ref, "decision_ref": readable["decision_ref"], "decision": name,
    }) for name in ("retain", "revert")}
    put(leaf / "QUALIFICATION_OPERATOR_EXPLICIT_CHOICE.json", {"selection": choice, "identity": ref, "bound_menu": arguments,
        "choice_is_operator": True, "choice_not_in_formal_input": True})
    _, selected = call("QUALIFICATION_B_ACTUAL_CHOSEN_DECISION", arguments[choice])
    stages = selected["decision_stages"]
    need(stages["native_host_requests"] == 1 and selected["operation_id"] == readable["operation_id"]
         and stages["host_wall_ns"] > 0 and stages["revalidate"]["wall_ns"] > 0 and
         {r["role"]: r["sha256"] for r in selected["originals"]} == {r["role"]: r["sha256"] for r in readable["pictures"]},
         "Actual bundled decision lost its separately metered native stage or user originals")
    if choice == "retain":
        need(selected["review"]["checks"]["status"] == "pass" and stages["review"]["wall_ns"] > 0
             and stages["save_copy"]["wall_ns"] > 0 and stages["independent_reopen"]["wall_ns"] > 0,
             "Actual combined retain skipped an existing protection, disk or independent cold stage")
        proof = previous.decision_verified(leaf, selected["save_receipt"], selected, view)
    else:
        need(selected["status"] == "reverted" and selected["current_state"]["exact"] and
             selected["current_state"]["trial_attempts_used"] == 1 and not list((leaf/"delivery").glob("*.blend")),
             "Actual combined revert failed to restore this seeded geometry or preserve its trial count")
        proof = selected["current_state"]
    return {"state": selected["status"], "stage_costs": stages, "result": proof,
            "actual_choice_receipt": pin(leaf / "QUALIFICATION_B_ACTUAL_CHOSEN_DECISION.json")}


def qualify(leaf, ask, asset, draft, before, owner, source, subject, ledger, choice, image):
    if asset["mode"] != "prepared":
        return MODE.initial_preflight(leaf, asset, ask, image)

    started = perf_counter_ns()
    limit = started + asset["window_ns"]
    seed_charge = previous.live_counts(ledger)["combined"]
    receipts = []

    def used():
        return previous.live_counts(ledger)["combined"] - seed_charge

    def call(label, args):
        pre = used()
        need(pre < asset["cap"] and perf_counter_ns() < limit, "Physical App qualification reached its frozen budget")
        raw, body = ask(label, TOOL, args)
        need(not raw["isError"] and used()-pre == 1 and perf_counter_ns() < limit,
             f"Ordinary App did not execute {label} as one on-time stock request")
        result = pin(leaf / (label + ".json"))
        receipts.append({"proof": result, "op": args["op"], "actual_after": used(), "remaining": asset["cap"]-used()})
        return raw, body

    session, ref = asset["session"], draft["preview_ref"]
    id_args = {"session_id": session, "preview_ref": ref}
    if asset["reviewed_draft_decision"]:
        # Use only the current draft while leaving two ordinary requests for the decision.
        call("QUALIFICATION_READ_ACTUAL_DETAIL", {"op": "view_preview", **id_args, "view_set": "detail"})
        call("QUALIFICATION_READ_ACTUAL_CLOSEUP", {"op": "view_preview", **id_args, "view_set": "closeup"})
        call("QUALIFICATION_READ_ACTUAL_PORTRAIT", {"op": "view_preview", **id_args, "view_set": "portrait"})
    raw, view = call("QUALIFICATION_ACTUAL_DECISION_PNGS", {"op": "view_preview", **id_args, "view_set": "decision"})
    preview = read(checked(draft["actual_draft"]))["body"]
    photos = previous.open_four_photos(raw, view, preview)
    actual_roles = {role for role, row in photos.items() if row["published"]}
    expected_roles = previous.DECISION_ROLES if asset["reviewed_draft_decision"] else previous.DECISION_ROLES - {"portrait_before"}
    need(actual_roles == expected_roles and len(view["images"]) == 8 and
         len({row["sha256"] for row in view["images"]}) == 6,
         "Actual App view changed the original eight images, image identity or required links")
    remaining = asset["cap"]-used()
    if asset["reviewed_draft_decision"]:
        need(remaining == 2, "Actual B choice was not measured with exactly two remaining")
        terminal = qualify_b_choice(call, leaf, ref, session, view, photos, choice)
    elif choice == "retain":
        _, audit = call("QUALIFICATION_A_REVIEW", {"op": "review", **id_args})
        need(audit["status"] == "reviewed" and audit["checks"]["status"] == "pass", "A missed the separate ordinary review")
        _, saved = call("QUALIFICATION_A_SAVE", {"op": "commit", **id_args, "review_ref": audit["review_ref"],
                         "operation_id": "qualify-reviewed-a-086", "delivery": "save_copy_and_reopen"})
        follow = previous.read_action(saved["next_actions"]["verify_saved"], "verify_delivery")
        _, ready = call("QUALIFICATION_A_ORDINARY_COLD", follow)
        terminal = previous.decision_verified(leaf, saved, ready, preview)
    else:
        _, reverted = call("QUALIFICATION_A_REVERT", {"op": "revert", **id_args})
        need(reverted["status"] == "reverted" and reverted["base_evaluated_geometry_exact"], "Actual A did not revert its own draft")
        terminal = reverted
    final = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_QUALIFIED_DECISION")
    need(final == (draft["native_active"] if choice == "retain" else before),
         "Actual ordinary retain/revert did not preserve or restore the matching native mesh")
    return {"status": "passed", "four_actual_app_originals": photos, "expected_published_original_roles": sorted(actual_roles),
            "starts_from_preview": ref, "starts_from_native": draft["native_active"], "choice": choice, "decision": terminal,
            "actual_calls": receipts, "remaining_at_actual_view": remaining, "actual_total_after_seed": used(),
            "elapsed_after_seed_ns": perf_counter_ns()-started, "native_final": final, "no_model_launched": True}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--slot", choices=ORDER, required=True)
    cli.add_argument("--product", type=Path, required=True)
    cli.add_argument("--replay", type=Path, required=True)
    cli.add_argument("--choice", choices=("retain", "revert"), default="retain")
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation must not overwrite earlier raw work")
    leaf = ROOT / "consumer" / args.generation / args.slot
    result = execute(leaf, args.slot, intake(args.slot, args.product), read(args.replay), "preflight", choice=args.choice)
    raise SystemExit(0 if result["status"] == "client_preflight_pass" and closed(leaf, result) else 1)
