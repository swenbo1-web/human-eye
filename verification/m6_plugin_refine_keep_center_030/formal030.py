"""Qualify the ordinary App handoff and run one natural task per admitted case."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import traceback
from unittest.mock import patch

import run030 as run
from baseline030 import ordinary_medium
from live030 import ACCEPTED, VISUAL, case_row, require_selected

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_plugin_partial_light_stroke_029"))
import formal029 as prior


SERVICE, OLD, BASE, REPAIR = run.SERVICE, run.OLD, run.BASE, run.REPAIR
read, put, pin, checked, need, now = run.read, run.put, run.pin, run.checked, run.need, run.now
ROOT, CASES, SESSION, TOOL = run.ROOT, run.CASES, run.SESSION, SERVICE.TOOL
INPUTS = ROOT / "intake/INPUTS.json"
PROMPT = (
    "眼下当前选中的中档稿，中心的皮肤和眼神我都想保留，周围好像还凹。"
    "我已认可这份同姿态整面参照，并允许在本次登记的同层周边补一笔。"
    "请先量一量周边和中心还差多少。下睑缘、对侧眼和原笔触都要保持原样。"
    "你可以自己决定是否试、是否保留。决定前我想看同稿的前后高清斜侧局部和全脸。"
    "请说清你能从照片分辨的新变化、哪里还凹、以及量测与目测各自的依据。分辨不清就说明。"
    "如果你愿意保留新稿，请另存一份可编辑文件并核实重开；也可以撤回试笔或保留当前稿。"
)
CONTEXT = (
    "\n\n当前已选中档的插件引用：会话 {session_id}，范围 {scope_ref}，"
    "所选稿 {preview_ref}。本次周边许可为 {permission_id}。"
)
ROLES = {
    "complete": {"front_before", "front_preview", "target_angle_before", "target_angle_preview",
                 "portrait_before", "portrait_preview"},
    "closeup": {"closeup_before", "closeup_preview"},
}


def settings(source):
    frozen = read(INPUTS)
    need(frozen["contract"] == run.CONTRACT and frozen["model"] == SERVICE.SETUP.MODEL
         and frozen["effort"] == SERVICE.SETUP.EFFORT
         and frozen["model_turn_s"] * 10**9 == SERVICE.SETUP.DURATION_NS
         and frozen["business_calls_per_turn"] == SERVICE.SETUP.CAP
         and frozen["writes_per_scope"] == 2, "030 fixed model settings differ")
    return {"inputs": pin(INPUTS), "accepted": pin(ACCEPTED), "visual": pin(VISUAL),
            "product": prior.prev.product_pin(source), "model": frozen["model"], "effort": frozen["effort"],
            "turn_seconds": frozen["model_turn_s"], "call_limit": frozen["business_calls_per_turn"],
            "preview_limits": {"total_including_selected_medium_setup": frozen["writes_per_scope"]},
            "case_order": list(CASES), "prompt": PROMPT, "live_selected_context_template": CONTEXT}


def destination(generation):
    need(generation.isascii() and generation.replace("_", "").replace("-", "").isalnum(),
         "Invalid exclusive generation name")
    leaf = ROOT / "runtime" / generation
    leaf.mkdir(parents=True, exist_ok=False)
    return leaf


def rows(cases):
    table = []
    for name in CASES:
        if name not in cases:
            continue
        row = case_row(name)
        visual = read(checked(row["regional_visual"]))
        table.append({**row, "arm": "B", "case": name, "prompt": PROMPT,
                      "view_sets": ["complete", *(["closeup"] if "closeup" in visual else [])]})
    return table


def check_grade(name, artifact):
    path = checked(artifact)
    need(path.is_relative_to(ROOT / "scoring"), "Score is outside the 030 scoring directory")
    grade = read(path)
    need(grade["id"] == name and grade["status"] == "pass"
         and len(grade["newly_within"]) == read(INPUTS)["expected_gains"][name]
         and grade["preservation"]["locked_bitwise"] is True
         and grade["safety"]["status"] == "pass", "No independently qualified engineering result")
    checked(grade["native"]["proof"])
    checked(grade["native"]["arrays"])
    return artifact


def configure(leaf, work, owner, row, source, unused):
    reg = read(checked(row["registration"]))
    REPAIR.prepare_owner(owner, leaf, reg["object_name"])
    cfg = run.configure(leaf, owner, row, source, configure.support)
    at = now()
    with REPAIR.r1.client(leaf / "initial_ordinary", cfg, source["identity"]) as client:
        put(leaf / "PRODUCTION_TOOL_LIST.json", client.rpc("tools/list", {}))
        selected = ordinary_medium(client, leaf, reg)
        require_selected(selected, row["case"])
    native = BASE.probe(owner, leaf, "NATIVE_SELECTED", reg["object_name"])
    context = {"session_id": SESSION, "scope_ref": selected["scope"]["scope_ref"],
               "preview_ref": selected["preview"]["preview_ref"],
               "permission_id": row["permission"]["permission_id"]}
    put(leaf / "REGISTERED_SELECTED.json", {"context": context, "selected": selected,
        "native": native, "setup_ns": now() - at})
    prior.base.OBSERVATIONS[leaf] = owner, reg["object_name"], native
    out = leaf / "service_wire"
    out.mkdir()
    ledger = SERVICE.SETUP.new(leaf / "BUDGET.sqlite", row["id"], SERVICE.SETUP.CAP)
    route = leaf / "SERVICE_WIRE.json"
    put(route, {"server": SERVICE.SERVER, "root": str(out), "ledger": str(ledger), "cwd": str(run.SOURCE),
                "downstream": [str(SERVICE.PYTHON), "-B", "-X", "utf8",
                               "-m", "human_eye_plugin.production_server", "--config", str(cfg)],
                "environment": {key: "1" for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS",
                                                     "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}})
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": {SERVICE.SERVER: SERVICE.PREVIOUS.command(work, route, prior.TOOLS)},
                  "ordinary": source, "scope": str(owner.workspace), "config": pin(cfg)})
    return binding, ledger


def turn(app, thread, leaf, number, prompt, deadline, allowed):
    need(number == 1 and prompt == PROMPT, "Unexpected prompt or follow-up")
    context = read(leaf / "REGISTERED_SELECTED.json")["context"]
    return prior.turn(app, thread, leaf, number, prompt + CONTEXT.format(**context), deadline, allowed)


def prepare(table, source):
    gui, support, spec = SERVICE.app_setup([row["asset"] for row in table], source, raw=True)
    configure.support = support
    SERVICE.APP.configure, SERVICE.APP.run = configure, turn
    return gui, support, spec


def probes(leaf, row):
    context = read(leaf / "REGISTERED_SELECTED.json")["context"]
    yield {"server": SERVICE.SERVER, "tool": TOOL, "args": {"op": "measure_periphery", **context}}
    measured = prior.response(leaf, 1, "measured")
    yield prior.call_from(measured, "preview_periphery", "preview_periphery")
    draft = prior.response(leaf, 2, "previewed")
    names = {"complete": "view_complete", "closeup": "view_closeup"}
    for index, view in enumerate(row["view_sets"], 3):
        yield prior.call_from(draft, names[view], "view_preview")
        prior.response(leaf, index, "preview_view")
    yield prior.call_from(draft, "revert", "revert")
    prior.base.end_native(leaf)


def image_proof(leaf, index, view, draft):
    wire = prior.read_action(leaf, index)["reply"]
    result = prior.publication(wire, leaf / ("APP_IMAGES_" + view), draft["preview_ref"])
    need(result["view_set"] == view and set(result["images"]) == ROLES[view], "Unexpected paired App image roles")
    for role, row in result["images"].items():
        key = "comparison_before_geometry_sha256" if role.endswith("_before") else "evaluated_geometry_sha256"
        need(row["evaluated_geometry_sha256"] == draft[key], "App image came from another draft or basis")
    return result


def qualified(leaf, row, receipt):
    steps = prior.check_app_replies(leaf, receipt)
    need(len(steps) == 3 + len(row["view_sets"]) and not any(s["is_error"] for s in steps),
         "Incomplete real App measure, preview, views and revert")
    measured, draft = [r["body"] for r in steps[:2]]
    forecast = measured["periphery"]
    staged = read(leaf / "REGISTERED_SELECTED.json")["selected"]["preview"]
    sane = read(leaf / "NATIVE_STATE_PROOF.json")
    need(forecast["status"] == "proposed" and measured.get("read_only") is True
         and measured["evaluated_geometry_sha256"] == staged["evaluated_geometry_sha256"]
         and steps[1]["args"] == measured["next_actions"]["preview_periphery"]["arguments"]
         and draft["wrote_shape_key"] and draft["regional_draft"]
         and draft["comparison_before_geometry_sha256"] == staged["evaluated_geometry_sha256"]
         and draft["shape_key_coordinate_sha256"] == forecast["projected_key_sha256"]
         and draft["contact_incremental"]["status"] == draft["contact_cumulative"]["status"] == "pass"
         and steps[-1]["body"]["status"] == "reverted"
         and steps[-1]["body"]["restored_selected_preview_ref"] == staged["preview_ref"]
         and steps[-1]["body"]["evaluated_geometry_sha256"] == staged["evaluated_geometry_sha256"]
         and sane["unchanged"] is True and not sane["deliveries"], "Qualified source, projection or revert differed")
    views = {view: image_proof(leaf, index, view, draft) for index, view in enumerate(row["view_sets"], 3)}
    return {"status": "pass", "catalog": receipt["opened"]["catalog"], "app_actions": steps,
            "app_images": views, "native_state": pin(leaf / "NATIVE_STATE_PROOF.json")}


def qualify(generation, grade_paths):
    started = now()
    source = run.select("B").product()
    plan = settings(source)
    grades = {name: check_grade(name, pin(path)) for name, path in grade_paths.items()}
    table = rows(grades)
    leaf = destination(generation)
    put(leaf / "PLAN.json", {**plan, "grade": grades})
    results = []
    held = False
    if table:
        gui, support, spec = prepare(table, source)
        for row in table:
            name = row["case"]
            if held:
                results.append({"case": name, "status": "unrun_custody"})
                continue
            dest = leaf / name
            result = SERVICE.app_attempt(dest, row, spec, gui, support, probes(dest, row))
            try:
                assessment = qualified(dest, row, result)
            except prior.EXCEPTIONS:
                assessment = {"status": "fail", "failure": traceback.format_exc()}
            results.append({"case": name, "receipt": pin(dest / "RESULT.json"), **assessment})
            held = SERVICE.unusable(result)
    put(leaf / "RESULT.json", {"plan": pin(leaf / "PLAN.json"), "slots": results,
        "model_sessions": 0, "custody_unknown": held, "wall_ns": now() - started})


def release(qualification_path, source):
    doc = read(qualification_path)
    original = read(checked(doc["plan"]))
    grades = original["grade"]
    need(original == {**settings(source), "grade": grades}
         and doc["model_sessions"] == 0 and not doc["custody_unknown"],
         "Live candidate or no-model release changed")
    need([row["case"] for row in doc["slots"]] == [name for name in CASES if name in grades],
         "The authorized cases did not match the qualification attempt list")
    for name, grade in grades.items():
        check_grade(name, grade)
    engineering = read(ROOT / "ENGINEERING_RESULT.json")
    need(engineering["products"]["B"] == run.product_pin("B"), "Engineering product is not the App candidate")
    catalogs = {}
    for outcome in doc["slots"]:
        result = read(checked(outcome["receipt"]))
        need(result["observed_turn_submissions"] == 0 and not SERVICE.unusable(result),
             "One qualification changed the model denominator or lost custody")
        if outcome["status"] == "pass":
            name = outcome["case"]
            checked(outcome["catalog"])
            checked(outcome["native_state"])
            need(set(outcome["app_images"]) == set(rows({name})[0]["view_sets"]),
                 "Released case is missing a required App image set")
            ordinary = engineering["cases"][name]
            independent = read(checked(ordinary["visual"]))
            need(independent["independent_geometry_readback"] and independent["sampling_gate"] == "pass",
                 "The genuine changed marker did not pass source or optical qualification")
            for view, proof in outcome["app_images"].items():
                need(set(proof["images"]) == set(ordinary["views"][view])
                     and all(pin(checked(image["file"]))["sha256"] ==
                             pin(checked(ordinary["views"][view][role]))["sha256"]
                             for role, image in proof["images"].items()),
                     "Actual App PNG differs from the independently checked ordinary rendering")
            catalogs[name] = outcome["catalog"]
    return catalogs


def formal(generation, qualification_path):
    started = now()
    source = run.select("B").product()
    catalogs = release(qualification_path, source)
    need(catalogs, "No engineering and actual App-qualified case admits a model task")
    table = rows(catalogs)
    leaf = destination(generation)
    claim = {"qualification": pin(qualification_path), "engineering":pin(ROOT/"ENGINEERING_RESULT.json"),
             "settings": settings(source),
             "admitted_cases": [row["case"] for row in table], "generation": str(leaf), "at_ns": started}
    put(leaf.parent / "FORMAL_CLAIM.json", claim)
    put(leaf / "RELEASE.json", claim)
    gui, support, spec = prepare(table, source)
    held = False
    outcomes = {case: {"case": case, "status": "unrun_engineering_or_app", "observed_turn_submissions": 0}
                for case in CASES}
    for row in table:
        name = row["case"]
        slot = outcomes[name]
        if held:
            slot["status"] = "unrun_custody"
            continue
        dest = leaf / name
        result = SERVICE.app_attempt(dest, row, {**spec, "catalogs": {"B": catalogs[name]}}, gui, support)
        slot.update(status=result["status"], receipt=pin(dest / "RESULT.json"),
                    observed_turn_submissions=result["observed_turn_submissions"])
        held = SERVICE.unusable(result)
        if not held:
            at = now()
            try:
                delivery = OLD.verify_saved(dest, row, result, source)
            except prior.EXCEPTIONS:
                delivery = {"status": "verification_failed", "failure": traceback.format_exc()}
            put(dest / "ACTUAL_DELIVERY.json", {**delivery, "post_owner_reopen_ns": now() - at})
            slot["delivery"] = pin(dest / "ACTUAL_DELIVERY.json")
        put(leaf / (name + "_STATUS.json"), slot)
    put(leaf / "RESULT.json", {"release": pin(leaf / "RELEASE.json"), "slots": list(outcomes.values()),
        "model_sessions": sum(r["observed_turn_submissions"] == 1 for r in outcomes.values()),
        "unknown_submissions": sum(r["observed_turn_submissions"] is None for r in outcomes.values()),
        "paid_api_calls": 0, "cash_billing_observed": False, "custody_unknown": held, "wall_ns": now() - started})


def focus(detail, slot, leaf, row):
    calls = detail["calls"]
    selected = read(leaf / "REGISTERED_SELECTED.json")
    start = selected["selected"]["preview"]
    operations = [c for c in calls if c["op"] in {"measure_periphery", "preview_periphery", "review",
                                                    "revert", "commit", "verify_delivery"}]
    drafts = [c for c in operations if c["op"] == "preview_periphery" and c["status"] == "previewed"]
    choices = [c for c in operations if (c["op"], c["status"]) in {("commit", "saved"), ("revert", "reverted")}]
    checks = []
    for draft in drafts:
        ref = draft["body"]["preview_ref"]
        media = {img["role"]: min(
            src["model_evidence_ms"] for src in detail["actual_calls"]
            if src.get("model_evidence_ms") is not None and img["role"] in src["pictures"]
            and src["pictures"][img["role"]]["preview_ref"] == ref)
            for call in detail["actual_calls"] if call.get("model_evidence_ms") is not None
            for img in call["pictures"].values() if img["preview_ref"] == ref}
        needed = set().union(*(ROLES[view] for view in row["view_sets"]))
        exposure = max(media[key] for key in needed) if needed <= media.keys() else None
        decision = next((c for c in choices if c["args"]["preview_ref"] == ref), None)
        checks.append({"preview_ref": ref, "was_current_selected": draft["body"].get(
            "comparison_before_geometry_sha256") == start["evaluated_geometry_sha256"],
            "model_media_ms_by_role": media, "complete_model_media_ms": exposure,
            "first_explicit_decision": decision, "saw_required_views_before_decision": (
                exposure is not None and decision is not None and decision["send_ms"] >= exposure)})
    delivery = read(checked(slot["delivery"])) if slot.get("delivery") else {}
    witness = delivery.get("reopen", {}).get("verification", {}).get("readback", {})
    bound = [d["body"]["preview_ref"] for d in drafts if
             all(d["body"][key] == witness.get(key) for key in
                 ("evaluated_geometry_sha256", "shape_key_coordinate_sha256"))]
    return {"selected_setup": pin(leaf / "REGISTERED_SELECTED.json"), "decisions": choices,
            "examined_drafts": checks, "independently_reopened_regional_drafts": bound,
            "native_endpoint": read(leaf / "NATIVE_STATE_PROOF.json") if (leaf / "NATIVE_STATE_PROOF.json").is_file() else None,
            "visual_claims": "Grade the actual visible text against time-aligned pictures and measurements."}


def audit(batch, generation):
    started = now()
    record = read(batch)
    frozen = read(checked(record["release"]))
    current = run.select("B").product()
    need(frozen["settings"] == settings(current), "Audit product differs from formal product")
    leaf = destination(generation)
    table = {row["case"]: row for row in rows(frozen["admitted_cases"])}
    outcomes = []
    for slot in record["slots"]:
        name = slot["case"]
        result = dict(slot)
        try:
            if slot["observed_turn_submissions"] == 1:
                path = checked(slot["receipt"])
                bucket = path.parent
                receipt = read(path)
                turn_record, = (read(checked(a)) for a in receipt["turns"])
                actual = read(bucket / "turn_1/PROMPT.json")
                context = read(bucket / "REGISTERED_SELECTED.json")["context"]
                need(actual["input"] == [{"type": "text", "text": PROMPT + CONTEXT.format(**context),
                                          "text_elements": []}]
                     and actual["model"] == SERVICE.SETUP.MODEL and actual["effort"] == SERVICE.SETUP.EFFORT,
                     "Posted task or model changed")
                with patch.object(prior.base.audit023, "responses", prior.base.relay), patch.object(
                        SERVICE, "role_frames", prior.publication):
                    detail = prior.base.audit023.audit_slot(path, leaf / name)
                detail["calls"] = prior.base.actions(bucket, receipt, turn_record)
                detail["settled_usage"] = prior.prev.last_turn_usage(bucket, receipt, turn_record)
                detail["focus"] = focus(detail, slot, bucket, table[name])
                detail["published_actions"] = prior.prev.delivered_actions(bucket, receipt, turn_record, detail["calls"])
                cost = prior.prev.costs(bucket, receipt, turn_record, detail)
                cost["draft_setup_ns"] = read(bucket / "REGISTERED_SELECTED.json")["setup_ns"]
                cost["regional_operations"] = [
                    {"op": c["op"], "send_ms": c["send_ms"], "received_ms": c["back_ms"],
                     "status": c["status"], "solve_ns": (c["body"].get("periphery") or {}).get("solve_wall_ns"),
                     "render": c["body"].get("visual_before"), "contact": c["body"].get("contact_incremental"),
                     "wire_tx_bytes": c["wire_tx_bytes"], "wire_rx_bytes": c["wire_rx_bytes"]}
                    for c in detail["calls"] if c["op"] in {"measure_periphery", "preview_periphery"}]
                detail["cost"] = cost
                result["detail"] = detail
        except prior.EXCEPTIONS:
            result["audit_failure"] = traceback.format_exc()
        outcomes.append(result)
    put(leaf / "AUDIT.json", {"batch": pin(batch), "slots": outcomes, "analysis_ns": now() - started})


def main():
    cli = argparse.ArgumentParser(__doc__)
    cli.add_argument("mode", choices=("qualify", "formal", "audit"))
    cli.add_argument("--generation", required=True)
    cli.add_argument("--grade", metavar="CASE=QUALITY.json", action="append", default=[])
    cli.add_argument("--qualification", type=Path)
    cli.add_argument("--batch", type=Path)
    args = cli.parse_args()
    if args.mode == "qualify":
        grades = {}
        for item in args.grade:
            name, sep, path = item.partition("=")
            need(sep and path and name in CASES and name not in grades, "Invalid or duplicate engineering grade")
            grades[name] = Path(path)
        qualify(args.generation, grades)
    elif args.mode == "formal":
        need(args.qualification is not None, "Formal launch needs the real zero-model qualification")
        formal(args.generation, args.qualification)
    else:
        need(args.batch is not None, "Audit needs the actual formal batch receipt")
        audit(args.batch, args.generation)


if __name__ == "__main__":
    main()
