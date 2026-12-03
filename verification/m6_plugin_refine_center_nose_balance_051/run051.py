"""Inspect the original real catalog and drive a single authorized balance trial."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_live_opposite_eye_050"))
import run050 as live

ROOT = live.ROOT.with_name("M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051")
PRIOR = live.ROOT
PRIOR_RUN = PRIOR / "ordinary/candidate_001"
BASE_COMMIT = "d2c8ab0b3df9c93f95175b10f5615ec574083ee9"
BASE_SOURCE = PRIOR / "candidate_d2c8ab0/src"
START = "f2e9b56ecf491d998a241dae3aa768fc9c57bf25"
CONTRACT = "2b128b2e:docs/M6_PLUGIN_REFINE_CENTER_NOSE_BALANCE_051_TASK.md"
CONTRACT_BLOB = "25456547a3fcc55dfbd1b78a28c25a2234773a91"
DOSSIER = PRIOR / "registration/DOSSIER.json"
SESSION = "local-refine-051"
BASELINE = ROOT / "intake/BASELINE.json"
TOL_MM = 0.008
need, read, put, pin, checked, now = live.need, live.read, live.put, live.pin, live.checked, live.now
TOOL, OBSERVE = live.TOOL, live.OBSERVE


def verify_baseline():
    need(live.old.git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB, "Wrong fixed 051 contract")
    need(not live.old.git("diff", "--name-only", BASE_COMMIT, START, "--", "human_eye_plugin"),
         "050 plugin is absent on the implementation base")
    stamp = live.select(BASE_SOURCE, BASE_COMMIT)
    result = read(PRIOR_RUN / "RESULT.json")
    need(stamp == result["actual_product"] and result["status"] == "native_live_readback_complete",
         "Actual 050 product or source evidence changed")
    catalog = PRIOR_RUN / "TOOLS_PRODUCTION.json"
    schema, = [tool["inputSchema"]["properties"] for tool in read(catalog) if tool["name"] == TOOL]
    need("plan_visible_lift" in schema["op"]["enum"] and
         {"center_preview_ref", "nose_preview_ref", "target_id"}.isdisjoint(schema),
         "The earlier current ordinary route may already allow the joint targets")
    phases = {}
    for stage in ("base", "subtle", "light"):
        native = result["stages"][stage]
        need(native["native_geometry"]["archive_coordinates_exact"], "No equivalent actual 050 original dose")
        packet = checked(native["reply"]["receipt"])
        response = read(packet)["body"]["opposite_eye_comparison"]
        sections = response["section"]
        need(sections["status"] == "measured" and sections["target"]["nasal_crest"]["status"] == "measured",
             "Comparable old center or nasal peak is unavailable")
        data = phases[stage] = {"measurement": pin(packet), "native": native["native_before"],
            "measured_old_excess_mm": sections["target_excess_sag_mm"],
            "measured_old_crest_mm": sections["target"]["nasal_crest"]["outward_above_own_chord_mm"]}
        if stage != "base":
            path = PRIOR_RUN / (stage.upper() + "_PLAN.json")
            plan = read(path)["body"]
            args = plan["next_actions"]["preview_visible_only"]["arguments"]
            need(set(args) == {"op", "session_id", "scope_ref", "edit", "strength", "direction", "visible_lift_plan_ref"}
                 and args["strength"] == plan["visible_support"]["strength"] == stage, "Unexpected original action")
            data["actual_old_plan"] = pin(path)
    fine, fuller = phases["subtle"], phases["light"]
    need(fine["measured_old_excess_mm"] - fuller["measured_old_excess_mm"] > TOL_MM
         and fuller["measured_old_crest_mm"] - fine["measured_old_crest_mm"] > TOL_MM,
         "One previously tested dose already satisfies the joint 051 conditions")
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    report = {"status": "prior_actual_doses_and_catalog_verified", "contract": CONTRACT, "contract_blob": CONTRACT_BLOB,
              "source": stamp, "exact_050_original": pin(PRIOR_RUN / "RESULT.json"), "catalog": pin(catalog),
              "checked_narrow_ordinary_control": "same registered visible-only lift with two existing allowed controls",
              "number_tolerance_mm": TOL_MM, "phases": phases,
              "current_route_has_two_reference_controls": False, "new_blender_processes": 0}
    put(BASELINE, report)
    return report


def set_scope():
    live.ROOT, live.CONTRACT, live.CONTRACT_BLOB, live.SESSION = ROOT, CONTRACT, CONTRACT_BLOB, SESSION
    live.DOSSIER = DOSSIER
    live.opposite = opposite


class Client(live.Business):
    def refine(self, tag, op, *, status=None, session=SESSION, **arguments):
        return super().refine(tag, op, status=status, session=session, **arguments)


def opposite(client, tag, ref, scope, registered, *, session=SESSION):
    return client.refine(tag, "review", preview_ref=ref, scope_ref=scope, profile_detail="opposite_eye",
                         reference_ref=registered, session=session)


def configure_balance(leaf, info, enabled=True):
    spec = read(info["cfg"])
    local = spec["local_refine"]
    need("opposite_eye" in local and "review_file" not in local and "measurement" not in local
         and local["trial_limits"] == live.LIMITS, "Unexpected scope or hidden reference")
    if enabled:
        local["center_nose_balance"] = True
    path = leaf / "LIVE_BALANCE_051.json"
    put(path, spec)
    return {**info, "cfg": path}


def one_tool(client, tag, op, *, accepted=None, commit_authority=None, **args):
    """Record HQ content and one authorized delivery using the ordinary MCP stream."""
    need(op in {"view_preview", "commit"}, "Only a current render or an authorized save can use image-capable transport")
    if op == "commit":
        need(commit_authority and accepted == "saved" and args["preview_ref"] == commit_authority["preview_ref"]
             and args["review_ref"] == commit_authority["review_ref"] and args["delivery"] == "save_copy_and_reopen",
             "No actual combined engineering pass and current review for this save")
    arguments = {"op": op, "session_id": SESSION, **args}
    envelope = client.rpc.rpc("tools/call", {"name": TOOL, "arguments": arguments})
    body = json.loads(envelope["content"][0]["text"])
    clock = client.leaf / client.name / f"{client.rpc.sequence:03}_CLOCK.json"
    put(client.leaf / f"{tag}.json", {"tool": TOOL, "args": arguments, "body": body, "clock": pin(clock),
        "is_error": envelope["isError"], "received_types": [part["type"] for part in envelope["content"]]})
    need(not envelope["isError"] and body["status"] == accepted, f"Actual {op} did not pass: {body.get('error')}")
    return body, envelope


def balance_plan(client, scope, light_ref, subtle_ref):
    body, error = client.refine("BALANCE_PLAN", "plan_visible_lift", scope_ref=scope, strength="light",
                                center_preview_ref=light_ref, nose_preview_ref=subtle_ref)
    if error or body["status"] != "visible_lift_plan":
        return body, None
    need(body["writes"] == 0 and body["trial_attempt_consumed"] is False
         and body["visible_support"]["basis_preview_ref"] == subtle_ref, "Balance plan changed or detached the prior draft")
    offered = body["next_actions"]["preview_visible_only"]
    need(offered == {"tool": TOOL, "arguments": {"op": "preview", "session_id": SESSION,
        "scope_ref": scope, "edit": "lift_dent", "strength": "light", "direction": "surface_outward",
        "visible_lift_plan_ref": body["plan_ref"]}}, "New feature requires unsafe/new edit options")
    return body, offered


def exact_old(base, draft, registration, freeze, stage):
    result = live.checked_geometry(base, draft, registration, freeze, stage)
    need(result["archive_coordinates_exact"], "Local trial no longer matches the earlier source and dose")
    return result


def unchanged_native(left, right):
    for key in ("array", "normals"):
        with (np.load(checked(left[key]), allow_pickle=False) as a,
              np.load(checked(right[key]), allow_pickle=False) as b):
            need(a.files == b.files and all(np.array_equal(a[field], b[field]) for field in a.files),
                 "Revert did not restore identical earlier native shape and normals")


def score_gate(leaf):
    scorer = HERE / "audit051.py"
    output = leaf / "INDEPENDENT_BEFORE_SAVE.json"
    runner = subprocess.run([sys.executable, "-B", str(scorer), "score", "--case", str(leaf), "--out", str(output)],
                            cwd=HERE.parents[1], capture_output=True, check=False, timeout=120)
    logs = {"returncode": runner.returncode, "stdout_utf8": runner.stdout.decode("utf8", errors="replace"),
            "stderr_utf8": runner.stderr.decode("utf8", errors="replace"), "scorer": pin(scorer)}
    put(leaf / "INDEPENDENT_SCORER_EXECUTION.json", logs)
    if not output.exists():
        return {"status": "independent_evidence_unavailable"}
    return read(output)


def state(client, info, scope, ref, registered, stage, results, freeze):
    row = live.stage_read(client, info, ref, stage, scope, registered)
    results[stage] = row
    if stage != "balanced":
        base = results["base"]["native_before"]
        row["native_geometry"] = exact_old(base, row["native_before"], info["registration"], freeze,
            "subtle" if stage == "restored_subtle" else stage)
    put(info["leaf"] / (stage.upper() + "_STAGE.json"), row)
    return row


def rollback(client, info, draft, subtle, old_native, tag="REVERT_BALANCED"):
    restored, _ = client.refine(tag, "revert", status="reverted", preview_ref=draft)
    need(restored["restored_selected_preview_ref"] == subtle, "Balanced rollback did not restore subtle")
    reopened = live.native(info, "after_balance_revert", "after_read", subtle)
    unchanged_native(old_native, reopened)
    return {"receipt": live.call_proof(info["leaf"], tag), "native": reopened, "prior_exact": True}


def drive(info, leaf, source, freeze):
    states = {}
    output = {"status": "failed", "stages": states}
    closed = live.product.repair.r1.client
    with closed(leaf / "production", info["cfg"], source["identity"]) as rpc:
        schema = live.catalog(rpc, leaf)
        need({"center_preview_ref", "nose_preview_ref"} <= schema.keys() and
             "opposite_eye" in schema["profile_detail"]["enum"], "Public balance/eye entry absent")
        client = Client(rpc, leaf, "production")
        registered = schema["reference_ref"]["const"]
        output["left_protection"] = live.left_guard(client, info)
        bound = live.bind(client, info)
        scope = bound["scope_ref"]
        state(client, info, scope, "base", registered, "base", states, freeze)
        subtle = live.preview(client, bound, "subtle")["preview_ref"]
        earlier = state(client, info, scope, subtle, registered, "subtle", states, freeze)["native_after"]
        light = live.preview(client, bound, "light", previous=subtle)["preview_ref"]
        state(client, info, scope, light, registered, "light", states, freeze)
        removed, _ = client.refine("REVERT_LIGHT", "revert", status="reverted", preview_ref=light)
        need(removed["restored_selected_preview_ref"] == subtle, "Original light rollback lost earlier subtle")
        restored = live.native(info, "restored_subtle", "before_balance_plan", subtle)
        unchanged_native(earlier, restored)
        plan, offer = balance_plan(client, scope, light, subtle)
        after_plan = live.native(info, "restored_subtle", "after_balance_plan", subtle)
        live.invariant(restored, after_plan)
        output.update(old_subtle_ref=subtle, old_light_ref=light, scope_ref=scope, balance_plan=plan,
                      earlier_actual_restored=True)
        if offer is None:
            output.update(status="refused_before_trial", native_after_refusal=after_plan)
            return output
        draft, error = client.call("BALANCED_PREVIEW", TOOL, offer["arguments"])
        if error or draft.get("status") != "previewed":
            refused = live.native(info, "restored_subtle", "after_refused_preview", subtle)
            unchanged_native(earlier, refused)
            output.update(status="refused_or_rolled_back_preview", rejected_preview=draft, native_after_refusal=refused)
            return output
        balanced = draft["preview_ref"]
        output["balanced_preview"] = draft
        try:
            balance_state = state(client, info, scope, balanced, registered, "balanced", states, freeze)
            before = balance_state["native_after"]
            attempts = read(checked(before["state"]))["scope"]["ordinary_attempts"]
            need(attempts == 3, "Balanced attempt is outside the original trial count")
            evidence, response = one_tool(client, "BALANCED_HQ", "view_preview", accepted="preview_view",
                                          preview_ref=balanced, view_set="complete")
            stock = live.ordinary.PREV.prior
            output["pictures"] = stock.capture(response, leaf / "BALANCED_PNG", evidence, draft)
            review, _ = client.refine("BALANCED_PRODUCT_REVIEW", "review", status="reviewed",
                                       preview_ref=balanced, profile_detail="summary")
            need(stock.protected(review["checks"]), "Product's actual contact, orientation or protection did not pass")
            after_views = live.native(info, "balanced", "after_views_and_review", balanced)
            live.invariant(before, after_views)
            gate = score_gate(leaf)
            output["independent_before_save"] = gate
            if gate["status"] != "pass":
                output.update(status="combined_gate_failed", rollback=rollback(client, info, balanced, subtle, earlier))
                return output
            commit_args = live.product.BASE.commit_request(draft, review, "balance-051-engineering")
            approved = {"preview_ref": balanced, "review_ref": review["review_ref"]}
            saved, _ = one_tool(client, "CONDITIONAL_ONE_SAVE", "commit", accepted="saved",
                                commit_authority=approved, **commit_args)
            output["save"] = saved
        except Exception:
            output.update(error=traceback.format_exc(), status="blocked_without_delivery")
            if "save" not in output and not list((leaf / "delivery").glob("*.blend*")):
                output["rollback"] = rollback(client, info, balanced, subtle, earlier)
            return output
    output.update(status="saved_verified", delivery=independent_reopen(leaf, info, output["save"], draft,
                  states["balanced"]["native_after"]))
    return output


def independent_reopen(leaf, info, saved, draft, expected):
    prior = live.ordinary.PREV
    file = Path(saved["path"]).resolve(strict=True)
    need(file.parent == (leaf / "delivery").resolve() and pin(file)["sha256"] == saved["saved_sha256"],
         "Saved artifact is not in this owned folder")
    with live.product.repair.r1.client(leaf / "independent_product_reopen", info["cfg"], info["source"]["identity"]) as rpc:
        client = Client(rpc, leaf, "independent_product_reopen")
        connector, error = client._call("INDEPENDENT_REOPEN", TOOL, {
            "op": "verify_delivery", "session_id": SESSION, "operation_id": saved["operation_id"]})
        need(not error and connector["status"] == "verified", "Ordinary independent reopen did not verify")
    native_reopen = connector["verification"]
    proc = native_reopen["process"]
    readback = native_reopen["readback"]
    need(proc["pid"] == readback["pid"] != info["owner"].pid and proc["exit_code"] == 0
         and proc["process_reaped"] and proc["private_profile_removed"] and not proc["forced"]
         and all(readback["checks"].values()) and connector["save_receipt"]["preview_ref"] == saved["preview_ref"]
         and connector["saved_file"]["sha256"] == saved["saved_sha256"],
         "Ordinary independent read did not bind the completed file and its owned process")
    cold = leaf / "COLD_BALANCED"
    process, meta, mesh = prior.cold_snapshot(cold, pin(file), info, saved["layer"], render=False)
    with np.load(checked(expected["array"]), allow_pickle=False) as native:
        need(all(np.array_equal(native[field], mesh[field]) for field in ("world", "triangles", "matrix")),
             "Independent file differs from approved original native preview")
    need(meta["key_exercise"]["restored_geometry_exact"] and
         prior.audit.product_wire_geometry(meta) == draft["evaluated_geometry_sha256"] and
         connector["status"] == "verified" and pin(file)["sha256"] == saved["saved_sha256"],
         "Independent key exercise or ordinary connector scope mismatch")
    return {"source": pin(file), "native": pin(cold / "NATIVE.npz"), "closed": process,
            "ordinary_reopen": connector, "key_exercise": meta["key_exercise"]}


def run_candidate(generation, src, commit, export):
    set_scope()
    frozen = read(BASELINE)
    need(frozen["status"] == "prior_actual_doses_and_catalog_verified", "Original capability was not checked")
    begin = now()
    source = live.select(src, commit, export=export)
    leaf = ROOT / "ordinary" / generation
    prior = leaf.with_name(generation + "_plan")
    row, reg, inputs = live.sources(prior)
    put(prior / "BALANCE_INPUTS.json", {"previous_actual": pin(BASELINE), "product": source, "dossier": pin(DOSSIER),
         "native_inputs": pin(prior / "PLAN.json"), "runner": pin(Path(__file__)),
         "sequence": ["base", "subtle", "light", "revert_light", "balanced"], "models": 0})
    output = {"status": "failed"}
    try:
        with live.owned(leaf, row, reg, source, dossier=DOSSIER) as info:
            info = configure_balance(leaf, info)
            output = drive(info, leaf, source, inputs)
    except Exception:
        output.update(error=traceback.format_exc())
        print(output["error"], flush=True)
    finally:
        leaf.mkdir(parents=True, exist_ok=True)
        delivery = [pin(path) for path in (leaf / "delivery").glob("*.blend")]
        output.update(wall_ns=now() - begin, plan=pin(prior/"BALANCE_INPUTS.json"), actual_product=source,
                      delivery_files=delivery, models=0,
                      owner_exit=pin(leaf/"OWNER_EXIT.json") if (leaf/"OWNER_EXIT.json").exists() else None)
        if delivery and output["status"] != "saved_verified":
            output["status"] = "saved_but_unverified"
        put(leaf / "RESULT.json", output)
    return output["status"] in {"refused_before_trial", "refused_or_rolled_back_preview", "combined_gate_failed",
                                 "saved_verified"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["baseline", "candidate"])
    parser.add_argument("--generation")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--export", action="store_true")
    options = parser.parse_args()
    if options.operation == "baseline":
        verify_baseline()
    else:
        need(options.generation and options.source and options.commit, "Lock one candidate Git object and raw generation")
        raise SystemExit(0 if run_candidate(options.generation, options.source, options.commit, options.export) else 1)
