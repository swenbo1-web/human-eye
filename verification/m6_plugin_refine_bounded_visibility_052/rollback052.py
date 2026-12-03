"""Exercise the real candidate's post-write rollback with explicit test-only debiting."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback

import run052 as run

REMAINING = 100


def debit(info, leaf, plan_ref):
    filename = leaf / "INJECTED_ALLOWANCE.json"
    script = f"""import bpy,json,sys
scope=bpy.app.driver_namespace["_human_eye_local_refine_v1"]["scope"]
trial=scope["visible_lift_plan"]
assert trial["proof"]["plan_ref"] == {plan_ref!r}
assert trial["proof"]["support_geometry_sha256"] == {run.EXPECTED_SUPPORT_SHA!r}
allowance=trial["allowance"]
mod=sys.modules[type(allowance).__module__]
cap=mod.MAX_BOX_ROWS
before=allowance.box_rows
assert before == {run.SPENT_BOX_ROWS} and cap == {run.CAP_BOX_ROWS}
allowance.box_rows=cap-{REMAINING}
assert mod.MAX_BOX_ROWS == cap
with open({str(filename)!r},"x",encoding="utf8") as output:
    json.dump(dict(kind="artificial_test_charge_not_real_comparisons",before=before,
                   synthetic_charge=allowance.box_rows-before,after=allowance.box_rows,
                   unchanged_limit=cap,remaining={REMAINING},preview_attempts=scope["bounded_trial_attempts"]),
              output,indent=2)
print("052_TEST_DEBIT_RECORDED")
"""
    receipt = run.live.product.BASE.gui_qa(info["owner"], "TEST_ONLY_DEBIT_HELD_PLAN", script, leaf)
    record = run.read(filename)
    run.need("052_TEST_DEBIT_RECORDED" in receipt and record["remaining"] == REMAINING
             and record["preview_attempts"] == 2, "Test injection did not bind the intended real held plan")
    return run.pin(filename)


def execute(generation, src, commit):
    begun = run.now()
    run.set_scope()
    run.check_old()
    source = run.live.select(src, commit)
    leaf = run.ROOT / "ordinary" / generation
    row, reg, _ = run.live.sources(leaf.with_name(generation + "_plan"))
    output = {"status": "failed", "mode": "test_only_forced_remaining_budget", "scientific_slots": 0,
              "models": 0, "source": source}
    factory = run.live.product.repair.r1.client
    try:
        with run.live.owned(leaf, row, reg, source, dossier=run.prior.DOSSIER) as info:
            info = run.prior.configure_balance(leaf, info)
            with factory(leaf / "production", info["cfg"], source["identity"]) as rpc:
                run.live.catalog(rpc, leaf)
                client = run.Client(rpc, leaf, "production")
                bound = run.live.bind(client, info)
                subtle = run.live.preview(client, bound, "subtle")["preview_ref"]
                earlier = run.live.native(info, "subtle", "selected", subtle)
                light = run.live.preview(client, bound, "light", previous=subtle)["preview_ref"]
                reverted, _ = client.refine("REVERT_LIGHT", "revert", status="reverted", preview_ref=light)
                run.need(reverted["restored_selected_preview_ref"] == subtle, "Wrong prior shape before forced control")
                plan, offer = run.prior.balance_plan(client, bound["scope_ref"], light, subtle)
                run.need(offer is not None, "Original plan not reachable")
                run.approve_plan(plan, light, subtle)
                output["injection"] = debit(info, leaf, plan["plan_ref"])
                after_plan = run.live.native(info, "subtle", "before_forced_preview", subtle)
                run.prior.unchanged_native(earlier, after_plan)
                reply, _ = client.call("FORCED_BALANCED_PREVIEW", run.TOOL, offer["arguments"])
                output["actual_call"] = run.live.call_proof(leaf, "FORCED_BALANCED_PREVIEW")
                endpoint = reply["deformation_visibility"]["after"]
                stats = endpoint["work"]["prefilter"]
                run.need(reply["status"] == "no_repair" and reply["transiently_written"] and
                         reply["selected_draft_restored_exactly"] and not reply["wrote_shape_key"]
                         and reply["existing_preview_ref"] == subtle and
                         endpoint["reason"] == "occlusion_broad_phase_work_limit" and
                         stats["box_rows_available_at_start"] == REMAINING and stats["status"] == "budget_limit",
                         "The artificially exhausted actual check did not restore its prior draft")
                restored = run.live.native(info, "subtle", "after_forced_preview", subtle)
                run.prior.unchanged_native(earlier, restored)
                extant = run.read(run.checked(restored["state"]))["scope"]
                run.need(extant["ordinary_attempts"] == 3 and extant["preview_ref"] == subtle,
                         "Rollback did not preserve prior identity with one actual attempt charged")
                output.update(status="forced_actual_rollback_pass", after=restored, earlier=earlier, receipt=reply,
                              total_actual_trial_attempts=extant["ordinary_attempts"])
        run.need(not list((leaf / "delivery").glob("*.blend*")), "Forced rollback must never create a delivery")
    except Exception:
        output.update(status="failed", error=traceback.format_exc())
        print(output["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        output.update(wall_ns=run.now()-begun, saves=0,
                      owner_exit=run.pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None)
        run.put(leaf / "RESULT.json", output)
    return output["status"] == "forced_actual_rollback_pass"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    raise SystemExit(0 if execute(args.generation, args.source, args.commit) else 1)
