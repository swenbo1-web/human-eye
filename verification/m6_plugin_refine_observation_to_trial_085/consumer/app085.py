"""Qualify 085's held observation choices through the actual ordinary App."""
from argparse import ArgumentParser
from base64 import b64decode
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from replay085 import CASEBOOK, ROOT, checked, need, pin, previous, put, read

carrier = previous.prior
old, production, relay, MODE = previous.old, previous.production, previous.relay, previous.MODE
CAP, WINDOW_NS, NATIVE, M4, TOOL = previous.CAP, previous.WINDOW_NS, previous.NATIVE, previous.M4, previous.TOOL
GALLERY = ROOT / "fixture/GALLERY.json"
BASELINE = ROOT / "product_084_b/PRODUCT.json"
ORDER = tuple(CASEBOOK["formal"]["slot_order"])
QUESTIONS = {case: tuple(CASEBOOK["formal"][f"{case}_questions"]) for case in ("artec", "wind")}
BRIDGE = {**carrier.CASEBOOK, "cycle_id": CASEBOOK["cycle_id"]}
ORIGINAL_CONFIGURE = previous.ORIGINAL_CONFIGURE
ATTACHED = previous.ATTACHED


def intake(slot, product):
    need(slot in ORDER and (slot != "artec_A" or product.resolve() == BASELINE.resolve()),
         "085 ordinary slot or control product escaped its frozen source")
    case = "wind" if slot == "wind_B" else "artec"
    asset = old.lane(case, "B", product, pin(GALLERY))
    fixed = MODE.CASEBOOK["source_files"][case]["current"]
    need(all(asset["asset"][k] == fixed[k] for k in ("sha256", "bytes"))
         and ATTACHED()["sha256"] == CASEBOOK["formal"]["first_original_artec"]
         and carrier.hook.COMMIT == CASEBOOK["m4_unchanged"]["commit"]
         and carrier.hook.SOURCE == CASEBOOK["m4_unchanged"]["runtime_sha256"], "085 private source or unchanged M4 differs")
    if slot == "artec_A":
        actual = read(product)["product"]
        need(actual["commit"] == CASEBOOK["baseline_084_B"]["commit"]
             and actual["identity"]["source_sha256"] == CASEBOOK["baseline_084_B"]["source_sha256"], "Wrong exact 084 B baseline")
    return {**asset, "arm": slot[-1], "operator_m4": case == "artec", "reinspection": case == "artec",
            "continuation_actions": True, "observation_to_trial": slot.endswith("_B")}


def configure(leaf, owner, support, source, identity, asset):
    original = ORIGINAL_CONFIGURE(leaf, owner, support, source, identity, asset)
    settings = read(original)
    section = settings["local_refine"]["guided_reference"]
    section["continuation_actions"] = True
    if asset["observation_to_trial"]:
        section["observation_to_trial"] = True
    configured = leaf / "ARMED_OBSERVATION_TO_TRIAL.json"
    put(configured, settings)
    return configured


@contextmanager
def frozen_controller():
    need(QUESTIONS == carrier.QUESTIONS, "Natural 085 questions changed relative to identical public inputs")
    with patch.multiple(carrier, ROOT=ROOT, CASEBOOK=BRIDGE, QUESTIONS=QUESTIONS), patch.object(old, "configure", configure):
        yield


def actual_model_slot(leaf, slot, asset, ready, plan):
    with frozen_controller():
        return carrier.execute_cell(leaf, slot, asset, "formal", ready=ready, plan=plan)


def actual_originals(raw, body, expected):
    images = [b64decode(block["data"], validate=True) for block in raw["content"] if block["type"] == "image"]
    digests = [sha256(data).hexdigest() for data in images]
    need(digests == expected == [item["sha256"] for item in body["originals"]], "Actual App lost either original of the two-box pair")
    outputs = []
    for data, item in zip(images, body["originals"], strict=True):
        file = pin(Path(item["original_link"]))
        with Image.open(BytesIO(data)) as picture:
            picture.load()
            need(picture.format == "PNG" and list(picture.size) == item["size"], "Real regional original changed dimensions")
        need(file["sha256"] == item["sha256"] and file["bytes"] == len(data), "Real source original no longer opens")
        outputs.append(file)
    return outputs


