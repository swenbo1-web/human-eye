"""Run 084 ordinary App qualification and the unchanged formal App carrier."""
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

from replay084 import CASEBOOK, ROOT, checked, need, pin, prior, put, read

HERE = Path(__file__).resolve().parent
old, production, relay = prior.old, prior.production, prior.relay
CAP, WINDOW_NS, NATIVE, M4, TOOL = prior.CAP, prior.WINDOW_NS, prior.NATIVE, prior.M4, prior.TOOL
MODE = prior.prior
ATTACHED = MODE.photo_pin
GALLERY = ROOT / "fixture/GALLERY.json"
ORDER = tuple(row["id"] for row in CASEBOOK["fresh_slots"])
QUESTIONS = {"artec": tuple(CASEBOOK["user_input"]["questions"])}
BRIDGE = {**prior.CASEBOOK, "cycle_id": CASEBOOK["cycle_id"]}
ORIGINAL_CONFIGURE = old.configure
EDIT_OPERATIONS = {"prepare_reference_trial", "preview", "review", "commit", "revert", "verify_delivery"}
DECISION_ROLES = {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}


def intake(slot, product):
    need(slot in ORDER, "084 deliberately has no model or App Wind slot")
    asset = old.lane("artec", "B", product, pin(GALLERY))
    freeze = MODE.CASEBOOK["source_files"]["artec"]["current"]
    need(all(asset["asset"][key] == freeze[key] for key in ("sha256", "bytes"))
         and ATTACHED()["sha256"] == CASEBOOK["user_input"]["front_png_sha256"]
         and prior.hook.COMMIT == CASEBOOK["m4_both_arms"]["commit"]
         and prior.hook.SOURCE == CASEBOOK["m4_both_arms"]["runtime_sha256"],
         "084 private App source image, topology provenance or fixed M4 differs")
    return {**asset, "arm": slot[-1], "operator_m4": True, "reinspection": True,
            "continuation_actions": slot == "artec_B"}


def configure(leaf, owner, support, source, identity, asset):
    original = ORIGINAL_CONFIGURE(leaf, owner, support, source, identity, asset)
    if not asset["continuation_actions"]:
        return original
    settings = read(original)
    settings["local_refine"]["guided_reference"]["continuation_actions"] = True
    configured = leaf / "ARMED_CONTINUATION_GUIDANCE.json"
    put(configured, settings)
    return configured


@contextmanager
def frozen_controller():
    need(QUESTIONS["artec"] == tuple(prior.QUESTIONS["artec"]), "Natural 083 prompts must match 084 exactly")
    with patch.multiple(prior, ROOT=ROOT, CASEBOOK=BRIDGE, QUESTIONS=QUESTIONS), patch.object(old, "configure", configure):
        yield


def formal_slot(leaf, slot, asset, ready, plan):
    with frozen_controller():
        return prior.execute_cell(leaf, slot, asset, "formal", ready=ready, plan=plan)


def live_counts(ledger):
    with relay.counter.connect(ledger) as db:
        outer = db.execute("SELECT COUNT(*) FROM requests WHERE wire_sent_ns IS NOT NULL").fetchone()[0]
        nested = db.execute("SELECT COUNT(*) FROM m4_business_083 WHERE sent_ns IS NOT NULL").fetchone()[0]
    return {"ordinary_scene_business": outer, "actual_nested_m4_business": nested, "combined": outer+nested}


