"""Check Codex's thread-bound tool catalog and a native read with zero model turns."""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import secrets
import traceback

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EDGE-012")
RUNTIME = RAW / "runtime"
CYCLE = RAW.name
OLD = HERE.parent / "m6_plugin_reference_contour_011"
SOURCE = OLD / "pro_run.py"
BROKER = HERE / "broker.py"
OLD_RAW = RAW.parent / "M6-PLUGIN-REFERENCE-CONTOUR-011"
SUCCESS_010 = RAW.parent / "M6-PLUGIN-NEAREST-REPEATED-NAME-010"
PUBLISHED = OLD_RAW / "fixtures/gen_002/published/PUBLIC.json"
PUBLIC_SHA = "d72f8e5838aad6e7a6c96edd253a01020937322ea405521eaab8777d83c77508"
NORMAL = "ccfbf"

spec = importlib.util.spec_from_file_location("contour_011_preflight_app", SOURCE)
ctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ctl)
need, now, pin, read, check = ctl.need, ctl.now, ctl.pin, ctl.read, ctl.check


def save(path, value):
    ctl.save(path, value)
    return pin(path)


def fixture():
    need(pin(PUBLISHED)["sha256"] == PUBLIC_SHA, "Blinded preflight source manifest changed")
    data = read(PUBLISHED)
    asset, = [box["blend"] for box in data["slots"] if box["id"] == NORMAL]
    check(asset)
    check(data["reference"])
    return {"asset": asset, "reference": data["reference"], "camera": data["camera"]}


def client_settings(work, link=None):
    settings = ctl.original_settings(work, None)
    if link is not None:
        config = read(link)
        payload = ctl.service_command(work, config)
        payload["args"] = ["-I", "-B", "-X", "utf8", str(BROKER), "--config", config["config"]]
        settings["mcp_servers.current_scene"] = payload
    return settings


ctl.r1.old_app.frozen_settings = client_settings


def open_app(app, link, arm, *, do_read):
    folder = app.folder
    hello = app.launch()
    config = app.request("config/read", {"cwd": str(app.workspace), "includeLayers": False})["config"]
    expect = client_settings(app.workspace, link)["mcp_servers.current_scene"]
    actual = config["mcp_servers"]["current_scene"]
    need(all(actual.get(key) == val for key, val in expect.items()), "Effective MCP launcher or tool authority changed")
    need(config["sandbox_mode"] == "read-only" and config["approval_policy"] == "never"
         and config["model"] == ctl.MODEL and config["model_reasoning_effort"] == ctl.EFFORT
         and config["project_doc_max_bytes"] == 0 and config["notify"] == [] and config["web_search"] == "disabled"
         and all(name == "current_scene" or row.get("enabled") is False for name, row in config["mcp_servers"].items())
         and all(config["features"].get(key) is (key == "code_mode_host") for key in ctl.r1.old_app.DENY_FEATURES),
         "Original permission boundary changed")
    account = ctl.prior.account_identity(app.request("account/read", {"refreshToken": False})["account"])
    need(account == ctl.prior.activation_account_digest(), "Original verified Pro account changed")
    directory = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
    need(ctl.prior.availability(directory)[ctl.MODEL] and directory["nextCursor"] is None, "Sol medium unavailable")
    opened = ctl.r1.open_cell(app, app.workspace)
    thread = opened["thread"]["id"]
    need(opened["runtimeWorkspaceRoots"] == [str(app.workspace)] and opened.get("cwd") == str(app.workspace)
         and not list(app.workspace.iterdir()), "Child workspace is not isolated and empty")
    save(folder / "THREAD_START.json", opened)
    full = app.request("mcpServerStatus/list", {"threadId": thread, "detail": "full"}, timeout_s=90)
    save(folder / "APP_CATALOG.json", full)
    need(full["nextCursor"] is None, "Expected single complete MCP catalog page")
    visible, = [row for row in full["data"] if row["name"] == "current_scene"]
    tools = visible["tools"]
    expected_resource = {"uri": "reference://registered/front", "name": "Full character reference", "mimeType": "image/png"}
    resources = visible["resources"]
    reason = None
    if not (set(tools) == ctl.ALLOWED[arm] and len(resources) == 1
            and all(resources[0].get(key) == val for key, val in expected_resource.items())
            and all(not row["resourceTemplates"]
                    and (row["name"] == "current_scene" or (not row["tools"] and not row["resources"]))
                    for row in full["data"])):
        reason = "thread_catalog_did_not_match_expected"
    stamp = None
    if do_read and not reason:
        began = now()
        call = app.request("mcpServer/tool/call", {"threadId": thread, "server": "current_scene", "tool": "blender_scene",
                                                 "arguments": {"image": False}}, timeout_s=80)
        stamp = save(folder / "CLIENT_READ.json", {"began_ns": began, "end_ns": now(), "reply": call})
    return {"hello": hello, "thread": thread, "account": account, "visible_tools": tools,
            "visible_resources": resources, "catalog_problem": reason, "client_read": stamp}


