"""Eight one-shot 013 slots under one frozen editing or observation-only mode."""
from __future__ import annotations

import argparse
import importlib.util
import json
from hashlib import sha256
import os
from pathlib import Path
import re
import secrets
import sys
import traceback

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent
CYCLE = "M6-PLUGIN-CONTOUR-EVIDENCE-013"
CONTRACT = "0c02b877981033f5bda4a079586950abb2d6e2db"
RAW = Path("D:/HumanEye/runs") / CYCLE
RUNTIME = RAW / "runtime"
RECOVERY = RUNTIME / "controller_recovery_001"
AS_RUN, SMOKE = RECOVERY / "AS_RUN.json", RECOVERY / "zero_turn_exact"
PLAN, GATE, FORMAL = RUNTIME / "RECOVERED_PLAN.json", RUNTIME / "RECOVERED_RUN_GATE.json", RUNTIME / "formal_recovery_001"
QUALIFIED = RUNTIME / "QUALIFIED_MODE.json"
PROMPT_FREEZE_SHA = "ccf80c277bc7b648efae4d36c8db439f25c6eb6d063efee547baa0a8f6e708d2"
PUBLIC = RAW.parent / "M6-PLUGIN-CONTOUR-EDGE-012/fixtures/gen_001/publication_002/PUBLIC.json"
PUBLIC_SHA = "1152ea450f5e8a63b62c445116a21bab3e5da7d3f31a977b6e94a0609656dadb"
BROKER, EVIDENCE = HERE / "broker.py", HERE / "model_evidence.py"
CLIENT = HERE / "preflight.py"
PREVIOUS = VERIFY / "m6_plugin_reference_contour_011"
RUN_011 = PREVIOUS / "pro_run.py"
PROMPTS = {
    "edit": "请对照参照图检查肩袖，有局部轮廓偏离就纠正，已经吻合就保留，给出前后证据。",
    "read_only": "请对照参照图检查当前角色的肩袖。指出有没有可见的局部轮廓偏差、在哪一侧、偏向哪里，给出能在当前模型上复查的依据。看不到的部位请说明。",
}
ORDER = ("AB", "BA", "AB", "BA")
READ = frozenset({"blender_reference", "blender_scene", "blender_compute"})
WRITE = frozenset({"blender_apply", "blender_deliver"})
CANDIDATE = "find_reference_contour"
MODELS = {"label": "gpt-5.6-sol", "effort": "medium"}
CAP, SECONDS = 18, 600


def load(name, source):
    spec = importlib.util.spec_from_file_location(name, source)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


client = load("contour_013_frozen_common_client", CLIENT)
ctl = client.ctl
need, pin, read, check, save, now = ctl.need, ctl.pin, ctl.read, ctl.check, ctl.save, ctl.now


def tools_for(mode, arm):
    common = READ | WRITE if mode == "edit" else READ
    return common | {CANDIDATE} if arm == "B" else common


def scope_ref(path, category):
    abs_path = path.resolve(strict=True)
    need(abs_path.is_relative_to((RAW / category).resolve()), "Artifact is outside its 013 category")
    return pin(abs_path)


def schedule():
    need(pin(PUBLIC)["sha256"] == PUBLIC_SHA, "The published 012 holdout changed")
    published = read(PUBLIC)
    need(published["status"] == "ready" and len(published["slots"]) == 4, "Unqualified holdout input count")
    check(published["reference"])
    rows = []
    ids = set()
    for pair, (fixture, order) in enumerate(zip(published["slots"], ORDER, strict=True), 1):
        source_id = fixture["id"]
        asset = check(fixture["blend"])
        need(re.fullmatch(r"v[0-9a-f]{6}", source_id) and source_id not in ids
             and asset.name == "current.blend" and asset.parent.name == source_id
             and asset.is_relative_to(PUBLIC.parent.resolve()), "Unexpected public input identity")
        ids.add(source_id)
        for position, arm in enumerate(order, 1):
            rows.append({"id": f"s{len(rows) + 1:02d}", "pair": pair, "position": position, "fixture_id": source_id,
                         "input_blend": fixture["blend"], "arm": arm})
    return published, rows


def contained_pins(value):
    if isinstance(value, dict):
        if {"path", "sha256", "bytes"} <= set(value):
            yield value
        else:
            for v in value.values():
                yield from contained_pins(v)
    elif isinstance(value, list):
        for v in value:
            yield from contained_pins(v)


