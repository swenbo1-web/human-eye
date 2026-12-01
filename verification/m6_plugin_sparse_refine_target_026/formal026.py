"""Use the ordinary Codex App and product stdio for the frozen 026 model slots."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import traceback

import run026 as run
import audit023
import audit025
import turns020

SERVICE, OLD = run.SERVICE, run.OLD
need, read, put, pin, checked, now = run.need, run.read, run.put, run.pin, run.checked, run.now
ORDER = (("s01", "edit_primary"), ("s02", "stop"), ("s03", "edit_independent"))
OPERATIONS = ("measure_sparse", "preview", "view_preview", "review", "revert", "commit", "verify_delivery")
PROMPTS = {
    "edit_primary": (
        "请看看圈定的眼下皮肤。我给了少数造型目标，想让这片皮肤朝外向目标靠近，保住下睑缘和对侧眼。"
        "先查目标是否能约束这一笔，再决定要不要试。实际对照正面、斜侧和整脸的修前与当前图，"
        "看得清什么、还差多少、保护是否通过，都请说清楚。觉得值得保留就另存可编辑稿并核实重新打开，"
        "不合适就撤回；证据不足也可以停。目标只代表想要的造型。"
    ),
    "stop": (
        "请看看圈定的眼下皮肤。我想朝外轻提这片皮肤并保住下睑缘和对侧眼，但目前没有给出明确的目标位置。"
        "请先确认现有资料够不够指导这一笔。有依据才试，证据不足就停在原样，告诉我还缺什么。"
        "请只根据当前场景和我实际给出的资料判断。"
    ),
}


def load_plan(path):
    plan = read(path)
    need(plan["contract"] == run.CONTRACT, "Frozen contract changed")
    need(plan["model"] == SERVICE.SETUP.MODEL and plan["effort"] == SERVICE.SETUP.EFFORT
         and plan["session_seconds"] == SERVICE.SETUP.DURATION_NS // 1_000_000_000
         and plan["tool_cap"] == SERVICE.SETUP.CAP, "Frozen model or budget changed")
    rows = plan["formal"]
    need(2 <= len(rows) <= 3 and tuple((r["id"], r["role"]) for r in rows) == ORDER[:len(rows)],
         "Only the fixed 026 slot order may run")
    use = []
    for spec in rows:
        public = read(checked(spec["public"]))
        need("measurement" not in public, "Formal sparse slot received a complete reference")
        case = run.arm(public, "repair_sparse")
        bank = case["sparse_targets"]
        bank = bank if "guides" in bank else read(checked(bank))
        labels = [row["target_id"] for row in bank["guides"]]
        if spec["role"] == "stop":
            need(not labels and not spec.get("target_id"), "The fixed stop case must have no target")
            case.pop("target_id", None)
        else:
            target = spec.get("target_id", "guide")
            need(labels == [target], "An edit case has one named guide and no hidden alternatives")
            case["target_id"] = target
        case.update(id=spec["id"], case=public["id"], role=spec["role"], arm=spec["id"],
                    session=run.SESSION, prompt=PROMPTS.get(spec["role"], PROMPTS["edit_primary"]))
        # Authorized reductions use the original state, never compound the same stroke.
        case["limits"] = {"strengths": ["subtle", "light", "moderate"], "attempts": 2}
        for name in ("asset", "registration", "visual"):
            checked(case[name])
        use.append(case)
    need(use[0]["asset"] == use[1]["asset"] and use[0]["registration"] == use[1]["registration"]
         and use[0]["visual"] == use[1]["visual"], "Stop case lost the identical approved pose and source")
    if len(use) == 3:
        need(use[2]["case"] != use[0]["case"] and use[2]["asset"]["sha256"] != use[0]["asset"]["sha256"],
             "Independent edit requires a different archived asset")
    return use


def configuration(leaf, work, owner, row, source, unused):
    registration = read(checked(row["registration"]))
    run.REPAIR.prepare_owner(owner, leaf, registration["object_name"])
    cfg = run.configure(leaf, owner, row, source, configuration.support)
    wire = leaf / "service_wire"
    wire.mkdir()
    ledger = SERVICE.SETUP.new(leaf / "BUDGET.sqlite", row["id"], SERVICE.SETUP.CAP)
    route = leaf / "SERVICE_WIRE.json"
    put(route, {"server": SERVICE.SERVER, "root": str(wire), "ledger": str(ledger), "cwd": str(run.SOURCE),
                "downstream": [str(SERVICE.PYTHON), "-B", "-X", "utf8", "-m", "human_eye_plugin.production_server",
                               "--config", str(cfg)],
                "environment": {key: "1" for key in
                    ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}})
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": {SERVICE.SERVER: SERVICE.PREVIOUS.command(work, route, (SERVICE.TOOL,))},
                  "ordinary": source, "scope": str(owner.workspace), "config": pin(cfg)})
    with run.REPAIR.r1.client(leaf / "initial_ordinary", cfg, source["identity"]) as rpc:
        put(leaf / "PRODUCTION_TOOL_LIST.json", rpc.rpc("tools/list", {}))
        scoped = OLD.scope(rpc, row, registration)
    put(leaf / "REGISTERED_SCOPE.json", scoped)
    return binding, ledger


def prepare(rows, source):
    gui, support, app_spec = SERVICE.app_setup([row["asset"] for row in rows], source, raw=True)
    configuration.support = support
    SERVICE.APP.configure = configuration
    SERVICE.APP.run = send_turn
    return gui, support, app_spec


def send_turn(app, thread, folder, number, prompt, deadline, allowed):
    bound = read(folder / "REGISTERED_SCOPE.json")["bound"]
    config = read(checked(read(folder / "LAUNCH_BINDING.json")["config"]))
    guides = config["local_refine"]["sparse_targets"]["guides"]
    prompt += f"\n\n当前会话 {run.SESSION}，圈定范围 {bound['scope_ref']}。"
    if guides:
        guide, = guides
        prompt += "已登记的造型目标叫「" + guide["target_id"] + "」。"
    return turns020.run(app, thread, folder, number, prompt, deadline, allowed)


def product_pin(source):
    return {"commit": source["commit"], "source_sha256": source["identity"]["source_sha256"]}


def probes(leaf, row):
    args = {"op": "measure_sparse", "session_id": run.SESSION,
            "scope_ref": read(leaf / "REGISTERED_SCOPE.json")["bound"]["scope_ref"]}
    if "target_id" in row:
        args["target_id"] = row["target_id"]
    yield {"server": SERVICE.SERVER, "tool": SERVICE.TOOL, "args": args}


def catalog(leaf, receipt):
    visible = read(checked(receipt["opened"]["catalog"]))
    ordinary = read(leaf / "PRODUCTION_TOOL_LIST.json")["tools"]
    exact = {x["name"]: x for x in ordinary}
    actual = visible[SERVICE.SERVER][SERVICE.TOOL]
    need(set(visible) == {SERVICE.SERVER} and set(visible[SERVICE.SERVER]) == {SERVICE.TOOL}
         and SERVICE.TOOL in exact and all(actual.get(key) == exact[SERVICE.TOOL][key]
                  for key in ("name", "description", "inputSchema")), "Actual App catalog differs from ordinary stdio")
    schema = actual["inputSchema"]["properties"]
    need("measure_sparse" in schema["op"]["enum"] and "repair_sparse" in schema["edit"]["enum"]
         and "target_id" in schema, "Active sparse schema was not visible")
    return receipt["opened"]["catalog"]


def qualify_case(leaf, row, receipt):
    need(receipt["status"] == "pass" and receipt["observed_turn_submissions"] == 0
         and not SERVICE.unusable(receipt), "Actual client probe failed or resource custody is unknown")
    actual_catalog = catalog(leaf, receipt)
    action, = [read(checked(call)) for call in receipt["calls"]]
    clock = read(checked(receipt["budget"]))
    downstream, = audit023.responses(leaf, clock, receipt["app_close"])
    need(action["reply"] == downstream["provider_reply"] and action["arguments"] == downstream["args"]
         and not action["reply"].get("isError"), "Probe response differed between live client and product line")
    body = OLD.body(action["reply"])
    bound = read(leaf / "REGISTERED_SCOPE.json")["bound"]
    evidence = body["target_evidence"]
    need(body["scope_ref"] == bound["scope_ref"] and body["preview_ref"] is None
         and body["evaluated_geometry_sha256"] == body["base_geometry_sha256"] == bound["base_geometry_sha256"]
         and body["wrote_shape_key"] is False and not list((leaf / "delivery").glob("*.blend")),
         "Probe was not an original-state read")
    if row["role"] == "stop":
        need(body["status"] == "insufficient_evidence" and evidence["reason"] == "sparse_target_required",
             "No-target probe did not decline")
    else:
        need(body["status"] == "measured" and evidence["status"] == "qualified"
             and evidence["target_id"] == row["target_id"] and 1 <= len(evidence["points"]) <= 3,
             "Actual client did not receive the positive sparse evidence")
    return {"status": "pass", "catalog": actual_catalog, "body": body, "native_reply": downstream["wire_out"],
            "client_wait_ns": action["end_ns"] - action["begin_ns"], "roles": row["role"],
            "wire_tx_bytes": downstream["wire_tx_bytes"], "wire_rx_bytes": downstream["wire_rx_bytes"]}


def destination(generation):
    need(re.fullmatch(r"[a-z][a-z0-9_]{2,62}", generation), "Invalid evidence generation name")
    folder = run.ROOT / "runtime" / generation
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def qualify(plan, generation):
    begin = now()
    run.select()
    source = SERVICE.product()
    rows = load_plan(plan)
    controls = rows[:2]
    gui, support, app_spec = prepare(controls, source)
    folder = destination(generation)
    reports = []
    for row in controls:
        leaf = folder / row["id"]
        receipt = SERVICE.app_attempt(leaf, row, app_spec, gui, support, probes(leaf, row))
        try:
            report = qualify_case(leaf, row, receipt)
        except (ValueError, RuntimeError, KeyError, OSError, AssertionError):
            report = {"status": "fail", "error": traceback.format_exc()}
        reports.append({"id": row["id"], "receipt": pin(leaf / "RESULT.json"), **report})
        if SERVICE.unusable(receipt):
            break
    qualified = len(reports) == len(controls) and all(r["status"] == "pass" for r in reports)
    result = {"status": "pass" if qualified else "fail", "plan": pin(plan), "product": product_pin(source),
              "slots": reports, "model_sessions": 0, "paid_api_calls": 0, "wall_ns": now() - begin}
    put(folder / "RESULT.json", result)


def released(plan, release_path, source, rows):
    release = read(release_path)
    wanted = product_pin(source)
    need(release["status"] == "pass" and release["plan"] == pin(plan) and release["product"] == wanted,
         "No engineering release for these plan and source bytes")
    artifact = read(checked(release["qualification"]))
    need(artifact["status"] == "pass" and artifact["plan"] == pin(plan) and artifact["product"] == wanted
         and artifact["model_sessions"] == 0
         and tuple(x["id"] for x in artifact["slots"] if x["status"] == "pass") == ("s01", "s02"),
         "No exact ordinary-client qualification for this science plan")
    admitted = release["admitted"]
    ids = [row["id"] for row in rows]
    need(admitted in (ids[:2], ids) and set(release["engineering"]) == set(admitted),
         "Formal admission must explicitly include proven edit and stop cases")
    for ref in release["engineering"].values():
        checked(ref)
    expected = {slot["id"]: slot["catalog"] for slot in artifact["slots"]}
    return release, expected


def stable_delivery(leaf, row, receipt, source):
    if not list((leaf / "delivery").glob("*.blend")):
        return {"status": "no_saved_draft"}
    need(not SERVICE.unusable(receipt), "Cannot qualify a saved draft without original process closure")
    actual = OLD.verify_saved(leaf, row, receipt, source)
    readback = actual["reopen"]["verification"]["readback"]
    bound = read(leaf / "REGISTERED_SCOPE.json")["bound"]
    need(readback["base_geometry_sha256_from_zero_weight"] == bound["base_geometry_sha256"],
         "Independently reopened file did not retain the admitted native shape basis")
    return actual


def formal(plan, release_path, generation):
    started = now()
    run.select()
    source = SERVICE.product()
    rows = load_plan(plan)
    release, catalogs = released(plan, release_path, source, rows)
    folder = destination(generation)
    put(folder / "RELEASE.json", {"plan": pin(plan), "release": pin(release_path), "at_ns": started})
    admitted = set(release["admitted"])
    gui, support, app_spec = prepare([row for row in rows if row["id"] in admitted], source)
    # The existing controller independently audits every turn/start transmit.
    # A second generation cannot replace an already started formal batch.
    with (folder.parent / "FORMAL_CLAIM.json").open("x", encoding="utf-8") as stream:
        json.dump({"plan": pin(plan), "release": pin(release_path),
                   "generation": str(folder), "at_ns": now()}, stream)
    result, blocked = [], False
    for row in rows:
        slot = {key: row[key] for key in ("id", "case", "arm", "role")}
        slot.update(status="unrun_custody" if blocked else "unrun_engineering", observed_turn_submissions=0)
        if row["id"] in admitted and not blocked:
            setup = {**app_spec, "catalogs": catalogs}
            for attempt in (1, 2):
                leaf = folder / (row["id"] if attempt == 1 else row["id"] + "_attempt_002")
                receipt = SERVICE.app_attempt(leaf, row, setup, gui, support)
                slot.setdefault("attempts", []).append(pin(leaf / "RESULT.json"))
                slot.update(status=receipt["status"], receipt=slot["attempts"][-1],
                            observed_turn_submissions=receipt["observed_turn_submissions"])
                blocked = SERVICE.unusable(receipt)
                if blocked or receipt["observed_turn_submissions"] != 0 or any(leaf.glob("turn_*/SUBMISSION_INTENT.json")):
                    break
            if not blocked:
                try:
                    delivery = stable_delivery(leaf, row, receipt, source)
                except (OSError, ValueError, RuntimeError, KeyError, AssertionError):
                    delivery = {"status": "verification_failed", "error": traceback.format_exc()}
                put(leaf / "ACTUAL_DELIVERY.json", delivery)
                slot["delivery"] = pin(leaf / "ACTUAL_DELIVERY.json")
        result.append(slot)
        put(folder / (row["id"] + "_STATUS.json"), slot)
    put(folder / "RESULT.json", {"plan": pin(plan), "release": pin(folder / "RELEASE.json"), "slots": result,
          "custody": "blocked" if blocked else "complete", "model_sessions": sum(
              int(slot["observed_turn_submissions"] == 1) for slot in result),
          "unknown_submissions": sum(slot["observed_turn_submissions"] is None for slot in result),
          "paid_api_calls": 0, "wall_ns": now() - started})


def focus(slot, detail):
    calls = detail["product_calls"]
    observations = [x for x in calls if x["op"] == "measure_sparse" and not x.get("error")]
    attempts = [x for x in calls if x["op"] == "preview"]
    drafts = [x for x in attempts if x.get("status") == "previewed" and not x.get("error")]
    delivery = detail.get("actual_delivery", {})
    verified = delivery.get("status") == "verified"
    report = {"actual_actions": {op: sum(x["op"] == op for x in calls) for op in OPERATIONS},
              "successful_actual_drafts": len(drafts), "first_measure_ms": min(
                  (x["provider_back_ms"] for x in observations if "provider_back_ms" in x), default=None),
              "projection_read_wall_ns": sum(
                  (x.get("body", {}).get("target_evidence") or {}).get("projection_wall_ns", 0)
                  for x in observations),
              "projection_preview_wall_ns": sum(
                  (((x.get("body", {}).get("surface_estimate") or {}).get("evidence")) or {}).get("projection_wall_ns", 0)
                  for x in attempts),
              "solve_wall_ns": sum((x.get("body", {}).get("surface_estimate") or {}).get("solve_wall_ns", 0)
                                    for x in attempts),
              "selected_same_preview": False, "manual_visual_and_decision_grade": "pending"}
    if slot["role"] == "stop":
        report["stop_path_witnessed"] = (any(x["status"] == "insufficient_evidence" for x in observations)
                                          and not drafts and not verified
                                          and delivery.get("status", "no_saved_draft") == "no_saved_draft")
    elif verified:
        reopened = delivery["reopen"]["verification"]["readback"]
        selected = [a for a in drafts if a["body"]["evaluated_geometry_sha256"] == reopened["evaluated_geometry_sha256"]
                    and a["body"]["shape_key_coordinate_sha256"] == reopened["shape_key_coordinate_sha256"]]
        if len(selected) == 1:
            chosen = selected[0]
            report["selected_same_preview"] = True
            report["selected_actual_target"] = chosen["body"]["surface_estimate"]["actual_marked_target_measurement"]
            report["qualified_read_before_selected"] = any(x.get("status") == "measured"
                and x["body"]["target_evidence"]["status"] == "qualified"
                and x["body"]["target_evidence"]["target_id"] == chosen["arguments"].get("target_id")
                and x.get("provider_back_ms", float("inf")) < chosen.get("provider_back_ms", -1) for x in observations)
            report["selected_model_picture_roles"] = sorted({
                role for _, role, _ in delivery["matching_model_images"]})
    return report


def audit(plan, batch, generation):
    started = now()
    run.select()
    rows = {row["id"]: row for row in load_plan(plan)}
    summary = read(batch)
    need(summary["plan"] == pin(plan) and tuple(x["id"] for x in summary["slots"]) == tuple(rows),
         "Formal denominator or plan identity changed")
    SERVICE.role_frames = run.previous.publication
    out = destination(generation)
    results = []
    for slot in summary["slots"]:
        data = None
        if slot.get("receipt"):
            try:
                data = audit025.slot(slot, rows[slot["id"]], out)
                if "product_calls" in data:
                    data["focus"] = focus(slot, data)
            except (OSError, ValueError, RuntimeError, KeyError, AssertionError):
                data = {"status": "audit_failure", "error": traceback.format_exc()}
        results.append({**slot, "audit": data})
    put(out / "VISIBLE_READING.json", [{"id": slot["id"], "role": slot["role"],
         "text": (slot["audit"] or {}).get("decision_stream"),
         "evidence_completed_ms": (slot["audit"] or {}).get("images_first_received_ms"),
         "focus": (slot["audit"] or {}).get("focus")} for slot in results])
    put(out / "AUDIT.json", {"plan": pin(plan), "batch": pin(batch), "slots": results,
         "visible": pin(out / "VISIBLE_READING.json"), "analysis_ns": now() - started,
         "paid_api_calls": 0, "cash_billing_observed": False})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_subparsers(dest="mode", required=True)
    for name in ("qualify", "formal", "audit"):
        args = mode.add_parser(name)
        args.add_argument("plan", type=Path)
        if name != "qualify":
            args.add_argument("artifact", type=Path, help="Pinned engineering release or formal RESULT.json")
        args.add_argument("--generation", required=True)
    options = parser.parse_args()
    if options.mode == "qualify":
        qualify(options.plan, options.generation)
    elif options.mode == "formal":
        formal(options.plan, options.artifact, options.generation)
    else:
        audit(options.plan, options.artifact, options.generation)