def first_choice(asset, observation, expected):
    field = observation.get("observation_to_trial")
    pairs = {key: expected[key] for key in ("target", "reference", "feature", "preserve")}
    if not asset["observation_to_trial"]:
        options = observation["next_actions"]["inspect_changed_target_material_point"]["prepare_trial_if_selected"]
        need(field is None and options["choose_strength"] == [expected["strength"]] and
             {**options["arguments"], "strength": expected["strength"]} == expected,
             "Baseline did not expose the actual original explicit selected-action contract")
        return expected
    need(field["state"] == "point_evidence_available" and field["writes"] == 0
         and field["geometry_edit_authorized"] is False, "B observation does not grant editing authority")
    candidates = [row for row in field["candidates"] if all(row["selection"].get(k) == v for k, v in pairs.items())]
    (chosen,) = candidates
    action = chosen["next_request"]
    args = previous.read_action(action, "prepare_reference_trial")
    need(set(args) == {"op", "session_id", "observation_ref"} and
         args["session_id"] == expected["session_id"] and isinstance(args["observation_ref"], str)
         and chosen["target_triangle"] == CASEBOOK["engineering_only"]["source_face"]
         and action["choose_strength"] == [expected["strength"]] and
         not field.get("geometry_edit_authorized", False) and observation["writes"] == 0,
         "B selected preparation credential broadened authority, feature, strength or source")
    return {**args, "strength": expected["strength"]}


def trial(leaf, asset, operator, owner, source, subject, before, replay):
    requests = replay["historical_prefix_actions"]
    phases = []
    regions = []
    reinspections = []
    for step, req in enumerate(requests, start=2):
        tag = f"ACTUAL_ORIGINAL_OBSERVATION_{step:02}"
        raw, body, rp = operator.call(tag, req)
        if step == 2:
            need(not raw["isError"] and body["status"] == "gallery_ready", "Missing actual normal gallery source")
        elif step in (3, 4):
            need(not raw["isError"] and body["status"] == "point_reinspected"
                 and body["requested_original"]["pixel"] == req["target"]["pixel"] and body["writes"] == 0,
                 "Actual M4 stock failed to reinspect the recorded original caller point")
            reinspections.append({**carrier.confirm_nested_picture(leaf, raw), "receipt": rp})
        elif step == 5:
            need(raw["isError"] and body["error"] == "local_refine_expression_observation_arguments_invalid",
                 "Actual old coarse request no longer preserves the rejection")
        elif step in (6, 7):
            need(not raw["isError"] and body["status"] == "regional_reference_compared" and body["writes"] == 0,
                 "Actual selected box query did not return the recorded ordinary region")
            regions.append({"receipt": rp, "body": body, "actual_app_originals": actual_originals(
                raw, body, replay["original_pngs_by_box"][step-6])})
        phases.append(rp)
    need(previous.live_counts(operator.ledger) == {"ordinary_scene_business": 6, "actual_nested_m4_business": 6, "combined": 12},
         "Measured ordinary two-box prefix did not use exactly twelve actual scene calls")

    # The engineering caller explicitly chooses the first box again after both are observed.
    selected = first_choice(asset, regions[0]["body"], replay["actual_selected_old_full_prepare"])
    _, _, blocked = operator.call("ACTUAL_Q1_SELECTED_PREPARATION_DENIED", selected, blocked=True)
    ending = old.host.proof(owner, source, subject, leaf, "NATIVE_AT_EXACT_FIRST_QUESTION_END")
    need(ending == before, "Read-only observation produced actual geometry or trial state")
    auth = operator.second_question()
    chosen = put(leaf / "REAL_OPERATOR_SELECTS_FIRST_OBSERVATION_AFTER_SECOND.json", {
        "input": selected, "source_observation": regions[0]["receipt"], "later_observation": regions[1]["receipt"],
        "unchanged_pair": replay["actual_selected_old_full_prepare"], "first_observation_selected": True,
        "chosen_strength": selected["strength"], "authority": auth, "not_a_model_selection": True})
    raw, prepared, preparation = operator.call("ACTUAL_SELECTED_PREPARATION_AFTER_SECOND_QUESTION", selected)
    result = {"actual_prefix": phases, "actual_regional_originals": [r["actual_app_originals"] for r in regions],
              "all_prior_observations_zero_native_change": True, "actual_m4": reinspections, "real_q1_refusal": blocked,
              "operator_q2_receipt": auth, "confirmed_first_selection": chosen, "preparation": preparation,
              "observed_selection_triangle": CASEBOOK["engineering_only"]["source_face"]}
    put(leaf / "ACTUAL_MAIN_PREPARATION_STAGE.json", {"raw": preparation, "body": prepared, "selected": chosen})
    need(not raw["isError"] and prepared["status"] == "prepared" and prepared["writes"] == 0
         and prepared["moved_vertex_count"] == 0 and prepared["trial_attempts_remaining"] == 1
         and prepared["source_region"]["region_ref"]["source_triangle_indices"] == [CASEBOOK["engineering_only"]["source_face"]]
         and prepared.get("selected_observation_ref") == selected.get("observation_ref")
         and old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_ACTUAL_PREPARE") == before,
         "Chosen original positive did not return motion-free preparation at the exact authored material address")
    return {**result, **finish_at_current_draft(leaf, asset, operator, owner, source, subject, before, prepared)}