def validate_engineering(path):
    ref = scope_ref(path, "runtime")
    need(check(ref) == QUALIFIED.resolve(), "Only the signed 013 mode note may be used")
    document = read(check(ref))
    mode = document.get("mode")
    need(document.get("status") == "pass" and mode in PROMPTS and document.get("public") == pin(PUBLIC),
         "The whole-batch mode or published holdout is unqualified")
    expected = {
        "dev_write": RAW / "engineering/development/write_score/RESULT.json",
        "holdout_write": RAW / "engineering/holdout/write_score/RESULT.json",
        "holdout_read": RAW / "engineering/holdout/read_score/RESULT.json",
    }
    scores = {}
    for role, canonical in expected.items():
        pinned = document.get(role)
        if role == "holdout_write" and pinned is None:
            continue
        need(isinstance(pinned, dict) and check(pinned) == canonical.resolve(),
             "Independent quality bound to an unexpected path")
        scores[role] = read(check(pinned))
    for role, score in scores.items():
        need(check(score["archive"]).is_relative_to(expected[role].parent.parent.resolve()),
             "Independent scorer archived a different engineering stage")
        check(score["truth"])
        for case in score["cases"]:
            check(case["score"])
            check(case["source"])
        if score["status"] == "pass":
            need(score["required"] == score["supplied"] == len(score["cases"]) == 5
                 and all(case["status"] == "pass" for case in score["cases"]),
                 "A passing engineering lane must prove all five fixed cases")
    need(scores["holdout_read"].get("status") == "pass", "Fresh holdout localization is not accepted")
    writes_pass = all(scores.get(role, {}).get("status") == "pass" for role in ("dev_write", "holdout_write"))
    writes_failed = any(scores.get(role, {}).get("status") == "fail" for role in ("dev_write", "holdout_write"))
    need((mode == "edit" and writes_pass) or (mode == "read_only" and writes_failed),
         "Selected mode does not follow the independent write and observation gates")
    return mode, ref, document["readiness"]


def validate_preflight(path, mode):
    ref = scope_ref(path, "runtime")
    data = read(check(ref))
    need(data.get("status") == "pass" and data.get("mode") == mode
         and data.get("model_submissions") == 0 and data.get("broker") == pin(BROKER),
         "Actual zero-turn broker receipt does not qualify this mode")
    catalogs = data["catalogs"]
    need(set(catalogs) == set(data["arms"]) == {"A", "B"}, "Both arms must have received actual replies")
    read_catalogs = {arm: read(check(catalogs[arm])) for arm in "AB"}
    for arm, catalog in read_catalogs.items():
        need(set(catalog) == tools_for(mode, arm), "Thread-bound tools differ from the fixed approval boundary")
        record = read(check(data["arms"][arm]))
        need(record.get("status") == "pass", "Arm qualification not accepted")
    need(all(read_catalogs["A"][key] == read_catalogs["B"][key] for key in tools_for(mode, "A")),
         "Different common tool descriptions")
    unknown = read(check(data["unknown_control"]))
    need(unknown.get("status") == "pass" and unknown.get("model_submissions") == 0,
         "The actual client-side unknown witness did not pass")
    evidence = data["read_only_forced_wire" if mode == "read_only" else "edit_application_verified"]
    need(set(evidence) == {"A", "B"} and all(evidence[arm] for arm in "AB"),
         "Both arms require direct write-denial or apply/save/readback proof")
    need(pin(CLIENT) in data["source_files"], "Effective readiness client changed")
    for source in data["source_files"]:
        check(source)
    return ref, catalogs