def one_wire(root):
    wire = root / "WIRE.jsonl"
    if not wire.is_file():
        return []
    inbound, outbound = (root / "MCP_IN.bin").read_bytes(), (root / "MCP_OUT.bin").read_bytes()
    rows = []
    for line in wire.read_bytes().splitlines():
        note = json.loads(line)
        i, ir, o, ors = (note[k] for k in ("input_offset", "input_bytes", "output_offset", "output_bytes"))
        req = json.loads(inbound[i:i+ir])
        reply = json.loads(outbound[o:o+ors]) if ors else {}
        row = {"method": req.get("method"), "id": req.get("id"), "reply_bytes": ors}
        if req.get("method") in ("initialize", "tools/list", "resources/list"):
            row.update(request=req.get("params"), response=reply.get("result"), error=reply.get("error"))
        rows.append(row)
    return rows


def wire_summary(root):
    instances = sorted((root / "instances").glob("*"))
    return [{"instance": str(p.relative_to(root)), "wire": one_wire(p),
             "instance_pin": pin(p/"INSTANCE.json") if (p/"INSTANCE.json").is_file() else None,
             "close_pin": pin(p/"STDIO_CLOSED.json") if (p/"STDIO_CLOSED.json").is_file() else None}
            for p in instances or [root]]


def business_root(root):
    lease = read(root / "BUSINESS_OWNER.json")
    actual = (root / lease["relative_instance"]).resolve(strict=True)
    need(actual.is_relative_to((root / "instances").resolve(strict=True)) and
         read(actual / "INSTANCE.json")["pid"] == lease["pid"], "Business connection lease mismatch")
    return actual


def once(folder, chosen, gui, support, arm, profile, *, do_read):
    folder.mkdir()
    work = folder / "work"
    work.mkdir()
    root = folder / "server"
    root.mkdir()
    app = owner = observed = None
    start = now()
    result = {"arm": arm, "profile": profile, "status": "fail", "began_ns": start}
    try:
        owner = gui.Owned(folder / "native", chosen["asset"], support,
                          {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)})
        owned_pin = pin(owner.workspace / "input.blend")
        config = root / "CONFIG.json"
        save(config, {"root": str(root.resolve()), "public_reference": chosen["reference"], "camera": chosen["camera"],
                      "host": owner.host, "port": owner.port, "input_blend": owned_pin,
                      "arm": arm, "tool_cap": 18, "profile": profile})
        link = folder / "LAUNCH_BINDING.json"
        save(link, {"arm": arm, "config": str(config.resolve())})
        app = ctl.r1.App(folder, work.resolve(), link)
        observed = open_app(app, link, arm, do_read=do_read)
        result["opened"] = observed
        result["owned_input"] = owned_pin
        if observed["client_read"]:
            reply = read(check(observed["client_read"]))["reply"]
            need(not reply.get("isError") and len(reply["content"]) == 1 and reply["content"][0]["type"] == "text",
                 "Real client call did not return a single native read")
            active = business_root(root)
            call = active / "business/001"
            request = read(call / "MCP_REQUEST.json")
            meta = read(call / "MCP_REPLY_META.json")
            native = read(call / "inventory/BLENDER_RESULT.json")
            native_tx = read(call / "inventory/NATIVE_TX.bin")
            native_rx = read(call / "inventory/NATIVE_RX.bin")
            need(request["params"]["name"] == "blender_scene" and request["params"]["arguments"] == {"image": False}
                 and not meta["is_error"] and meta["result"] == json.loads(reply["content"][0]["text"])
                 and native["owned_blender_pid"] == owner.pid and native["scene_objects"] > 0
                 and native["current_meshes"] and native["camera"]["camera_world"] == chosen["camera"]["matrix_world"]
                 and [native["camera"]["width"], native["camera"]["height"]] == chosen["camera"]["resolution"]
                 and native_tx["type"] == "execute_code" and native_rx["status"] == "success",
                 "App broker response and owned native geometry did not match")
            result["live_read"] = {"request": pin(call / "MCP_REQUEST.json"),
                                   "response": pin(call / "MCP_REPLY_META.json"),
                                   "native": pin(call / "inventory/BLENDER_RESULT.json"),
                                   "native_tx": pin(call / "inventory/NATIVE_TX.bin"),
                                   "native_rx": pin(call / "inventory/NATIVE_RX.bin"),
                                   "business_owner": pin(root / "BUSINESS_OWNER.json"),
                                   "native_pid": owner.pid, "native_target_count": len(native["current_meshes"])}
            result["status"] = "pass"
        elif not observed["catalog_problem"] and not do_read:
            result["status"] = "catalog_only"
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        if app is not None:
            try:
                exit = result["app_close"] = app.close()
                need(not exit["forced"] and not exit["pids"] and exit["exit_code"] == 0 and exit["readers_joined"],
                     "Owned app and MCP descendants did not close")
            except Exception:
                result.update(status="fail", app_cleanup_failure=traceback.format_exc())
        if owner is not None:
            try:
                terminal = result["gui_close"] = owner.close()
                need(terminal["process_reaped"] and not terminal["released_port"]["any_listener"],
                     "Owned Blender and port did not close")
            except Exception:
                result.update(status="fail", gui_cleanup_failure=traceback.format_exc())
        try:
            result["wire_summary"] = wire_summary(root)
            result["model_submissions"] = len(ctl.prior.observed_transmit(folder))
            need(result["model_submissions"] == 0, "Readiness must never send a model turn")
            if result["status"] == "pass":
                need(len([f for r in result["wire_summary"] for f in r["wire"] if f["method"] == "tools/call"]) == 1
                     and not list(root.glob("instances/*/DELIVERY.json")) and not list(root.glob("instances/*/COMMITTED.json")),
                     "Owned read did not remain read-only or single invocation")
        except Exception:
            result.update(status="fail", replay_failure=traceback.format_exc())
        result["ended_ns"] = now()
        save(folder / "RESULT.json", result)
        print(arm, profile, result["status"], result.get("failure") or
              (observed or {}).get("catalog_problem") or "", flush=True)
    return result


