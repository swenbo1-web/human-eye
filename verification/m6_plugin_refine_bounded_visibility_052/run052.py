"""Prove the one frozen Fengchi trial through the ordinary editable route."""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_center_nose_balance_051"))
import run051 as prior
import control051

live = prior.live
ROOT = prior.ROOT.with_name("M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
LAST = prior.ROOT
OLD_SOURCE = LAST / "candidate_b1083ba0/src"
OLD_GIT = "b1083ba0dc5876e1e1cbe060299cc874b8fbb8ef"
CONTRACT = "d9afdbb5:docs/M6_PLUGIN_REFINE_BOUNDED_VISIBILITY_052_TASK.md"
CONTRACT_BLOB = "106191940838f73f16ea690abee4c7d3084bd56a"
SESSION = "local-refine-052"
EXPECTED_SUPPORT_SHA = "6ad1a8faa482dd7b0fe97949773ef01c27cfca9844ce0fd70fd701d6fb5f4cf2"
SPENT_BOX_ROWS = 27_565_920
CAP_BOX_ROWS = 30_000_000
need, read, put, pin, checked, now = prior.need, prior.read, prior.put, prior.pin, prior.checked, prior.now
TOOL = prior.TOOL


class Client(live.Business):
    def refine(self, tag, op, *, status=None, session=SESSION, **arguments):
        return super().refine(tag, op, status=status, session=session, **arguments)


def opposite(client, tag, ref, scope, registered, *, session=SESSION):
    return client.refine(tag, "review", preview_ref=ref, scope_ref=scope, profile_detail="opposite_eye",
                         reference_ref=registered, session=session)


def set_scope():
    prior.ROOT, prior.SESSION, prior.Client = ROOT, SESSION, Client
    prior.set_scope = set_scope
    live.ROOT, live.CONTRACT, live.CONTRACT_BLOB, live.SESSION = ROOT, CONTRACT, CONTRACT_BLOB, SESSION
    live.opposite = opposite


def check_old():
    need(live.old.git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB, "Wrong fixed 052 contract")
    audit = LAST / "audit/ACTUAL_TRANSACTION_AUDIT_001.json"
    raw = read(audit)
    work = raw["work"]
    need(raw["forecast_geometry_sha256"] == EXPECTED_SUPPORT_SHA
         and work["unchanged_cap"] == CAP_BOX_ROWS and work["cumulative_before_actual"] == SPENT_BOX_ROWS
         and work["available_after_forecast"] == CAP_BOX_ROWS - SPENT_BOX_ROWS
         and work["post_write_required"] == 132 * 51_048 and work["post_write_rows_executed"] == 0,
         "Old measured qualifying plan or original budget drifted")
    slot = LAST / "ordinary/candidate_003"
    rejected = read(slot / "BALANCED_PREVIEW.json")["body"]
    need(rejected["transiently_written"] and rejected["selected_draft_restored_exactly"]
         and rejected["deformation_visibility"]["after"]["reason"] == "occlusion_broad_phase_work_limit",
         "Raw actual 051 rollback does not prove the previous endpoint budget failure")
    return {"old_audit": pin(audit), "expected_support_sha256": EXPECTED_SUPPORT_SHA,
            "old_actual_rollback": pin(slot / "BALANCED_PREVIEW.json"), "old_frozen_dossier": pin(prior.DOSSIER),
            "old_work": work}


def export_endpoint(info, leaf, draft):
    where = leaf / "post_write_contact"
    where.mkdir(exist_ok=False)
    job = where / "JOB.json"
    put(job, {"scope_ref": draft["scope_ref"], "preview_ref": draft["preview_ref"],
              "geometry_sha256": draft["evaluated_geometry_sha256"],
              "expected_support_sha256": EXPECTED_SUPPORT_SHA, "product_root": str(live.product.SOURCE),
              "registration": info["registration"], "work_already_spent_box_rows": SPENT_BOX_ROWS})
    code = (f"import sys\nsys.path.insert(0,{str(HERE)!r})\n"
            f"from contact052 import pack\npack({str(job)!r})\n")
    result = live.product.BASE.gui_qa(info["owner"], "ACTUAL_POSTWRITE_SNAPSHOT", code, leaf)
    snap = read(where / "SNAPSHOT.json")
    need("052_CONTACT_CAPTURED_AND_MATCHED" in result and snap["fresh_capture_matches_product_endpoint"]
         and snap["preview_ref"] == draft["preview_ref"] and snap["export_pid"] == info["owner"].pid,
         "Read-only QA did not recapture the actual active candidate and full scene")
    return {"json": pin(where / "SNAPSHOT.json"), "arrays": pin(where / "SNAPSHOT.npz"), "capture": snap}


def actual_audit(leaf, source_root):
    audit = HERE / "audit052.py"
    output = leaf / "INDEPENDENT_ACTUAL_OCCLUSION.json"
    command = [sys.executable, "-B", str(audit), "actual", "--old-source", str(OLD_SOURCE),
               "--new-source", str(source_root), "--leaf", str(leaf), "--out", str(output)]
    result = subprocess.run(command, cwd=HERE.parents[1], capture_output=True, timeout=150, check=False)
    put(leaf / "INDEPENDENT_OCCLUSION_EXECUTION.json", {"command": command, "returncode": result.returncode,
        "stdout": result.stdout.decode("utf8", errors="replace"), "stderr": result.stderr.decode("utf8", errors="replace"),
        "auditor": pin(audit)})
    return read(output) if output.exists() else {"status": "independent_contact_proof_unavailable"}


def saved_geometry_audit(leaf):
    """Reassemble the normal sidecar from the independent reopen's own output and rescore."""
    cold = leaf / "COLD_BALANCED"
    result = read(cold / "NATIVE_REOPEN.json")
    source = checked(result["mesh_input_arrays"])
    with np.load(source, allow_pickle=False) as arrays:
        normals = {"corner_normals": arrays["evaluated_corner_normals"]}
        authored = arrays["authored_corner_normals"]
        if authored.size:
            normals["authored_normals"] = authored
    with (cold / "NORMALS.npz").open("xb") as out:
        np.savez_compressed(out, **normals)
    output = leaf / "INDEPENDENT_SAVED_GEOMETRY.json"
    command = [sys.executable, "-B", str(prior.HERE / "audit051.py"), "reopen", "--case", str(leaf),
               "--opened", str(cold), "--out", str(output)]
    result = subprocess.run(command, cwd=HERE.parents[1], capture_output=True, timeout=120, check=False)
    put(leaf / "REOPEN_SCORER_EXECUTION.json", {"returncode": result.returncode,
        "stdout": result.stdout.decode("utf8", errors="replace"), "stderr": result.stderr.decode("utf8", errors="replace"),
        "command": command, "normal_source": pin(source), "normals": pin(cold / "NORMALS.npz")})
    report = read(output) if output.exists() else {"status": "missing"}
    need(report["status"] == "pass", f"Independent reopened mesh or editable layer failed: {report.get('reason')}")
    return report


def approve_plan(plan, light, subtle):
    visible = plan["visible_support"]
    match = visible["center_nose_balance"]
    native_before = read(LAST / "ordinary/candidate_003/BALANCE_PLAN.json")["body"]["visible_support"]
    need(visible["support_geometry_sha256"] == EXPECTED_SUPPORT_SHA
         and visible["retained_moved_vertex_count"] == native_before["retained_moved_vertex_count"]
         and visible["retained_face_count"] == native_before["retained_face_count"]
         and len(visible["fixed_vertices"]) == 9 and
         match["center_preview_ref"] == light and match["nose_preview_ref"] == subtle
         and match["rounded_forecast"]["status"] == "pass", "Candidate forecast or native authority differs from 051")
    for key in ("fixed_vertices", "suppressed_vertices", "registered_center", "before", "forecast", "selected_basis"):
        if isinstance(native_before[key], dict):
            invariant = {k for k in native_before[key] if k != "wall_ns"}
            need(all(visible[key][k] == native_before[key][k] for k in invariant), f"Original plan {key} changed")
        else:
            need(visible[key] == native_before[key], f"Original plan {key} changed")


def accept_postwrite(draft):
    confirmation = draft["deformation_visibility"]
    after = confirmation["after"]
    need(confirmation["phase"] == "actual_endpoints" and confirmation["status"] == "clear"
         and after["status"] == "clear" and after["coverage"]["changed_faces"] == 132
         and after["coverage"]["evaluated_triangles"] == 51_048
         and after["work"]["cleared_faces"] == 132 and after["work"]["unknown_faces"] == 0
         and after["work"]["box_rows_cap"] == CAP_BOX_ROWS
         and after["work"]["box_rows"] + SPENT_BOX_ROWS <= CAP_BOX_ROWS,
         "Postwrite visibility did not clear entirely under the original limits")
    return after


def drive(info, leaf, source, frozen, output):
    stages = output["stages"]
    factory = live.product.repair.r1.client
    with factory(leaf / "production", info["cfg"], source["identity"]) as rpc:
        schema = live.catalog(rpc, leaf)
        registered = schema["reference_ref"]["const"]
        need({"center_preview_ref", "nose_preview_ref"} <= schema.keys(), "Frozen ordinary plan API absent")
        client = Client(rpc, leaf, "production")
        output["left_protection"] = live.left_guard(client, info)
        bound = live.bind(client, info)
        scope = bound["scope_ref"]
        prior.state(client, info, scope, "base", registered, "base", stages, frozen)
        subtle = live.preview(client, bound, "subtle")["preview_ref"]
        earlier = prior.state(client, info, scope, subtle, registered, "subtle", stages, frozen)["native_after"]
        light = live.preview(client, bound, "light", previous=subtle)["preview_ref"]
        prior.state(client, info, scope, light, registered, "light", stages, frozen)
        restored, _ = client.refine("REVERT_LIGHT", "revert", status="reverted", preview_ref=light)
        need(restored["restored_selected_preview_ref"] == subtle, "Old ordinary retreat did not restore subtle")
        retained = live.native(info, "restored_subtle", "before_balance_plan", subtle)
        prior.unchanged_native(retained, earlier)
        plan, offer = prior.balance_plan(client, scope, light, subtle)
        again = live.native(info, "restored_subtle", "after_balance_plan", subtle)
        live.invariant(retained, again)
        output.update(old_subtle_ref=subtle, old_light_ref=light, scope_ref=scope, frozen_plan=plan,
                      clock_balance_plan=live.call_proof(leaf, "BALANCE_PLAN"))
        if not offer:
            output["status"] = "stopped_before_joint_trial"
            return
        approve_plan(plan, light, subtle)
        draft, error = client.call("BALANCED_PREVIEW", TOOL, offer["arguments"])
        output.update(candidate_receipt=draft, clock_joint_preview=live.call_proof(leaf, "BALANCED_PREVIEW"))
        if error or draft.get("status") != "previewed":
            refused = live.native(info, "restored_subtle", "after_refused_preview", subtle)
            prior.unchanged_native(earlier, refused)
            output.update(status="unknown_or_refused_rolled_back", rollback_native=refused)
            return

        balanced = draft["preview_ref"]
        try:
            output["actual_visibility"] = accept_postwrite(draft)
            state = prior.state(client, info, scope, balanced, registered, "balanced", stages, frozen)
            before = state["native_after"]
            output["actual_contact"] = export_endpoint(info, leaf, draft)
            immutable = live.native(info, "balanced", "after_contact_export", balanced)
            live.invariant(before, immutable)
            output["independent_visibility"] = actual_audit(leaf, live.product.SOURCE)
            output["independent_geometry"] = prior.score_gate(leaf)
            if (output["independent_visibility"]["status"] != "pass"
                    or output["independent_geometry"]["status"] != "pass"):
                output.update(status="independent_gate_failed",
                              rollback=prior.rollback(client, info, balanced, subtle, earlier))
                return
            stock = live.ordinary.PREV.prior
            evidence, envelope = prior.one_tool(client, "BALANCED_HQ", "view_preview", accepted="preview_view",
                                                preview_ref=balanced, view_set="complete")
            output["ordinary_pictures"] = stock.capture(envelope, leaf / "BALANCED_PNG", evidence, draft)
            review, _ = client.refine("BALANCED_PRODUCT_REVIEW", "review", status="reviewed",
                                       preview_ref=balanced, profile_detail="summary")
            need(stock.protected(review["checks"]), "Ordinary actual protection or contact not verified")
            after_views = live.native(info, "balanced", "after_views_and_review", balanced)
            live.invariant(before, after_views)
            need(review["preview_ref"] == draft["preview_ref"], "Final editable review no longer owns these exact images")
            args = live.product.BASE.commit_request(draft, review, "bounded-visibility-052")
            authority = {"preview_ref": balanced, "review_ref": review["review_ref"]}
            saved, _ = prior.one_tool(client, "CONDITIONAL_ONE_SAVE", "commit", accepted="saved",
                                      commit_authority=authority, **args)
            output["save"] = saved
        except Exception:
            output.update(status="blocked_without_delivery", error=traceback.format_exc())
            sent_save = (leaf / "CONDITIONAL_ONE_SAVE.json").exists()
            if not sent_save and not list((leaf / "delivery").glob("*.blend*")):
                output["rollback"] = prior.rollback(client, info, balanced, subtle, earlier)
            return
    output["delivery"] = prior.independent_reopen(leaf, info, output["save"], draft, stages["balanced"]["native_after"])
    old_reopen = ROOT.with_name("M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1") / "fixture/independent_visual_002/before/NATIVE_REOPEN.json"
    original = read(old_reopen)
    need(original["input"]["sha256"] == info["row"]["asset"]["sha256"] and
         output["delivery"]["key_exercise"]["zero_weight_geometry_sha256"] == original["evaluated_geometry_sha256"],
         "Reopened editable key weight zero did not recover exact before geometry")
    output["delivery"]["key_zero_matches_original_native"] = pin(old_reopen)
    output["delivery"]["independently_rescored"] = saved_geometry_audit(leaf)
    output["status"] = "saved_verified"


def run_candidate(generation, src, commit, export):
    set_scope()
    frozen051 = check_old()
    began = now()
    source = live.select(src, commit, export=export)
    leaf = ROOT / "ordinary" / generation
    prep = leaf.with_name(generation + "_plan")
    row, reg, frozen = live.sources(prep)
    put(prep / "INPUTS.json", {**frozen051, "plan": pin(prep / "PLAN.json"), "product": source,
                              "runner": pin(Path(__file__)), "contact_worker": pin(HERE / "contact052.py"),
                              "scope_session": SESSION, "total_trial_limit": live.LIMITS["attempts"]})
    output = {"status": "failed", "stages": {}}
    try:
        with live.owned(leaf, row, reg, source, dossier=prior.DOSSIER) as info:
            info = prior.configure_balance(leaf, info)
            drive(info, leaf, source, frozen, output)
    except Exception:
        output.update(error=traceback.format_exc())
        print(output["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        files = [pin(path) for path in (leaf / "delivery").glob("*.blend")]
        output.update(wall_ns=now() - began, inputs=pin(prep / "INPUTS.json"), product=source,
                      files=files, models=0,
                      owner_exit=pin(leaf / "OWNER_EXIT.json") if (leaf / "OWNER_EXIT.json").exists() else None)
        if files and output["status"] != "saved_verified":
            output["status"] = "saved_but_unverified"
        put(leaf / "RESULT.json", output)
    return output["status"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("preflight", "candidate", "foreground"))
    parser.add_argument("--generation")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    if args.operation == "preflight":
        proof = check_old()
        print(proof["expected_support_sha256"])
        return True
    need(args.generation and args.source and args.commit, "Exact auxiliary generation and frozen product required")
    if args.operation == "foreground":
        need(not args.export, "Export only once ahead of exclusive host tests")
        set_scope()
        return control051.run_control(args.generation, args.source, args.commit)
    return run_candidate(args.generation, args.source, args.commit, args.export) == "saved_verified"


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