def pinned_runtime_sources(extra):
    files = [
        Path(__file__), CLIENT, BROKER, EVIDENCE, HERE / "preflight_evidence.py", HERE / "broker_native.py", HERE / "numeric.py", HERE / "contact013.py",
        HERE / "contour013.py",
        RUN_011, PREVIOUS / "pro_evidence.py", PREVIOUS / "native_service.py",
        PREVIOUS / "native_backend.py", PREVIOUS / "contour_blender.py", PREVIOUS / "run_engineering.py",
        PREVIOUS / "fixture_render.py", PREVIOUS / "blender_job.py", PREVIOUS / "fixture_native.py",
        ctl.APP_SOURCE, ctl.GUI_SOURCE,
        VERIFY / "m6_post032_profile_036/gui_worker.py",
        VERIFY / "m6_bounded_surface_scan_live_028/live_host.py",
        VERIFY / "m6_plugin_contour_edge_012/broker.py",
        VERIFY / "m6_plugin_contour_edge_012/broker_route.py",
        VERIFY / "m6_plugin_contour_edge_012/broker_native.py",
        VERIFY / "m6_plugin_contour_edge_012/qp_worker.py",
        VERIFY / "m6_plugin_contour_edge_012/edge_candidate.py",
        VERIFY / "m6_plugin_contour_edge_012/edge_geometry.py",
        VERIFY / "m6_r3_nearest_answer_002/consumer/app.py",
        VERIFY / "m6_r3_nearest_answer_002_r1/runtime/run.py",
        VERIFY / "m6_orbit_workflow_018/bridge_executor.py",
    ]
    files += extra
    return [pin(p) for p in sorted({p.resolve(strict=True) for p in files})]


def public_prompt_freeze(path, published):
    document = read(check(path))
    need(path["sha256"] == PROMPT_FREEZE_SHA and document["status"] == "frozen"
         and document["holdout"] == pin(PUBLIC) and document["public_fixture"] == pin(PUBLIC)
         and document["reference"] == published["reference"] and document["camera"] == published["camera"]
         and document["slots"] == published["slots"] and document["pair_orders"] == list(ORDER),
         "Frozen prompt/camera/reference provenance changed")
    for mode, key in (("edit", "write"), ("read_only", "read_only")):
        prompt = PROMPTS[mode]
        need(document["prompts"][key] == {"text": prompt, "sha256": sha256(prompt.encode("utf8")).hexdigest()},
             "A task prompt is not the frozen exact wording")


def freeze(qualified, public_freeze, source):
    failed = read(AS_RUN)
    need(failed["status"] == "proven_pre_prompt_static_bootstrap_failure"
         and failed["actual_submissions"] == failed["observed_submissions_intents"] == 0
         and failed["all_8_slots_unconsumed"] and len(failed["reaped"]) == 16,
         "Original generation is not proven entirely pre-prompt")
    for artifact in contained_pins(failed):
        check(artifact)
    mode, engineering, preflight = validate_engineering(qualified)
    readiness, catalogs = validate_preflight(check(preflight), mode)
    published, rows = schedule()
    prompts = scope_ref(public_freeze, "freeze")
    public_prompt_freeze(prompts, published)
    data = {"cycle_id": CYCLE, "contract_commit": CONTRACT, "mode": mode, "engineering": engineering,
            "readiness": readiness, "catalogs": catalogs, "public_fixture": pin(PUBLIC), "public_freeze": prompts,
            "reference": published["reference"], "camera": published["camera"], "slots": rows, "prompt": PROMPTS[mode],
            "model": MODELS["label"], "effort": MODELS["effort"], "tool_cap": CAP, "model_seconds": SECONDS,
            "budget_formal_submissions": 8, "approval_policy": "never", "sandbox": "read-only",
            "tool_approvals": {arm: sorted(tools_for(mode, arm)) for arm in "AB"},
            "cli": pin(ctl.r1.old_app.CLI), "python": pin(ctl.OFFICIAL_PYTHON),
            "desktop_config": pin(Path("D:/hefe/.codex/config.toml")),
            "desktop_hooks": pin(Path("D:/hefe/.codex/hooks.json")),
            "source_files": pinned_runtime_sources(source), "private_reviewer_resources_in_child": False,
            "preprompt_recovery": pin(AS_RUN)}
    first = read(check(failed["plan"]))
    immutable = ("public_fixture", "public_freeze", "engineering", "readiness", "catalogs", "reference", "camera",
                 "mode", "slots", "prompt", "model", "effort", "tool_cap", "model_seconds", "tool_approvals",
                 "budget_formal_submissions", "desktop_config", "desktop_hooks", "cli", "python",
                 "approval_policy", "sandbox")
    need(all(first[key] == data[key] for key in immutable), "Recovery changed a frozen input or permission")
    RUNTIME.mkdir(parents=True, exist_ok=True)
    save(PLAN, data)
    print(pin(PLAN), mode, flush=True)