class ActualOperator:
    """One ordinary App thread, with separate exact operator permissions under one cap."""

    def __init__(self, leaf, app, opened, ledger, ops, result):
        self.leaf, self.app, self.opened, self.ledger, self.ops, self.result = leaf, app, opened, ledger, ops, result
        self.thread = opened["thread_id"]
        self.phase = 1
        self.begin = perf_counter_ns()
        self.deadline = self.begin + WINDOW_NS
        self._prove_same_thread("OPERATOR_FIRST_QUESTION_THREAD")
        put(leaf / "OPERATOR_ACTUAL_WINDOW.json", {"thread": self.thread, "phase": 1, "begin_ns": self.begin,
             "deadline_ns": self.deadline, "actual_scene_budget": CAP,
             "no_model_turn_submitted": True, "native_os_host": True})

    def _prove_same_thread(self, label):
        params = {"threadId": self.thread, "includeTurns": False}
        reply = self.app.request("thread/read", params, timeout_s=20)
        thread = reply.get("thread") or {}
        need(thread.get("id") == self.thread, "Actual ordinary App thread changed across private engineer phases")
        purpose = {"rpc": "thread/read", "request": params, "actual_app_reply": reply, "received_ns": perf_counter_ns()}
        return put(self.leaf / (label+".json"), purpose)

    def second_question(self):
        need(self.phase == 1 and perf_counter_ns() < self.deadline, "No duplicate or expired qualification authorization")
        body = self._prove_same_thread("OPERATOR_SECOND_QUESTION_THREAD")
        self.phase = 2
        return put(self.leaf / "OPERATOR_SECOND_QUESTION_AUTHORIZATION.json", {
            "actual_same_thread_readback": body, "thread": self.thread, "phase": self.phase,
            "permitted_act": "one isolated stroke and review before operator explicitly chooses whether to save",
            "real_operator_authority": True, "not_a_model_turn": True,
            "same_deadline_ns": self.deadline, "counts_before_editable_phase": live_counts(self.ledger)})

    def call(self, label, args, *, blocked=False):
        op = args["op"]
        charge = 4 if op == relay.REINSPECT else 1
        before = live_counts(self.ledger)
        exposed = blocked or self.phase == 2 or op not in EDIT_OPERATIONS
        need(exposed and perf_counter_ns() < self.deadline and before["combined"] + charge <= CAP,
             "Actual operator request fell outside the frozen phase, time or scene budget")
        grant = None
        if not blocked:
            grant = relay.prior.m6.grant(self.ledger, TOOL, args, self.ops)
            with relay.counter.connect(self.ledger) as db, relay.counter._transaction(db):
                count = db.execute("UPDATE grant063 SET due_ns=MIN(due_ns,?) WHERE grant_id=? AND sequence IS NULL",
                                   (self.deadline, grant)).rowcount
                need(count == 1, "Actual operator lost its single bounded ordinary grant")
        raw = production.ARCHIVE.APP.old.invoke(self.app, self.opened, NATIVE, TOOL, args, self.result["calls"])
        body = production.decode(raw)
        after = live_counts(self.ledger)
        elapsed = perf_counter_ns()
        receipt = put(self.leaf / (label+".json"), {"request": args, "grant": grant, "reply": raw, "body": body,
            "before": before, "after": after, "phase": self.phase, "deadline_ns": self.deadline,
            "received_ns": elapsed, "thread": self.thread})
        need(elapsed <= self.deadline and after["combined"] <= CAP, "Actual operator response missed overall bound")
        if blocked:
            need(self.phase == 1 and op in EDIT_OPERATIONS and before == after and raw["isError"],
                 "Q1 editing request escaped the real ordinary relay policy")
        else:
            need(1 <= after["combined"]-before["combined"] <= charge, "Actual ordinary request or nested cost lost")
        return raw, body, receipt


def read_action(action, operation, expected=None):
    need(isinstance(action, dict) and action.get("tool") == TOOL and
         isinstance(args := action.get("arguments"), dict) and args.get("op") == operation,
         f"Missing executable ordinary action for {operation}")
    if expected is not None:
        need(args == expected, f"Ordinary {operation} action changed selected parameters")
    return args


def open_four_photos(raw, view, preview, *, require_change=True):
    reference = preview["preview_ref"]
    stages = {"before": view["base_geometry_sha256"], "preview": view["evaluated_geometry_sha256"]}
    selected = {}
    for row in view["images"]:
        if row.get("role") not in DECISION_ROLES:
            continue
        index = row["content_index"]
        inline = raw["content"][index]
        data = b64decode(inline["data"], validate=True)
        digest = sha256(data).hexdigest()
        with Image.open(BytesIO(data)) as png:
            png.load()
            shape = png.size
            need(png.format == "PNG", "Actual App block was not the original PNG")
        need(inline["type"] == "image" and inline["mimeType"] == "image/png" and
             shape == (row["width"], row["height"]) and digest == row["sha256"] and len(data) == row["bytes"]
             and row["preview_ref"] == reference and row["evaluated_geometry_sha256"] == stages[row["state"]],
             "App decision picture changed stage, current preview, dimensions or native identity")
        deliver = [entry for entry in view["originals_delivery"]["files"] if
                   entry["sha256"] == digest and entry["role"] == row["role"]]
        link = None
        if deliver:
            found, = deliver
            link = pin(Path(found["path"]))
            need(link["sha256"] == digest and link["bytes"] == len(data), "Published original differs from actual App block")
        selected[row["role"]] = {**row, "actual_app_sha256": digest, "published": link}
    need(set(selected) == DECISION_ROLES, "Four required actual App picture roles did not arrive")
    if require_change:
        need(len({row["sha256"] for row in selected.values()}) == 4, "Probe actual pictures did not distinguish before/after")
    for role in ("closeup", "portrait"):
        need(selected[f"{role}_before"]["camera"] == selected[f"{role}_preview"]["camera"],
             "Ordinary fixed camera changed between before and preview")
    return selected