def finish_at_current_draft(leaf, asset, operator, owner, source, subject, before, prepared):
    enter = previous.read_action(prepared["next_actions"]["preview"], "preview")
    raw, preview, draft = operator.call("ACTUAL_PREVIEW_VIA_PREPARED_ACTION", enter)
    need(not raw["isError"] and preview["status"] == "previewed" and
         preview["surface_estimate"]["same_side_history"]["guided_reference_relation_ref"] == enter["relation_ref"],
         "True explicit preview did not use the selected comparison and no replacement was attempted")
    ref = preview["preview_ref"]
    active = old.host.proof(owner, source, subject, leaf, "NATIVE_SELECTED_DRAFT")
    need(active["points_sha256"] != before["points_sha256"] and active["shape_key_sha256"] != before["shape_key_sha256"]
         and active["base_raw_sha256"] == before["base_raw_sha256"], "True ordinary preview did not change only the editable geometry")
    ticket = {"session_id": asset["session"], "preview_ref": ref}
    rgba, view, photos = operator.call("ACTUAL_DECISION_FOUR_PICTURES", {"op": "view_preview", **ticket, "view_set": "decision"})
    need(not rgba["isError"] and view["preview_ref"] == ref and view["status"] == "preview_view",
         "Actual ordinary App did not return the decision photos")
    four = previous.open_four_photos(rgba, view, preview)
    raw, review, reviewed = operator.call("ACTUAL_PROTECTION_REVIEW", {"op": "review", **ticket})
    need(not raw["isError"] and review["status"] == "reviewed" and review["preview_ref"] == ref
         and review["checks"]["status"] == "pass" and review["checks"]["contact_and_face_orientation"]["status"] == "pass",
         "Actual ordinary draft failed protection review")
    operation = "consumer-selected-085"
    commit = {"op": "commit", **ticket, "review_ref": review["review_ref"], "delivery": "save_copy_and_reopen", "operation_id": operation}
    decision = put(leaf / "REAL_OPERATOR_CHOSES_SEEN_DRAFT.json",
                   {"phase": operator.phase, "thread": operator.thread, "chosen_preview": ref, "four_actually_received": four,
                    "reviewed": reviewed, "operator": True, "not_a_model_selection": True})
    raw, saved, save = operator.call("ACTUAL_SELECTED_SAVE", commit)
    need(not raw["isError"] and saved["status"] == "saved" and saved["operation_id"] == operation,
         "Actual selected save was refused")
    verify = previous.read_action(saved["next_actions"]["verify_saved"], "verify_delivery",
                                  {"op": "verify_delivery", "session_id": asset["session"], "operation_id": operation})
    raw, after, check = operator.call("ACTUAL_ORDINARY_INDEPENDENT_REOPEN", verify)
    need(not raw["isError"], "Actual selected save did not reach normal independent readback")
    proof = previous.decision_verified(leaf, saved, after, preview)
    counts = previous.live_counts(operator.ledger)
    need(counts == {"ordinary_scene_business": 12, "actual_nested_m4_business": 6, "combined": CAP},
         "The actual complete shared scene chain did not end at the one frozen cap")
    return {"status": "passed", "preview": draft, "decision_view": photos, "four_actual_app_inline_images": four,
            "review": reviewed, "operator_selection": decision, "actual_save": save, "ordinary_verification": check,
            "independent_actual_reopen": proof, "operator_native_active": active, "total_actual_scene_requests": counts}