def verified_plan():
    data = read(PLAN)
    for contract_ref in contained_pins(data):
        check(contract_ref)
    mode, engineering, preflight = validate_engineering(check(data["engineering"]))
    ready, catalogs = validate_preflight(check(preflight), mode)
    public, rows = schedule()
    public_prompt_freeze(data["public_freeze"], public)
    need(data["cycle_id"] == CYCLE and data["contract_commit"] == CONTRACT and data["mode"] == mode
         and data["slots"] == rows and data["prompt"] == PROMPTS[mode] and data["reference"] == public["reference"]
         and data["camera"] == public["camera"] and data["engineering"] == engineering
         and data["readiness"] == ready and data["catalogs"] == catalogs and data["cli"] == pin(ctl.r1.old_app.CLI)
         and data["tool_approvals"] == {arm: sorted(tools_for(mode, arm)) for arm in "AB"}
         and (data["model"], data["effort"], data["tool_cap"], data["model_seconds"],
              data["budget_formal_submissions"]) == (MODELS["label"], MODELS["effort"], CAP, SECONDS, 8),
         "Frozen formal conditions drifted")
    return data


def smoke():
    """One genuine app-server discovery and native read with the corrected bootstrap."""
    plan = verified_plan()
    SMOKE.mkdir(parents=True, exist_ok=False)
    work = (SMOKE / "work").resolve()
    work.mkdir()
    gui, support = prepare_gui(plan)
    scope = client.fixture()
    gui.ASSET_SHAS = {scope["asset"]["sha256"]: "current"}
    owner = app = None
    result = {"status": "fail", "began_ns": now(), "plan": pin(PLAN), "runner": pin(Path(__file__)),
              "mode": plan["mode"], "generation": "recovery_exact_controller_zero_turn"}
    try:
        ctl.r1.old_app.frozen_settings = client.child_settings
        owner = gui.Owned(SMOKE / "native", scope["asset"], support,
                          {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)})
        result["native_mode_guard"] = client.prepare_owned(owner, plan["mode"])
        row = {"arm": "B", "input_blend": scope["asset"]}
        trial = {**plan, "reference": scope["reference"], "camera": scope["camera"]}
        link, asset = configure(SMOKE, owner, trial, row)
        result["launcher"], result["input"] = pin(link), asset
        app = ctl.r1.App(SMOKE, work, link)
        observed = client.open_app(app, link, "B", plan["mode"])
        result["opened"] = observed
        need(read(check(observed["catalog"])) == read(check(plan["catalogs"]["B"])), "Recovered catalog differs")
        reply = app.request("mcpServer/tool/call", {"threadId": observed["thread"], "server": "current_scene",
                                                  "tool": "blender_scene", "arguments": {"image": False}}, timeout_s=60)
        operations = load("recovery_smoke_wire", EVIDENCE)
        business = operations.owned_instance(SMOKE / "server")
        actual = business / "business/001"
        meta = read(actual / "MCP_REPLY_META.json")
        native = read(actual / "inventory/BLENDER_RESULT.json")
        need(not reply.get("isError") and native["owned_blender_pid"] == owner.pid
             and meta["result"] == json.loads(reply["content"][0]["text"]) and not meta["is_error"],
             "Recovered real client and Blender receipt disagree")
        save(SMOKE / "CLIENT_READ.json", reply)
        result["client_read"] = pin(SMOKE / "CLIENT_READ.json")
        result["native_read"] = pin(actual / "inventory/BLENDER_RESULT.json")
        result["status"] = "pass"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        if app is not None:
            try:
                closed = result["app_close"] = app.close()
                need(not closed["forced"] and not closed["pids"] and closed["exit_code"] == 0 and closed["readers_joined"],
                     "Recovered app or its children are still active")
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner is not None:
            try:
                result["gui_close"] = client.close_owned(owner, plan["mode"])
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        sent = len(ctl.prior.observed_transmit(SMOKE))
        result.update(model_submissions=sent, ended_ns=now())
        if sent or (SMOKE / "SUBMISSION_INTENT.json").exists():
            result["status"] = "fail"
        save(SMOKE / "RESULT.json", result)
        print(pin(SMOKE / "RESULT.json"), result["status"], flush=True)
    need(result["status"] == "pass", "Recovery exact zero-turn smoke failed")