def ordinary_originals(raw, body, original_ids):
    rows = body["images"]
    need(not raw["isError"] and body["status"] == "gallery_ready"
         and {row["image_ref"] for row in rows} == set(original_ids), "Expected both exact gallery originals")
    received = {sha256(b64decode(block["data"], validate=True)).hexdigest(): block
                for block in raw["content"] if block["type"] == "image"}
    found = {}
    for row in rows:
        raw_png = b64decode(received[row["sha256"]]["data"], validate=True)
        source = pin(Path(row["original_link"]))
        with Image.open(BytesIO(raw_png)) as picture:
            need(list(picture.size) == row["size"] and picture.format == "PNG", "Exact App gallery dimensions changed")
            picture.load()
        need(sha256(raw_png).hexdigest() == source["sha256"] and len(raw_png) == source["bytes"] and
             row["sha256"] == source["sha256"], "Actual issued gallery original differs from its path")
        found[row["image_ref"]] = source
    return found


def decision_verified(leaf, commit, verified, preview):
    inside = Path(commit["path"]).resolve(strict=True)
    saved = pin(inside)
    result = verified["verification"]
    native = result["readback"]
    cold = result["process"]
    need(inside.is_relative_to((leaf / "delivery").resolve()) and commit["status"] == "saved" and
         commit["preview_ref"] == preview["preview_ref"] and saved["sha256"] == commit["saved_sha256"]
         and saved["bytes"] == commit["bytes"] and verified["operation_id"] == commit["operation_id"]
         and verified["status"] == "verified" and verified["saved_file_unchanged"] and verified["verified"]
         and verified["save_reapplied"] is False and verified["verification_cache_hit"] is False
         and verified["saved_file"]["sha256"] == saved["sha256"] and cold["pid"] == native["pid"]
         and cold["pid"] != commit["saved_host_pid"] and cold["exit_code"] == 0 and cold["process_reaped"]
         and native["layer_value"] == 1 and all(native["checks"].values())
         and Path(native["path"]).resolve() == inside and native["evaluated_geometry_sha256"] == commit["evaluated_geometry_sha256"]
         and native["restored_geometry_sha256"] == commit["evaluated_geometry_sha256"]
         and native["base_geometry_sha256_from_zero_weight"] == commit["base_geometry_sha256"]
         and native["shape_key_coordinate_sha256"] == commit["shape_key_coordinate_sha256"],
         "Ordinary verified result did not independently reopen the actual editable saved native state")
    return {"saved": saved, "operation_id": commit["operation_id"], "live_pid": commit["saved_host_pid"],
            "new_blender_pid": native["pid"], "verification": pin(Path(result["readback_record"])),
            "receipt": pin(Path(verified["verification_receipt"])), "markdown_link": verified["markdown_link"],
            "active_geometry_sha256": native["evaluated_geometry_sha256"], "native_checks": native["checks"]}