def old_control():
    root = SUCCESS_010 / "engineering/attempt_001/B02_Obj014/A/service"
    wire = [root / name / leaf for name, leaf in (("001_initialize", "TX.bin"), ("001_initialize", "RX.bin"),
                                                 ("003_catalog", "TX.bin"), ("003_catalog", "RX.bin"))]
    client = SUCCESS_010 / "runtime/preflight_001/A/VISIBLE_CATALOG.json"
    attempt = OLD_RAW / "runtime/preflight_001"
    return {"production_010_direct": [pin(path) for path in wire], "production_010_client": pin(client),
            "initial_011_client_failure": pin(attempt / "RESULT.json"),
            "initial_011_app_raw": [pin(attempt / arm / "app_protocol/RX.jsonl") for arm in "AB"],
            "active_schema": pin(RUNTIME / "app_schema_001/v2/McpServerToolCallParams.ts")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generation", type=str, required=True)
    parser.add_argument("--profile", choices=("echo", "fixed", "isolated"), required=True)
    parser.add_argument("--one-arm-diagnostic", action="store_true")
    args = parser.parse_args()
    if not args.generation.startswith("preflight_") or not args.generation[10:].isdigit():
        raise ValueError("Invalid zero-model generation")
    folder = RUNTIME / args.generation
    folder.mkdir(exist_ok=False, parents=True)
    chosen = fixture()
    gui = ctl.load("contour_012_preflight_gui", ctl.GUI_SOURCE)
    gui.PRIVATE, gui.CYCLE = RUNTIME, CYCLE
    gui.ASSET_SHAS = {chosen["asset"]["sha256"]: "current"}
    support = gui.prepare()
    began = now()
    receipts = []
    for arm in ("A" if args.one_arm_diagnostic else "AB"):
        item = once(folder / arm, chosen, gui, support, arm, args.profile, do_read=not args.one_arm_diagnostic)
        receipts.append(item)
        if item.get("app_cleanup_failure") or item.get("gui_cleanup_failure"):
            break
    opened = {r["arm"]: r["opened"] for r in receipts if r["status"] == "pass"}
    equivalent = set(opened) == {"A", "B"} and all(
        opened["A"]["visible_tools"][key] == opened["B"]["visible_tools"][key] for key in ctl.COMMON
    ) and opened["A"]["visible_resources"] == opened["B"]["visible_resources"]
    result = {"status": "pass" if equivalent else "diagnostic" if args.one_arm_diagnostic else "fail",
              "model_submissions": sum(item.get("model_submissions", 0) for item in receipts),
              "one_confirmed_read_per_arm": equivalent, "same_common_tools": equivalent, "source": chosen,
              "profile": args.profile, "arms": {item["arm"]: pin(folder/item["arm"]/"RESULT.json") for item in receipts},
              "source_references": {"controller": pin(Path(__file__)), "broker": pin(BROKER), "prior_backend": pin(OLD/"native_backend.py"),
                                    "prior_broker": pin(OLD/"native_service.py"), "old_evidence": old_control()},
              "began_ns": began, "ended_ns": now()}
    print(save(folder / "RESULT.json", result), result["status"], flush=True)


if __name__ == "__main__":
    main()