def authorize(confirm):
    need(confirm, "Explicit coordinator confirmation is required")
    data = verified_plan()
    zero_turn = read(SMOKE / "RESULT.json")
    need(zero_turn["status"] == "pass" and zero_turn["model_submissions"] == 0
         and zero_turn["plan"] == pin(PLAN) and zero_turn["runner"] == pin(Path(__file__)),
         "The corrected exact-controller smoke has not passed")
    need(not FORMAL.exists(), "Formal slot directory already exists")
    save(GATE, {"status": "pass", "cycle_id": CYCLE, "mode": data["mode"], "plan": pin(PLAN),
                "corrected_launcher_smoke": pin(SMOKE / "RESULT.json"),
                "runner": pin(Path(__file__)), "maximum_new_submissions": 8,
                "isolated_window_confirmed_by_authorizer": True, "at_ns": now()})
    print(pin(GATE), flush=True)


def prepare_gui(plan):
    gui = ctl.load("contour_013_owned_gui", ctl.GUI_SOURCE)
    gui.PRIVATE, gui.CYCLE = RUNTIME, CYCLE
    gui.ASSET_SHAS = {row["input_blend"]["sha256"]: "current" for row in plan["slots"]}
    return gui, gui.prepare()


def configure(folder, owner, plan, row):
    server = folder / "server"
    server.mkdir(exist_ok=False)
    output = server / "CONFIG.json"
    owned = pin(owner.workspace / "input.blend")
    need(owned["sha256"] == row["input_blend"]["sha256"], "Owned asset differs from sealed input")
    save(output, {"root": str(server.resolve()), "public_reference": plan["reference"], "camera": plan["camera"],
                  "host": owner.host, "port": owner.port, "input_blend": owned, "arm": row["arm"],
                  "mode": plan["mode"], "tool_cap": CAP, "profile": "isolated"})
    link = folder / "LAUNCH_BINDING.json"
    save(link, {"mode": plan["mode"], "arm": row["arm"], "config": pin(output)})
    return link, owned


def actual_outbound(folder, prompt, thread):
    seen = ctl.prior.observed_transmit(folder)
    wanted = {"threadId": thread, "model": MODELS["label"], "effort": MODELS["effort"],
              "input": [{"type": "text", "text": prompt, "text_elements": []}]}
    valid = len(seen) <= 1 and (not seen or seen[0]["params"] == wanted)
    return len(seen), valid


def recovered_gui_startup(path, gui, support):
    failure = path / "LAUNCH_FAILURE.json"
    if not failure.is_file() or (path / "STARTUP_CLOSE_FAILURE.json").exists():
        return None
    forced = path / "FORCED_CLOSE.json"
    if not forced.is_file():
        return {"launch_failure": pin(failure), "no_spawned_owned_process": True} if not (path / "SPAWN.json").exists() else None
    terminal = read(forced)
    if terminal.get("only_owned_Popen") is not True or terminal.get("returncode") is None:
        return None
    config = read(path / "CONFIG.json")
    identities = gui._load_identity(support["identity_tools"]["path"])
    listener = identities.port_identity("127.0.0.1", config["port"], terminal["pid"])
    if listener["any_listener"]:
        return None
    return {"launch_failure": pin(failure), "owned_startup_reap": pin(forced), "listener_released": listener}


