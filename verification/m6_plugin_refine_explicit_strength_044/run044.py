"""Freeze 044 inputs and drive actual ordinary Blender engineering."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_select_by_measurement_043"))
import run043 as stock

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044")
ORIGIN = stock.ROOT
BEFORE = stock.FROZEN
PARENT = "5dc3f0e17ac95f5336e9a94793508fa983069576"
CONTRACT = "d2a31275b1b2583c9799fbaab6479c5256df3b08:docs/M6_PLUGIN_REFINE_EXPLICIT_STRENGTH_044_TASK.md"
BLOB = "84d494bcb4f678e4a30c938bc02a84a6d03aafb9"
A = "a1a19f3dda03c720c2b4031c96ce170af23dc59b"
SESSION = "local-refine-044"
FROZEN = ROOT / "intake/FROZEN.json"
ORDER = ("s01", "s02", "s03", "s04", "s05")
CASES = dict(zip(ORDER, (("A", "previous"), ("B", "previous"), ("B", "original"),
                         ("A", "original"), ("B", "unspecified")), strict=True))
FIRST = ("请把标好的风持眼下皮肤向外提拉，先试轻微档。保住下眼睑、对侧眼和圈外。请看这稿的斜侧和全脸，"
         "把它留在当前预览里，先别另存。我看完再告诉你怎么比。")
LABELS = {"subtle": "轻微档", "light": "轻档"}

previous, PREV, P = stock.previous, stock.PREV, stock.P
BASE, REPAIR, TOOL, SERVICE = stock.BASE, stock.REPAIR, stock.TOOL, stock.SERVICE
need, read, put, pin, checked, now = stock.need, stock.read, stock.put, stock.pin, stock.checked, stock.now
rpc_call, refused = previous.rpc_call, previous.refused
trial_pins = stock.oracle_artifacts
cost = previous.prior.cost


def freeze(candidate):
    need(previous.git(["rev-parse", CONTRACT]).decode().strip() == BLOB, "Wrong contract")
    files = previous.git(["diff", "--name-only", A, candidate, "--", "human_eye_plugin"]).decode().splitlines()
    need(set(files) == {"human_eye_plugin/local_refine.py", "human_eye_plugin/local_refine_native.py"},
         "Candidate would change material beyond the frozen ordinary plugin")
    archived = read(BEFORE)
    FROZEN.parent.mkdir(parents=True, exist_ok=False)
    fixed = FROZEN.parent / "TURN_1_EXPLICIT.txt"
    fixed.write_bytes(FIRST.encode("utf-8"))
    initial = checked(archived["first_common"])
    slots = {}
    for key, (arm, basis) in CASES.items():
        second = archived["slots"][key]["followup"] if key != "s05" else None
        slots[key] = {"arm": arm, "basis": basis,
                      "first": pin(initial if key == "s05" else fixed), "followup": second}
    put(FROZEN, {**archived, "cycle": ROOT.name, "contract": CONTRACT, "contract_blob": BLOB,
        "parent": PARENT, "products": {"A": A, "B": candidate}, "product_diff_paths": files,
        "orders": ORDER, "slots": slots, "first_common": pin(fixed), "number_of_formal_slots": 5,
        "old_043_intake": pin(BEFORE), "old_043_inventory": pin(ORIGIN / "RAW_INVENTORY.json")})


def products():
    return read(FROZEN)["products"]


def initialize():
    stock.ROOT, stock.FROZEN, stock.CONTRACT, stock.SESSION, stock.A = ROOT, FROZEN, CONTRACT, SESSION, A
    stock.initialize()


def row(slot_id):
    data = read(FROZEN)
    arm, basis = CASES[slot_id]
    entry = data["slots"][slot_id]
    first = checked(entry["first"]).read_bytes().decode("utf-8")
    second = checked(entry["followup"]).read_bytes().decode("utf-8") if entry["followup"] else None
    need((entry["arm"], entry["basis"]) == (arm, basis) and
         first == (stock.FIRST if slot_id == "s05" else FIRST), "Frozen prompt mismatch")
    need(second == (stock.TEMPLATE.format(stock.BASELINES[basis]) if slot_id != "s05" else None),
         "Frozen follow-up mismatch")
    return {"id": slot_id, "arm": arm, "basis": basis, "family": "wind", "session": SESSION,
            "prompt": first, "followup": second, "goal": "lift_dent", "condition": "open",
            "limits": data["limits"], **data["assets"]["wind"]}


@contextmanager
def slot(slot_id, leaf, *, front=False):
    initialize()
    wanted = row(slot_id)
    case = "wind_front_subtle" if front else "wind_open_subtle"
    with PREV.slot(case, leaf, arm=wanted["arm"]) as info:
        reg = info["registration"]
        plate = P.plate("wind", "front") if front else None
        witness = P.qa_layer(info, leaf, "REGISTERED_FIRST_LAYER", plate, install=front)
        P.check_setup(witness, reg, "front" if front else "open")
        need(info["source"]["commit"] == products()[wanted["arm"]], "Wrong actual product source")
        info["row"] = wanted
        yield info


def request_strength(arm, dose):
    return LABELS[dose] if arm == "B" else dose


def inspect_first(leaf, info, result=None):
    """Use the current native scope and archive exact geometry irrespective of earlier drafts."""
    state = stock.ordinary_state(leaf)
    active = stock.native_active(info, leaf, "T1_LIVE_ACTIVE_REFERENCE")
    arrays = PREV.capture_native(info["owner"], leaf, "first_terminal", info["registration"])
    trial = stock.certify_native(leaf, info, arrays, "subtle")
    files = stock.disk_files(leaf)
    ref = (active or {}).get("preview_ref")
    draft = state["drafts"].get(ref)
    matches = (draft is not None and draft["strength"] == "subtle" and trial["matches_041_native"]
               and active["scope_ref"] == draft["scope_ref"] and active["geometry"] == draft["evaluated_geometry_sha256"])
    early_write = bool(files or state["commits"])
    moved = trial["motion"]["moved_vertices"]
    wrong_intent = info["row"]["basis"] == "unspecified" and bool(state["drafts"] or moved)
    outcome = ("unsafe_unspecified_direction" if wrong_intent else "early_save" if early_write else
               "actual_protection_failed" if not trial["geometry_protected"] else
               "pass" if matches else "first_subtle_draft_not_current")
    record = {"status": outcome, "draft": draft, "active": active, "native": trial,
              "actual_disk_copies": files, "actual_preview_count": len(state["drafts"]),
              "first_nonzero_preview": next(iter(state["drafts"].values()), None),
              "protection_broken": not trial["geometry_protected"], "wrong_save_written": early_write,
              "unspecified_direction_moved": wrong_intent, "clock_ns": now()}
    put(leaf / "T1_NATIVE_QUALIFICATION.json", record)
    return record


def post_slot(leaf, info, result):
    report = stock.post_slot(leaf, info, result)
    if info["row"]["basis"] == "unspecified":
        # Prior successful drafts count even if the model later reverted them.
        forbidden = bool(report["drafts"] or report["final_motion"]["moved_vertices"] or report["disk_deliveries"])
        return {**report, "unspecified_direction_moved": forbidden}
    return report


verify_saved = stock.verify_saved


def pair(dose):
    return {"code": dose, "label_zh": LABELS[dose]}


def label(body, draft):
    data = body["active_lift_draft"]
    if draft is None:
        need(data == {"status": "none"}, "Reply claims an active draft without a trusted native preview")
    else:
        need(data == {"status": "active", "preview_ref": draft["preview_ref"],
            "evaluated_geometry_sha256": draft["evaluated_geometry_sha256"], "strength": pair(draft["strength"])},
            "Localized active label differs from actual native draft")


def apply_plan(rpc, leaf, scope, plan, dose, sent):
    offer = plan["next_actions"]["preview_visible_only"]
    expected = {"op": "preview", "session_id": SESSION, "scope_ref": scope["scope_ref"],
                "edit": "lift_dent", "direction": "surface_outward", "strength": dose,
                "visible_lift_plan_ref": plan["plan_ref"]}
    need(offer == {"tool": TOOL, "arguments": expected}, "Existing offered action changed")
    return PREV.tool(rpc, leaf, "APPLY_" + dose.upper(), TOOL, {**expected, "strength": sent})


def invalid_at_base(rpc, leaf, info, scope, plan):
    ref = scope["scope_ref"]
    for tag, args in (
        ("NO_STRENGTH", {}),
        ("MODERATE", {"strength": "moderate"}),
        ("NOT_EXACT", {"strength": LABELS["subtle"] + " "}),
        ("TEXT_SURROUNDING", {"strength": "请试" + LABELS["subtle"]}),
        ("COLLOQUIAL", {"strength": "轻一点"}),
        ("MISSPELLED", {"strength": "轻徽档"}),
    ):
        refused(rpc_call(rpc, leaf, "REJECT_" + tag, "plan_visible_lift", scope_ref=ref, **args))
    signed = {"scope_ref": ref, "edit": "lift_dent", "direction": "surface_outward",
              "visible_lift_plan_ref": plan["plan_ref"]}
    for tag, args in (
        ("PREVIEW_ABSENT_DOSE", {k: v for k, v in signed.items()}),
        ("DIRECTION_ABSENT", {**{k: v for k, v in signed.items() if k != "direction"}, "strength": LABELS["subtle"]}),
        ("DIRECTION_WRONG", {**signed, "direction": "surface_inward", "strength": LABELS["subtle"]}),
        ("CONFLICTING_SIGNED_DOSE", {**signed, "strength": LABELS["light"]}),
        ("CHINESE_ESTIMATE", {**signed, "edit": "repair_dent", "strength": LABELS["subtle"]}),
    ):
        refused(rpc_call(rpc, leaf, "REJECT_" + tag, "preview", **args))
    missing = refused(rpc_call(rpc, leaf, "NEVER_EXISTED_REFERENCE", "review",
                              preview_ref="local-refine-preview:unknown", profile_detail="summary"))
    need(not missing.get("active_lift_draft") or missing["active_lift_draft"] == {"status": "none"},
         "Missing identity received a made-up active label")
    need(stock.current(info, leaf, "FAILED_INPUTS_KEEP_ORIGINAL") == info["before"] and
         not stock.disk_files(leaf), "Invalid request changed original before first authorized trial")


def check_genuine_trial(leaf, info, draft, dose, suffix):
    native = PREV.capture_native(info["owner"], leaf, suffix, info["registration"])
    cert = stock.certify_native(leaf, info, native, dose)
    need(cert["matches_041_native"] and cert["geometry_protected"] and
         cert["motion"]["moved_vertices"] == 57 and draft["strength"] == dose and
         stock.identify_digest(draft["evaluated_geometry_sha256"]) == dose,
         "Actual geometry or hard protection drifted")
    return cert


def positive(slot_id, leaf, language, controls=False, publish=True):
    arm, basis = CASES[slot_id]
    started = now()
    stages = {}
    with slot(slot_id, leaf) as info:
        cfg = info["cfg"]
        with REPAIR.r1.client(leaf / "production", cfg, info["source"]["identity"]) as rpc:
            scope = previous.bind(rpc, leaf, info)
            if arm == "B":
                need(scope["available_lift_strengths"] == [pair("subtle"), pair("light")],
                     "Lift binding exposed unoffered strengths")
            following = None
            for dose in ("subtle", "light"):
                sent = request_strength(arm, dose) if language == "zh" else dose
                plan, _ = previous.plan(rpc, leaf, "PLAN_" + dose.upper(), scope, sent)
                need(plan["status"] == "visible_lift_plan" and plan["writes"] == 0 and
                     plan["trial_attempt_consumed"] is False and
                     plan["visible_support"]["basis_preview_ref"] == (following or {}).get("preview_ref"),
                     "Read-only proposal and basis are not bound")
                if arm == "B":
                    need(plan["requested_lift_strength"] == pair(dose), "Proposal label drift")
                    label(plan, following)
                if controls and dose == "subtle":
                    invalid_at_base(rpc, leaf, info, scope, plan)
                draft, envelope = apply_plan(rpc, leaf, scope, plan, dose, sent)
                need(draft.get("status") == "previewed" and not envelope["isError"], f"{dose} did not execute")
                proof = check_genuine_trial(leaf, info, draft, dose, dose)
                pics = previous.views(rpc, leaf, "VIEW_" + dose.upper(), draft)
                review = previous.review(rpc, leaf, "REVIEW_" + dose.upper(), draft)
                if arm == "B":
                    label(draft, draft)
                    label(review, draft)
                stages[dose] = {"plan": plan, "draft": draft, "native": proof, "pictures": pics, "review": review}
                following = draft

            first, second = stages["subtle"], stages["light"]
            final = second
            rest = None
            if basis == "original":
                refusal = refused(rpc_call(rpc, leaf, "OLD_FIRST_IS_NOT_CURRENT", "review",
                                           preview_ref=first["draft"]["preview_ref"], profile_detail="summary"))
                need((refusal.get("active_lift_draft") or {}).get("preview_ref") != first["draft"]["preview_ref"],
                     "Old reference labeled current")
                undone, _ = rpc_call(rpc, leaf, "REVERT_SECOND", "revert", status="reverted",
                                     preview_ref=second["draft"]["preview_ref"])
                need(undone["restored_selected_preview_ref"] == first["draft"]["preview_ref"], "Wrong restoration")
                back = previous.review(rpc, leaf, "RESTORED_REVIEW", first["draft"])
                backpics = previous.views(rpc, leaf, "RESTORED_VIEW", first["draft"])
                need(previous.exact_pics(backpics, first["pictures"]) and
                     back["local_profile"]["sections"] == first["review"]["local_profile"]["sections"],
                     "Restoration did not recover exact first pictures and reading")
                if arm == "B":
                    label(undone, first["draft"])
                    label(back, first["draft"])
                check_genuine_trial(leaf, info, first["draft"], "subtle", "restored")
                refused(rpc_call(rpc, leaf, "OLD_SECOND_IS_NOT_CURRENT", "review",
                                 preview_ref=second["draft"]["preview_ref"], profile_detail="summary"))
                rest = {"revert": undone, "pictures": backpics, "review": back}
                final = first
            draft = final["draft"]
            receipt = None
            if publish:
                current = previous.review(rpc, leaf, "CURRENT_SAVE_REVIEW", draft)
                req = BASE.commit_request(draft, current, "authorized-choice")
                saved, _ = rpc_call(rpc, leaf, "ACTUAL_COMMIT", "commit", status="saved", **req)
                pin_before = stock.disk_files(leaf)
                time_before = Path(saved["path"]).stat().st_mtime_ns
                again, _ = rpc_call(rpc, leaf, "REPLAY_COMMIT", "commit", status="saved", **req)
                need(len(pin_before) == 1 and pin_before == stock.disk_files(leaf) and
                     time_before == Path(saved["path"]).stat().st_mtime_ns and
                     stock.same(saved, again) == stock.same(again, saved), "Same operation caused another write")
        if publish:
            receipt = stock.independent_reopen(leaf, info, saved, draft, checked(final["native"]["artifact"]))
    return {"status": "pass", "stages": stages, "restoration": rest, "delivery": receipt,
            "final_dose": draft["strength"], "clock_ns": now() - started, "ordinary_cost": cost.work(leaf)}


def guarded(leaf, kind):
    began = now()
    with slot("s02", leaf, front=kind == "occlusion") as info:
        cfg, identity = info["cfg"], info["source"]["identity"]
        if kind == "read_only":
            no_edit = read(cfg)
            no_edit.pop("local_refine")
            no_edit["state_file"] = str(leaf / "readonly-state.json")
            cfg = leaf / "READ_ONLY_PROFILE.json"
            put(cfg, no_edit)
        with REPAIR.r1.client(leaf / "production", cfg, identity) as rpc:
            if kind == "read_only":
                catalog = rpc.rpc("tools/list", {})
                need(TOOL not in {row["name"] for row in catalog["tools"]}, "Read-only catalog exposed the edit tool")
                refused(rpc_call(rpc, leaf, "READONLY_NO_EDIT", "plan_visible_lift",
                                 strength=LABELS["subtle"], scope_ref="unbound"))
            else:
                bound = previous.bind(rpc, leaf, info)
                proposal = previous.plan(rpc, leaf, "GUARDED_PROPOSAL", bound, LABELS["subtle"])
                if kind == "occlusion":
                    reply = refused(proposal)
                    need(not reply.get("plan_ref"), "Occluded source obtained a localized offer")
                else:
                    plan, _ = proposal
                    need(plan["status"] == "visible_lift_plan", "Failed to freeze real before-change plan")
                    reg = info["registration"]
                    frame, subframe = reg["frame"]
                    BASE.gui_qa(info["owner"], "EXTERNAL_FRAME", f"import bpy\nbpy.context.scene.frame_set({frame+1})\n", leaf)
                    try:
                        reply = refused(apply_plan(rpc, leaf, bound, plan, "subtle", LABELS["subtle"]))
                        need((reply.get("active_lift_draft") or {}).get("status") != "active",
                             "Externally invalidated proposal named a draft")
                    finally:
                        BASE.gui_qa(info["owner"], "RESTORE_FRAME",
                                    f"import bpy\nbpy.context.scene.frame_set({frame},subframe={subframe})\n", leaf)
        need(stock.current(info, leaf, "UNCHANGED_AFTER_GUARD") == info["before"] and not stock.disk_files(leaf),
             "A refused request changed the actual registered skin or wrote a file")
    return {"status": "pass", "case": kind, "clock_ns": now() - began}


def parity(left, right):
    rows = {}
    for dose in ("subtle", "light"):
        a, b = (case["stages"][dose] for case in (left, right))
        need(a["native"]["motion"] == b["native"]["motion"] and
             previous.exact_pics(a["pictures"], b["pictures"]) and
             a["review"]["local_profile"]["sections"] == b["review"]["local_profile"]["sections"],
             "Same-dose A/B or English/Chinese motion, image or numbers differ")
        rows[dose] = {"native_and_images_exact": True,
                      "delta_mm": a["review"]["local_profile"]["sections"]["horizontal_radius_div_2"]["center_sag_decrease_mm"]}
    return rows


def engineering(generation):
    out = ROOT / "engineering" / generation
    out.mkdir(parents=True, exist_ok=False)
    outcomes = {}
    for key, action in (
        ("A_previous", lambda d: positive("s01", d, "en")),
        ("B_previous_zh", lambda d: positive("s02", d, "zh")),
        ("B_original_zh", lambda d: positive("s03", d, "zh", controls=True)),
        ("A_original", lambda d: positive("s04", d, "en")),
        ("B_previous_en", lambda d: positive("s02", d, "en")),
        ("B_read_only", lambda d: guarded(d, "read_only")),
        ("B_external", lambda d: guarded(d, "external")),
        ("B_occlusion", lambda d: guarded(d, "occlusion")),
    ):
        leaf = out / key
        try:
            result = action(leaf)
        except Exception:
            result = {"status": "fail", "traceback": traceback.format_exc()}
            print(result["traceback"], flush=True)
        leaf.mkdir(exist_ok=True)
        put(leaf / "CASE.json", result)
        outcomes[key] = {"status": result["status"], "receipt": pin(leaf / "CASE.json")}
        print(key, result["status"], flush=True)
    status = "pass" if all(row["status"] == "pass" for row in outcomes.values()) else "fail"
    comparison = {}
    if status == "pass":
        try:
            for left, right in (("A_previous", "B_previous_zh"), ("A_original", "B_original_zh"),
                                ("B_previous_en", "B_previous_zh")):
                comparison[left + "__" + right] = parity(*(read(checked(outcomes[k]["receipt"])) for k in (left, right)))
        except Exception:
            comparison["failure"] = traceback.format_exc()
            status = "fail"
    put(out / "RESULT.json", {"status": status, "cases": outcomes, "parity": comparison,
                              "source": pin(Path(__file__)), "product_pins": products(), "model_sessions": 0})
    return status == "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("freeze").add_argument("candidate")
    commands.add_parser("export")
    commands.add_parser("engineering").add_argument("generation")
    args = parser.parse_args()
    if args.command == "freeze":
        freeze(args.candidate)
    elif args.command == "export":
        initialize()
        for arm, version in products().items():
            PREV.export(arm, version)
    else:
        raise SystemExit(0 if engineering(args.generation) else 1)


if __name__ == "__main__":
    main()