def trial(leaf, asset, operator, owner, source, subject, before, replay):
    answers = {}
    for n, request in zip((3, 4, 7), replay["three_actual_old_argument_rejections"], strict=True):
        raw, failed, record = operator.call(f"ACTUAL_083_DIAGNOSIS_{n:02}", request)
        need(raw["isError"] and failed["error"] == "local_refine_expression_observation_arguments_invalid",
             "Actual old request unexpectedly gained lookup, selection or editing authority")
        if asset["continuation_actions"]:
            selected = failed["caller_selected_current"]
            need(selected.get("image_ref") and failed["writes"] == 0 and not failed["geometry_edit_authorized"]
                 and (selected.get("box") == request["target"].get("box") if "box" in selected else
                      selected.get("pixel") == request["target"].get("pixel"))
                 and failed["selection_needed"] == ["historical original and corresponding location", "comparison feature"],
                 "B changed the caller's current location or chose a missing historical point")
        answers[str(n)] = record

    exact_horizontal = replay["first_actual_q2_exact_missing_originals"]
    raw, missing, unavailable = operator.call("PROJECT_ONLY_UNSENT_ACTUAL_ORIGINALS_COMPARE", exact_horizontal)
    need(raw["isError"] and "guided_reference_read_exact_original_images_first" in missing["error"],
         "Actual exact comparison bypassed the separately received original PNGs")
    image_ids = [exact_horizontal[side]["image_ref"] for side in ("target", "reference")]
    gallery = {"op": "reference_gallery", "session_id": asset["session"], "image_refs": image_ids}
    if asset["continuation_actions"]:
        next_actions = missing["next_actions"]
        gallery = read_action(next_actions["read_missing_originals"], "reference_gallery", gallery)
        read_action(next_actions["retry_after_originals"], "compare_reference", exact_horizontal)
        need(missing["writes"] == 0 and not missing["geometry_edit_authorized"],
             "Missing originals response claimed edit authority")
    else:
        need("read_missing_originals" not in (missing.get("next_actions") or {}), "A already supplied B-equivalent exact source action")
    rgba, body, photo_receipt = operator.call("ACTUAL_EXACT_CURRENT_AND_HISTORY_ORIGINALS", gallery)
    originals = ordinary_originals(rgba, body, image_ids)
    raw, comparison, compared = operator.call("ACTUAL_HORIZONTAL_73263_WITH_ORIGINALS", exact_horizontal)
    need(not raw["isError"] and comparison["transfer"] == "supported" and comparison["target"]["triangle"] == 73263
         and comparison["writes"] == 0 and "locate" in comparison["next_actions"],
         "Old real supported horizontal comparison failed ordinary replay")
    choose_prepare(asset, comparison, {**exact_horizontal, "op": "prepare_reference_trial", "strength": "moderate"})

    reinspect = {"op": relay.REINSPECT, "session_id": asset["session"], "target": exact_horizontal["target"]}
    angle_raw, angle, angle_receipt = operator.call("ACTUAL_SELECTED_POINT_CHILD_THROUGH_M4", reinspect)
    need(not angle_raw["isError"] and angle["status"] == "point_reinspected" and angle["writes"] == 0
         and angle["original"]["triangle"] == comparison["target"]["triangle"]
         and angle["current_address"] == exact_horizontal["target"],
         "Actual M4 child did not retain the explicitly selected current material point")
    reinspection = prior.confirm_nested_picture(leaf, angle_raw)
    need(reinspection["png_sha256"] == angle["oblique"]["original_png"]["sha256"], "Actual App child PNG identity not exact")

    exact_cheekward = replay["old_exact_cheekward_compare"]
    prepare = {k: v for k, v in exact_cheekward.items() if k != "measurement_detail"}
    prepare.update(op="prepare_reference_trial", strength="moderate")
    _, _, rejected = operator.call("ACTUAL_Q1_PREPARE_NOT_AUTHORIZED", prepare, blocked=True)
    first = old.host.proof(owner, source, subject, leaf, "NATIVE_AT_EXACT_FIRST_QUESTION_END")
    need(first == before, "Read-only first operator phase touched an editable coordinate")
    authority = operator.second_question()
    raw, proof, selected = operator.call("ACTUAL_SIGNED_73260_EXACT_COMPARISON", exact_cheekward)
    need(not raw["isError"] and proof["status"] == "reference_compared" and proof["transfer"] == "supported"
         and proof["target"]["triangle"] == 73260 and proof["writes"] == 0,
         "True signed 73260 ordinary comparison did not support the selected current point")
    action = choose_prepare(asset, proof, prepare)
    raw, prepared, prepared_receipt = operator.call("ACTUAL_EXPLICIT_PREPARE", action)
    need(not raw["isError"] and prepared["status"] == "prepared" and prepared["writes"] == 0
         and prepared["moved_vertex_count"] == 0 and prepared["trial_attempts_remaining"] == 1
         and old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_ACTUAL_PREPARE") == before,
         "Preparation made an unauthorized early native draft")
    enter = read_action(prepared["next_actions"]["preview"], "preview")
    raw, preview, draft_receipt = operator.call("ACTUAL_PREVIEW_VIA_PREPARED_ACTION", enter)
    need(not raw["isError"] and preview["status"] == "previewed", "Real explicit preview failed")
    ref = preview["preview_ref"]
    active = old.host.proof(owner, source, subject, leaf, "NATIVE_SELECTED_DRAFT")
    need(active["points_sha256"] != before["points_sha256"] and
         active["shape_key_sha256"] != before["shape_key_sha256"] and
         active["base_raw_sha256"] == before["base_raw_sha256"],
         "True preview did not change the owned editable surface")
    ticket = {"session_id": asset["session"], "preview_ref": ref}
    rgba, view, photo_view = operator.call("ACTUAL_DECISION_FOUR_PICTURES", {"op": "view_preview", **ticket, "view_set": "decision"})
    need(not rgba["isError"] and view["preview_ref"] == ref and view["status"] == "preview_view",
         "Decision pictures were not delivered from the checked active preview")
    four = open_four_photos(rgba, view, preview)
    raw, review, reviewed = operator.call("ACTUAL_PROTECTION_REVIEW", {"op": "review", **ticket})
    need(not raw["isError"] and review["status"] == "reviewed" and review["preview_ref"] == ref
         and review["checks"]["status"] == "pass" and review["checks"]["contact_and_face_orientation"]["status"] == "pass",
         "Active draft did not pass the actual ordinary protect/geometry review")
    operation = "consumer-selected-084"
    commit = {"op": "commit", "session_id": asset["session"], "preview_ref": ref, "review_ref": review["review_ref"],
              "delivery": "save_copy_and_reopen", "operation_id": operation}
    selection = put(leaf / "REAL_OPERATOR_CHOSES_SEEN_DRAFT.json", {"phase": operator.phase, "thread": operator.thread,
        "chosen_preview": ref, "reviewed": reviewed, "four_actually_received": four,
        "decision_ns": perf_counter_ns(), "operator": True, "not_a_model_selection": True})
    raw, saved, saved_receipt = operator.call("ACTUAL_SELECTED_SAVE", commit)
    need(not raw["isError"] and saved["status"] == "saved" and saved["operation_id"] == operation,
         "User-authorized operator save did not produce one real selected file")
    check = read_action(saved["next_actions"]["verify_saved"], "verify_delivery",
                        {"op": "verify_delivery", "session_id": asset["session"], "operation_id": operation})
    raw, after, verify_receipt = operator.call("ACTUAL_ORDINARY_INDEPENDENT_REOPEN", check)
    need(not raw["isError"], "Normal independent reopen refused after actual save")
    verified = decision_verified(leaf, saved, after, preview)
    counts = live_counts(operator.ledger)
    need(counts["combined"] <= CAP and counts["actual_nested_m4_business"] == 3 and
         len(list((leaf / "delivery").glob("*.blend"))) == 1,
         "Actual whole qualified operator chain exceeded its count or produced extra files")
    return {"status": "passed", "three_replayed_parameter_denials": answers, "missing_originals": unavailable,
            "gallery": photo_receipt, "real_originals": originals, "explicit_horizontal_compare": compared,
            "actual_child_same_point": {**reinspection, "receipt": angle_receipt}, "q1_prepare_denied": rejected,
            "operator_q2_receipt": authority, "signed_comparison": selected, "preparation": prepared_receipt,
            "preview": draft_receipt, "decision_view": photo_view, "four_actual_app_inline_images": four,
            "review": reviewed, "operator_selection": selection, "actual_save": saved_receipt,
            "ordinary_verification": verify_receipt, "independent_actual_reopen": verified,
            "operator_native_active": active, "total_actual_scene_requests": counts}