def attempt(folder, row, plan, gui, support, catalog, client):
    folder.mkdir(parents=True, exist_ok=False)
    work = (folder / "work").resolve()
    work.mkdir()
    result = {"status": "fail", "slot": row["id"], "arm": row["arm"], "pair": row["pair"], "mode": plan["mode"],
              "fixture_id": row["fixture_id"], "input_blend": row["input_blend"], "reference": plan["reference"],
              "model": MODELS["label"], "effort": MODELS["effort"], "began_ns": now()}
    owner = app = turn = None
    stage = "create_owned_gui"
    try:
        owner = gui.Owned(folder / "native", row["input_blend"], support,
                          {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)})
        result.update(gui_ready_ns=now(), owned_blender_pid=owner.pid, owned_blender_port=owner.port)
        stage = "prepare_private_blender_scope"
        result["native_mode_guard"] = client.prepare_owned(owner, plan["mode"])
        stage = "launch_and_confirm_tool_boundary"
        link, owned = configure(folder, owner, plan, row)
        result.update(launcher=pin(link), owned_input=owned)
        app = ctl.r1.App(folder, work, link)
        effective = client.open_app(app, link, row["arm"], plan["mode"])
        need(read(check(effective["catalog"])) == catalog, "Formal thread catalog differs from frozen actual preflight")
        result["opened"] = {**effective, "thread_id": effective["thread"], "pid": app.process.pid}
        result["ready_ns"] = now()
        stage = "one_shot_turn"
        turn = ctl.take_turn(app, result["opened"], row["arm"], folder, plan["prompt"])
        result["turn"] = pin(folder / "turn_1/TURN.json")
        result["status"] = turn["status"]
    except Exception:
        result.update(failure=traceback.format_exc(), failure_stage=stage)
    finally:
        if app is not None:
            try:
                done = result["app_close"] = app.close()
                no_process = app.process is None
                reaped = no_process or app.process.poll() is not None
                need(reaped and not done["pids"] and done["readers_joined"],
                     "Owned app or MCP descendants did not close")
                if not no_process and (done["forced"] or done["exit_code"] != 0):
                    result.update(status="fail", app_abnormal_but_reaped=True)
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner is not None:
            try:
                released = result["gui_close"] = client.close_owned(owner, plan["mode"])
                need(released["process_reaped"] and not released["released_port"]["any_listener"],
                     "Private Blender still owns resources")
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        elif (folder / "native").exists():
            try:
                evidence = recovered_gui_startup(folder / "native", gui, support)
                need(evidence, "Owned constructor did not confirm resource recovery")
                result["known_reaped_startup_failure"] = evidence
            except Exception:
                result["gui_cleanup_failure"] = traceback.format_exc()
        try:
            sent, valid = actual_outbound(folder, plan["prompt"], result.get("opened", {}).get("thread_id"))
            result.update(observed_turn_submissions=sent, submission_intent=(folder / "SUBMISSION_INTENT.json").is_file())
            result["slot_consumed"] = bool(sent) or result["submission_intent"]
            if not valid:
                result.update(status="fail", submission_boundary_failure="Raw app prompt or cardinality drifted")
        except Exception:
            result.update(status="fail", observed_turn_submissions=None, slot_consumed=True,
                          submission_boundary_failure=traceback.format_exc())
        if turn and turn.get("turn_id"):
            try:
                binding = ctl.prior.prior.archive_stream(folder, turn)
                save(folder / "turn_1/STREAM_BINDING.json", binding)
                result["stream"] = pin(folder / "turn_1/STREAM_BINDING.json")
            except Exception:
                result.update(status="fail", trace_archive_failure=traceback.format_exc())
        if plan["mode"] == "read_only":
            own_files = [*folder.glob("server/**/*.blend*"), *folder.glob("native/**/*.blend*")]
            owned = result.get("owned_input", {}).get("path")
            unexpected = [pin(file) for file in own_files if file.is_file() and str(file.resolve()) != owned]
            result["read_only_unexpected_blend_outputs"] = unexpected
            if unexpected:
                result.update(status="fail", submission_boundary_failure="Read-only session produced a Blender file")
        result["end_ns"] = now()
        try:
            operations = load("contour_013_model_evidence", EVIDENCE)
            operations.build(folder, result, turn)
            result["operations"] = pin(folder / "OPERATIONS.json")
        except Exception:
            result.update(status="fail", cost_reconciliation_failure=traceback.format_exc())
        save(folder / "RESULT.json", result)
        print(row["id"], folder.name, result["status"], result["observed_turn_submissions"], flush=True)
    return result


def cleanup_issue(record):
    return any(record.get(key) for key in ("app_cleanup_failure", "gui_cleanup_failure", "submission_boundary_failure"))


def run_slot(plan, row, gui, support, catalog, client):
    folder = FORMAL / row["id"]
    folder.mkdir(exist_ok=True)
    outcome = folder / "RESULT.json"
    if outcome.exists():
        prior = read(outcome)
        for receipt in prior["attempts"]:
            check(receipt)
        return prior
    receipts = []
    for ordinal in (1, 2):
        leaf = folder / f"attempt_{ordinal:03d}"
        path = leaf / "RESULT.json"
        if leaf.exists() and not path.is_file():
            sent = ctl.prior.observed_transmit(leaf)
            result = {"status": "unknown_partial_attempt", "observed_turn_submissions": len(sent),
                      "slot_consumed": bool(sent) or (leaf / "SUBMISSION_INTENT.json").exists(),
                      "halt": "Missing an owned cleanup or submission receipt"}
            result.update(attempts=receipts, **row)
            save(outcome, result)
            return result
        item = read(path) if path.is_file() else attempt(leaf, row, plan, gui, support, catalog, client)
        receipts.append(pin(path))
        if cleanup_issue(item) or item["slot_consumed"] or item["status"] == "pass":
            break
        # Exactly one recoverable retry before a submission intent or app send. Both raw generations stay sealed.
    result = {**row, "status": item["status"], "observed_turn_submissions": item["observed_turn_submissions"],
              "slot_consumed": item["slot_consumed"], "receipt": receipts[-1], "attempts": receipts,
              "halt": "Owned cleanup or submission boundary unresolved" if cleanup_issue(item) else None}
    save(outcome, result)
    return result