def qualify(leaf, slot, asset, replay):
    if slot == "wind_B":
        with frozen_controller():
            return carrier.execute_cell(leaf, slot, asset, "preflight")
    start = perf_counter_ns()
    leaf.mkdir(parents=True, exist_ok=False)
    result = {"status": "failed", "phase": "actual_operator_preflight", "slot": slot, "case": asset["case"],
              "arm": asset["arm"], "candidate": asset["product"], "turns": [], "count_actual_turns": 0}
    owned = leaf / "OWNED_INPUT.json"
    put(owned, {"cases": {slot: asset}})
    image = None
    try:
        engine = SimpleNamespace(ROOT=ROOT, SESSION=asset["session"], configure=configure)
        with (frozen_controller(), patch.object(old, "ROOT", ROOT), patch.object(old.host, "target", engine),
              patch.multiple(old.host, SLOTS={"s01": slot}, CAP=CAP),
              patch.multiple(production, relay=relay.prior.m6, CAP=CAP),
              patch.object(relay.counter, "CAP", CAP), patch.object(MODE, "make_routes", carrier.make_routes),
              patch.object(MODE, "state_audit", relay.audit), patch.object(MODE.prior, "phase_scope", carrier.scope),
              old.host.owned(leaf, "s01", checked(asset["product"]), owned) as (owner, source, actual, config, subject)):
            result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            with carrier.owned_m4(leaf, owner, asset) as companion:
                with MODE.ordinary(leaf, owner, source, actual["product"], config, asset, result, carrier.hook.stage_m4,
                                   companion, "preflight") as (_, _, app, opened, catalog, ledger):
                    metadata = catalog[NATIVE][TOOL]
                    properties = metadata["inputSchema"]["properties"]
                    operations = set(properties["op"]["enum"])
                    short = asset["observation_to_trial"]
                    need(set(catalog[M4]) == {relay.M4_TOOL} and relay.REINSPECT in operations and
                         ("observation_ref" in properties) == short and ("observation_to_trial" in metadata["description"]) == short,
                         "Actual ordinary App cannot discover the agreed short option or exposed it on A")
                    image = MODE.stage_attachment(leaf)
                    result["front_attachment"] = put(leaf / "FRONT_ATTACHMENT.json", {"asset": image, "original": ATTACHED(),
                        "frame": MODE.CASEBOOK["m6_first_user_image_artec_both_arms"]["image_ref"], "no_model_turn_in_qualification": True})
                    test = previous.ActualOperator(leaf, app, opened, ledger, carrier.scope(asset), result)
                    result["actual_operator_chain"] = trial(leaf, asset, test, owner, source, subject,
                                                           result["native_before"], replay)
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            need(result["native_after"] == result["actual_operator_chain"]["operator_native_active"],
                 "Actual readback changed the selected editable geometry")
        result["status"] = "client_preflight_pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = MODE.submitted(leaf, result.get("opened"), (), image)
            if (leaf / "BUDGET.sqlite").is_file():
                nested = carrier.budget083.snapshot(leaf / "BUDGET.sqlite")
                nested["stock_wires"] = [pin(p) for p in sorted((leaf / "inside_m4").glob("*/*")) if p.is_file()]
                result["native_business"] = put(leaf / "INTERNAL_M4_BUSINESS.json", nested)
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns() - start
        put(leaf / "RESULT.json", result)
    print(slot, result["status"], result.get("failure", result.get("submission_audit_failed", "")), flush=True)
    return result


def closed(leaf, result):
    return carrier.cleaned(leaf, result) if result["case"] == "wind" else previous.closed(leaf, result)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--slot", choices=ORDER, required=True)
    cli.add_argument("--product", type=Path, required=True)
    cli.add_argument("--replay", type=Path, required=True)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation must stay in the 085 raw tree")
    leaf = ROOT / "consumer" / args.generation / args.slot
    result = qualify(leaf, args.slot, intake(args.slot, args.product), read(args.replay))
    raise SystemExit(0 if result["status"] == "client_preflight_pass" and closed(leaf, result) else 1)
