"""Finish only failed 044 engineering cases without rerunning the passed lanes."""
import argparse
from pathlib import Path
from unittest.mock import patch

import run044 as run

read, put, pin, checked, need = run.read, run.put, run.pin, run.checked, run.need


def original_chinese(leaf):
    original_plan = run.previous.plan

    def proposal(rpc, folder, tag, scope, dose):
        # A forbidden new native plan clears any older one. Check refusal before
        # making the authorized proposal, so conflicting signed dose uses a live plan.
        if tag == "PLAN_SUBTLE":
            rejected = run.refused(original_plan(rpc, folder, "REJECT_MODERATE", scope, "moderate"))
            need("outside_authorized_attempt_or_strength" in rejected.get("error", ""),
                 "Unauthorized moderate did not reach its original refusal")
        return original_plan(rpc, folder, tag, scope, dose)

    def invalid(rpc, folder, info, scope, plan):
        ref = scope["scope_ref"]
        for tag, strength in (("NO_STRENGTH", {}), ("NOT_EXACT", {"strength": "轻微档 "}),
                              ("TEXT_SURROUNDING", {"strength": "请试轻微档"}),
                              ("COLLOQUIAL", {"strength": "轻一点"}), ("MISSPELLED", {"strength": "轻徽档"})):
            run.refused(run.rpc_call(rpc, folder, "REJECT_" + tag, "plan_visible_lift", scope_ref=ref, **strength))
        signed = {"scope_ref": ref, "edit": "lift_dent", "direction": "surface_outward",
                  "visible_lift_plan_ref": plan["plan_ref"]}
        for tag, args in (
            ("PREVIEW_ABSENT_DOSE", signed),
            ("DIRECTION_ABSENT", {**{k: v for k, v in signed.items() if k != "direction"}, "strength": "轻微档"}),
            ("DIRECTION_WRONG", {**signed, "direction": "surface_inward", "strength": "轻微档"}),
            ("CONFLICTING_SIGNED_DOSE", {**signed, "strength": "轻档"}),
            ("CHINESE_ESTIMATE", {"scope_ref": ref, "edit": "repair_dent", "strength": "轻微档"}),
        ):
            outcome = run.refused(run.rpc_call(rpc, folder, "REJECT_" + tag, "preview", **args))
            need((outcome.get("active_lift_draft") or {}).get("status") != "active",
                 "Refusal indicated active nonzero trial")
        missing = run.refused(run.rpc_call(rpc, folder, "NEVER_EXISTED_REFERENCE", "review",
                                          preview_ref="local-refine-preview:unknown", profile_detail="summary"))
        need(not missing.get("active_lift_draft") or missing["active_lift_draft"] == {"status": "none"},
             "Missing identity received a made-up active label")
        need(run.stock.current(info, folder, "FAILED_INPUTS_KEEP_ORIGINAL") == info["before"] and
             not run.stock.disk_files(folder), "Invalid request moved the original")

    with patch.object(run.previous, "plan", proposal), patch.object(run, "invalid_at_base", invalid):
        return run.positive("s03", leaf, "zh", controls=True)


def recover(previous, name):
    original = read(previous)
    need(original["status"] == "fail" and original["product_pins"] == run.products() and
         original["source"] == pin(Path(run.__file__)), "Original engineering evidence drift")
    old = original["cases"]
    failures = {key for key, case in old.items() if case["status"] != "pass"}
    need(failures == {"B_original_zh"}, "Expected only the observed expired-plan harness case")
    old_leaf = checked(old["B_original_zh"]["receipt"]).parent
    result = read(old_leaf / "APPLY_SUBTLE.json")
    need(result["is_error"] and "plan_expired" in result["body"]["error"] and
         not run.stock.disk_files(old_leaf), "Recovery would replace a different original case")
    out = run.ROOT / "engineering" / name
    out.mkdir(parents=True, exist_ok=False)
    case = out / "B_original_zh"
    try:
        row = original_chinese(case)
    except Exception:
        import traceback
        row = {"status": "fail", "traceback": traceback.format_exc()}
        print(row["traceback"], flush=True)
    put(case / "CASE.json", row)
    outcomes = {**old, "B_original_zh": {"status": row["status"], "receipt": pin(case / "CASE.json")}}
    comparison = {}
    status = row["status"]
    if status == "pass":
        try:
            for a, b in (("A_previous", "B_previous_zh"), ("A_original", "B_original_zh"),
                         ("B_previous_en", "B_previous_zh")):
                comparison[a + "__" + b] = run.parity(*(read(checked(outcomes[key]["receipt"])) for key in (a, b)))
        except Exception:
            import traceback
            comparison["failure"] = traceback.format_exc()
            status = "fail"
    put(out / "RESULT.json", {"status": status, "cases": outcomes, "parity": comparison,
                              "source": pin(Path(__file__)), "original_attempt": pin(previous),
                              "reason": "reorder negative outside-spec plan before creating supported plan",
                              "product_pins": run.products(), "model_sessions": 0})
    print(name, status, flush=True)
    return status == "pass"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("previous", type=Path)
    cli.add_argument("generation")
    args = cli.parse_args()
    raise SystemExit(0 if recover(args.previous, args.generation) else 1)