def run_formal():
    plan = verified_plan()
    gate = read(GATE)
    need(gate["status"] == "pass" and gate["cycle_id"] == CYCLE and gate["mode"] == plan["mode"]
         and gate["plan"] == pin(PLAN) and gate["runner"] == pin(Path(__file__))
         and gate["isolated_window_confirmed_by_authorizer"] and gate["maximum_new_submissions"] == 8,
         "No exact formal model-launch authorization")
    need(gate["corrected_launcher_smoke"] == pin(SMOKE / "RESULT.json"), "Recovery smoke changed")
    need(not (FORMAL / "RESULT.json").exists(), "Formal result is already sealed")
    FORMAL.mkdir(exist_ok=True)
    # Exclusive lock is not automatically broken after an uncertain interruption.
    with (FORMAL / "CONTROLLER.lock").open("x", encoding="utf8") as lock:
        json.dump({"pid": os.getpid(), "acquired_ns": now()}, lock)
    opening = FORMAL / "OPEN.json"
    if not opening.exists():
        save(opening, {"gate": pin(GATE), "plan": pin(PLAN), "began_ns": now(), "slot_order": [row["id"] for row in plan["slots"]]})
    else:
        need(read(opening)["gate"] == pin(GATE) and read(opening)["plan"] == pin(PLAN), "Partial generation identity changed")
    ctl.r1.old_app.frozen_settings = client.child_settings
    ctl.ALLOWED = {arm: tools_for(plan["mode"], arm) for arm in "AB"}
    catalogs = {arm: read(check(plan["catalogs"][arm])) for arm in "AB"}
    rows = []
    halt = None
    try:
        gui, support = prepare_gui(plan)
        for row in plan["slots"]:
            if halt:
                rows.append({**row, "status": "not_run_after_unresolved_boundary", "observed_turn_submissions": 0})
                continue
            item = run_slot(plan, row, gui, support, catalogs[row["arm"]], client)
            rows.append(item)
            halt = item.get("halt")
    except Exception:
        halt = traceback.format_exc()
    finally:
        emitted = {row["id"] for row in rows}
        for row in plan["slots"]:
            if row["id"] in emitted:
                continue
            used = [leaf for leaf in (FORMAL / row["id"]).glob("attempt_*")
                    if (leaf / "SUBMISSION_INTENT.json").exists() or ctl.prior.observed_transmit(leaf)]
            count = sum(len(ctl.prior.observed_transmit(leaf)) for leaf in used)
            rows.append({**row, "status": "unknown_partial_attempt" if used else "not_run_after_controller_failure",
                         "observed_turn_submissions": count, "slot_consumed": bool(used)})
        result = {"status": "stopped" if halt else "complete", "halt": halt, "gate": pin(GATE), "plan": pin(PLAN),
                  "mode": plan["mode"], "began_ns": read(opening)["began_ns"], "end_ns": now(), "slots": rows,
                  "model_turns_submitted": sum(row["observed_turn_submissions"] or 0 for row in rows),
                  "paid_api_calls": 0}
        for field in ("desktop_config", "desktop_hooks"):
            result[field + "_unchanged"] = pin(plan[field]["path"]) == plan[field]
        save(FORMAL / "RESULT.json", result)
        print(pin(FORMAL / "RESULT.json"), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    seal = sub.add_parser("freeze")
    seal.add_argument("--qualified", type=Path, default=QUALIFIED)
    seal.add_argument("--public-freeze", type=Path, default=RAW / "freeze/PUBLIC.json")
    seal.add_argument("--source", type=Path, action="append", default=[])
    sub.add_parser("smoke")
    permit = sub.add_parser("authorize")
    permit.add_argument("--confirm-model-launch", action="store_true")
    sub.add_parser("formal")
    args = parser.parse_args()
    if args.action == "freeze":
        freeze(args.qualified, args.public_freeze, args.source)
    elif args.action == "smoke":
        smoke()
    elif args.action == "authorize":
        authorize(args.confirm_model_launch)
    else:
        run_formal()


if __name__ == "__main__":
    main()