def choose_prepare(asset, proof, selected):
    options = (proof.get("next_actions") or {}).get("prepare_with_confirmed_strength")
    if asset["continuation_actions"]:
        matched = [action for action in options or () if action["arguments"].get("strength") == selected["strength"]]
        need(len(matched) == 1 and len({action["arguments"]["strength"] for action in options}) == len(options)
             and "choose" in proof["preparation_conditions"].lower()
             and proof.get("geometry_edit_authorized") is not True,
             "Actual B proposal omitted explicit strength choice or claimed current authority")
        return read_action(matched[0], "prepare_reference_trial", selected)
    need(not options, "A already supplies B-equivalent preparation continuations")
    return selected


def qualify_slot(leaf, slot, asset, replay):
    start = perf_counter_ns()
    leaf.mkdir(exist_ok=False, parents=True)
    result = {"status": "failed", "phase": "actual_operator_preflight", "slot": slot, "case": asset["case"],
              "arm": asset["arm"], "candidate": asset["product"], "turns": [], "count_actual_turns": 0}
    intake_file = leaf / "OWNED_INPUT.json"
    put(intake_file, {"cases": {slot: asset}})
    image = None
    try:
        engine = SimpleNamespace(ROOT=ROOT, SESSION=asset["session"], configure=configure)
        with (frozen_controller(), patch.object(old, "ROOT", ROOT), patch.object(old.host, "target", engine),
              patch.multiple(old.host, SLOTS={"s01": slot}, CAP=CAP),
              patch.multiple(production, relay=relay.prior.m6, CAP=CAP),
              patch.object(relay.counter, "CAP", CAP),
              patch.object(MODE, "make_routes", prior.make_routes),
              patch.object(MODE, "state_audit", relay.audit), patch.object(MODE.prior, "phase_scope", prior.scope),
              old.host.owned(leaf, "s01", checked(asset["product"]), intake_file) as (owner, source, actual, config, subject)):
            result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            with prior.owned_m4(leaf, owner, asset) as companion:
                with MODE.ordinary(leaf, owner, source, actual["product"], config, asset, result, prior.hook.stage_m4,
                                   companion, "preflight") as (_, _, app, opened, catalog, ledger):
                    metadata = catalog[NATIVE][TOOL]
                    operations = set(metadata["inputSchema"]["properties"]["op"]["enum"])
                    need(set(catalog[M4]) == {relay.M4_TOOL} and relay.REINSPECT in operations
                         and ("prepare_with_confirmed_strength" in metadata["description"]) == asset["continuation_actions"],
                         "Actual two-provider directory does not match the fixed ordinary product")
                    image = MODE.stage_attachment(leaf)
                    result["front_attachment"] = put(leaf / "FRONT_ATTACHMENT.json", {"asset": image, "original": ATTACHED(),
                        "frame": MODE.CASEBOOK["m6_first_user_image_artec_both_arms"]["image_ref"], "no_model_turn_in_qualification": True})
                    operator = ActualOperator(leaf, app, opened, ledger, prior.scope(asset), result)
                    result["actual_operator_chain"] = trial(leaf, asset, operator, owner, source, subject,
                                                           result["native_before"], replay)
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            need(result["native_after"] == result["actual_operator_chain"]["operator_native_active"],
                 "Qualification private save/reopen touched the selected editable result")
        result["status"] = "client_preflight_pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = MODE.submitted(leaf, result.get("opened"), (), image)
            if (leaf / "BUDGET.sqlite").is_file():
                nested = prior.budget083.snapshot(leaf / "BUDGET.sqlite")
                nested["stock_wires"] = [pin(p) for p in sorted((leaf / "inside_m4").glob("*/*")) if p.is_file()]
                result["native_business"] = put(leaf / "INTERNAL_M4_BUSINESS.json", nested)
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns() - start
        put(leaf / "RESULT.json", result)
    print(slot, result["status"], result.get("failure", result.get("submission_audit_failed", "")), flush=True)
    return result


def closed(leaf, result):
    main = prior.cleaned(leaf, result)
    path = leaf / "m4_native/TERMINAL_OWNERSHIP.json"
    if not path.is_file():
        return False
    side = read(path)
    return (main and side["status"] == "pass" and side["process_reaped"] and
            not side["released_port"]["owned_listener"] and not side["released_port"]["any_listener"])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--slot", required=True, choices=ORDER)
    cli.add_argument("--product", required=True, type=Path)
    cli.add_argument("--replay", required=True, type=Path)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Private generation must stay in the 084 raw tree")
    leaf = ROOT / "consumer" / args.generation / args.slot
    result = qualify_slot(leaf, args.slot, intake(args.slot, args.product), read(args.replay))
    raise SystemExit(0 if result["status"] == "client_preflight_pass" and closed(leaf, result) else 1)
