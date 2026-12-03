"""Reconcile 044 ordinary calls and actual Blender artifacts without opening Blender."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_select_by_measurement_043"))
from audit043 import (audit_operation, compare_live_arrays, contact_checks,
                      endpoint_hash, pin, prior, put, read, require, separate_readback, tagged)

PRODUCT_RUN = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044")
ROOT_FROZEN = PRODUCT_RUN / "intake/FROZEN.json"
LABELS = {"subtle": "轻微档", "light": "轻档"}
POSITIVE = {
    "A_previous": ("A", "en", "light"),
    "B_previous_zh": ("B", "zh", "light"),
    "B_original_zh": ("B", "zh", "subtle"),
    "A_original": ("A", "en", "subtle"),
    "B_previous_en": ("B", "en", "light"),
}
GUARDS = {"B_read_only": "READONLY_NO_EDIT", "B_external": "APPLY_SUBTLE", "B_occlusion": "GUARDED_PROPOSAL"}


def strength(code):
    return {"code": code, "label_zh": LABELS[code]}


def active(draft):
    if draft is None:
        return {"status": "none"}
    return {"status": "active", "strength": strength(draft["strength"]), "preview_ref": draft["preview_ref"],
            "evaluated_geometry_sha256": draft["evaluated_geometry_sha256"]}


def tally_wire(row):
    clock = row["clock"]
    return {"id": row["id"], "operation": row["args"].get("op", row["tool"]), "status": row["body"]["status"],
            "wire_ms": (clock["received_ns"] - clock["start_ns"]) / 1e6,
            "tx_bytes": clock["tx_bytes"], "rx_bytes": clock["rx_bytes"]}


def check_owner(leaf):
    owner = read(leaf / "OWNER_EXIT.json")
    require(owner["status"] == "pass" and owner["process_reaped"] and owner["exit_code"] == 0
            and owner["source_unchanged"] and owner["owned_copy_unchanged"] and owner["original_addon_unchanged"]
            and not owner["released_port"]["any_listener"], "Official owned host closure failed")
    client = read(leaf / "production/CLOSED.json")
    require(client["exit_code"] == 0 and client["reader_closed"], "Official owned client closure failed")
    return owner["pid"]


def source(leaf, expected):
    receipt = read(leaf / "ADMISSION.json")["source"]
    loaded = read(leaf / "production/IDENTITY.json")["_meta"]["human_eye"]
    require(receipt["commit"] == expected and loaded["source_sha256"] == receipt["identity"]["source_sha256"]
            and loaded["identity_check"]["compatible"] and loaded["identity_check"]["pins_requested"],
            "Actual loaded product differs from the frozen treatment")
    return {"commit": receipt["commit"], "loaded_digest": loaded["source_sha256"]}


def inspect(leaf, oracle, mode, versions):
    arm, language, selected = mode
    identity = source(leaf, versions[arm])
    calls = prior.wire_calls(leaf)
    bound = tagged(leaf, "ORDINARY_BIND", calls)
    if arm == "B":
        require(bound["body"]["available_lift_strengths"] == [strength(key) for key in LABELS]
                and bound["body"]["active_lift_draft"] == active(None),
                "Localized bound options or empty native status differ from the legal scope")
    stages = {}
    previous = None
    record_for = {}
    for dose, name in (("subtle", "SUBTLE"), ("light", "LIGHT")):
        plan = tagged(leaf, "PLAN_" + name, calls)
        preview = tagged(leaf, "APPLY_" + name, calls, plan["id"])
        review = tagged(leaf, "REVIEW_" + name, calls, preview["id"])
        rows = (plan, preview, review)
        outcome = preview["body"]
        require(plan["args"]["strength"] == preview["args"]["strength"] == (LABELS[dose] if language == "zh" else dose)
                and plan["body"]["strength"] == outcome["strength"] == dose
                and outcome["evaluated_geometry_sha256"] == endpoint_hash(oracle, dose)
                and plan["body"]["visible_support"]["basis_preview_ref"] == (previous or {}).get("preview_ref"),
                "Actual raw language or consumed proposal basis differs")
        offer = dict(plan["body"]["next_actions"]["preview_visible_only"]["arguments"])
        require(offer["strength"] == dose and offer == {**preview["args"], "strength": dose},
                "Alias did not preserve the original canonical sendable action")
        picture_tag = "VIEW_" + name
        pictures = prior.verify_views(oracle, leaf, calls, picture_tag, outcome["preview_ref"], dose, preview["id"])
        view = tagged(leaf, picture_tag, calls, preview["id"])
        if arm == "B":
            require(plan["body"]["requested_lift_strength"] == strength(dose)
                    and plan["body"]["active_lift_draft"] == active(previous)
                    and all(row["body"]["active_lift_draft"] == active(outcome) for row in (preview, review, view)),
                    "Current native draft or separate proposed strength mislabeled")
        else:
            require(all(not ({"active_lift_draft", "requested_lift_strength"} & row["body"].keys()) for row in (*rows, view)),
                    "Control arm received candidate labels")
        current_contact = contact_checks(review["body"])
        arrays = compare_live_arrays(leaf / ("NATIVE_" + name + ".npz"), oracle, dose)
        movement = current_contact["changed_face_count"]
        effects = plan["body"]["visible_support"]
        clock = {tag: tally_wire(row) for tag, row in (("plan", plan), ("preview", preview), ("view", view), ("review", review))}
        stages[dose] = {"arrays": arrays, "same_optics": pictures, "contact_face_count": movement,
                        "profile": prior.verify_profile(oracle, review["body"], outcome, dose),
                        "plan_work": {key: effects[key]["work"] for key in ("before", "forecast")},
                        "view_work": {key: pictures["work"][key] for key in (
                            "baseline_renders_this_request", "preview_renders_this_request", "image_reuses",
                            "baseline_first_renders")}, "cost": clock}
        previous = outcome
        record_for[dose] = outcome
    choice = record_for[selected]
    if selected == "subtle":
        undo = tagged(leaf, "REVERT_SECOND", calls)
        restored = tagged(leaf, "RESTORED_REVIEW", calls, undo["id"])
        pictures = prior.verify_views(oracle, leaf, calls, "RESTORED_VIEW", choice["preview_ref"], selected, undo["id"])
        restored_view = tagged(leaf, "RESTORED_VIEW", calls, undo["id"])
        require(undo["body"]["restored_selected_preview_ref"] == choice["preview_ref"]
                and prior.verify_profile(oracle, restored["body"], choice, selected) == stages[selected]["profile"]
                and all(item["png"]["sha256"] == stages[selected]["same_optics"]["media"][role]["png"]["sha256"]
                        and item["camera"] == stages[selected]["same_optics"]["media"][role]["camera"]
                        for role, item in pictures["media"].items()), "Restored draft/photos/measure differed")
        if arm == "B":
            require(all(row["body"]["active_lift_draft"] == active(choice) for row in (undo, restored, restored_view)),
                    "Restore did not name the native first draft")
        compare_live_arrays(leaf / "NATIVE_RESTORED.npz", oracle, selected)
    review = tagged(leaf, "CURRENT_SAVE_REVIEW", calls)
    commit = tagged(leaf, "ACTUAL_COMMIT", calls, review["id"])
    replay = tagged(leaf, "REPLAY_COMMIT", calls, commit["id"])
    require(commit["body"] == replay["body"] and commit["args"] == replay["args"], "Same operation changed")
    independent = audit_operation(leaf, oracle, selected, commit, separate_readback(leaf, commit), choice,
                                  review["body"], check_owner(leaf))
    return {"status": "pass", "product": identity, "language": language, "stages": stages,
            "successful_edit_route": [row["args"]["op"] for row in calls if row["args"].get("op")
                                      and not row["result"]["isError"]],
            "raw_call_count": len(calls), "verified_delivery": independent,
            "whole_wall_ns": read(leaf / "CASE.json")["clock_ns"]}


def guard(leaf, tag, oracle, versions):
    identity = source(leaf, versions["B"])
    calls = prior.wire_calls(leaf)
    query = read(leaf / (tag + ".json"))
    actual = [row for row in calls if row["args"] == query["arguments"] and row["body"] == query["body"]]
    require(len(actual) == 1 and (actual[0]["result"]["isError"] or query["body"].get("status") == "no_repair")
            and query["body"].get("active_lift_draft", {}).get("status") != "active"
            and not query["body"].get("plan_ref"), "Candidate guard wrongly authorized a localized fit")
    box = "NATIVE_BEFORE.json"
    require(prior.native_probe(leaf / box) == prior.native_probe(leaf / "UNCHANGED_AFTER_GUARD.json")
            and not list((leaf / "delivery").glob("*.blend*")), "Rejected request wrote geometry or a file")
    return {"status": "pass", "product": identity, "wire": tally_wire(actual[0]),
            "ordinary_host": check_owner(leaf), "no_geometry_or_file_writes": True}


def compare_pair(left, right):
    comparisons = {}
    for dose in LABELS:
        a, b = (case["stages"][dose] for case in (left, right))
        require(a["view_work"] == b["view_work"] and a["plan_work"] == b["plan_work"]
                and a["contact_face_count"] == b["contact_face_count"], "Actual equal-dose work changed")
        comparisons[dose] = {"wire_delta_ms": {tag: b["cost"][tag]["wire_ms"] - a["cost"][tag]["wire_ms"]
                                               for tag in a["cost"]},
                             "request_added_bytes": {tag: b["cost"][tag]["tx_bytes"] - a["cost"][tag]["tx_bytes"]
                                                     for tag in a["cost"]},
                             "reply_added_bytes": {tag: b["cost"][tag]["rx_bytes"] - a["cost"][tag]["rx_bytes"]
                                                   for tag in a["cost"]}, "same_observed_work": True}
    return comparisons


def run(generation, recovered=None):
    root = Path(generation).resolve(strict=True)
    require(root.is_relative_to(PRODUCT_RUN / "engineering"), "Outside frozen 044 evidence")
    completion = read(root / "RESULT.json")
    if recovered is not None:
        recovered = Path(recovered).resolve(strict=True)
        require(recovered.is_relative_to(PRODUCT_RUN / "engineering") and recovered.parent != root
                and recovered.name == "B_original_zh" and completion["cases"]["B_original_zh"]["status"] == "fail"
                and read(recovered / "CASE.json")["status"] == "pass",
                "Recovery must preserve the original failure and supply only the isolated B original lane")
    frozen = read(ROOT_FROZEN)
    ref = frozen["original_042_independent"]
    require(ref == pin(ref["path"]), "Prior published truth changed")
    oracle = read(ref["path"])
    versions = frozen["products"]
    results = {}
    for name, mode in POSITIVE.items():
        try:
            leaf = recovered if name == "B_original_zh" and recovered is not None else root / name
            results[name] = inspect(leaf, oracle, mode, versions)
        except Exception:
            results[name] = {"status": "fail", "traceback": traceback.format_exc()}
    for name, tag in GUARDS.items():
        try:
            results[name] = guard(root / name, tag, oracle, versions)
        except Exception:
            results[name] = {"status": "fail", "traceback": traceback.format_exc()}
    compares = {}
    for pair in (("A_previous", "B_previous_zh"), ("A_original", "B_original_zh"),
                 ("B_previous_en", "B_previous_zh")):
        if all(results[key]["status"] == "pass" for key in pair):
            try:
                compares["__".join(pair)] = {"status": "pass", "same_dose_comparison": compare_pair(*(results[key] for key in pair))}
            except Exception:
                compares["__".join(pair)] = {"status": "fail", "traceback": traceback.format_exc()}
    return {"status": "pass" if all(row["status"] == "pass" for row in results.values()) and len(compares) == 3
            and all(row["status"] == "pass" for row in compares.values()) else "fail",
            "controller_outcome": completion["status"], "generation": str(root),
            "recovery": None if recovered is None else {
                "archived_failure": pin(root / "B_original_zh/CASE.json"),
                "recovered_ordinary_case": pin(recovered / "CASE.json")},
            "actual_ordinary": results, "paired_successful_operation_costs": compares,
            "scope": "Raw stdio wall and bytes, observed host work fields, no added Blender or model runs"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--recovered", type=Path)
    args = parser.parse_args()
    result = run(args.generation, args.recovered)
    put(args.output, result)
    if result["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
