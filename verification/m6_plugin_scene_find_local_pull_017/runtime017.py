"""One ordinary host and one pre-forward budget for each isolated 017 slot."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import secrets
import shutil
import sys

from budget import CAP, new

HERE = Path(__file__).resolve().parent
PRIOR_DIR = HERE.parent / "m6_plugin_fengchi_native_refine_016"
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017")
CYCLE = RAW.name
CONTRACT = "ca4ba967818766c4f3db5f59fe365e6b19557f5a"
MODEL = "gpt-5.6-sol"
EFFORT = "medium"
NATIVE = "blender_native"
TOOLS = {"get_addon_status", "get_scene_info", "look", "execute_blender_code"}
SECONDS = 540


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    out = importlib.util.module_from_spec(spec)
    sys.modules[name] = out
    spec.loader.exec_module(out)
    return out


sys.path.insert(0, str(PRIOR_DIR))
old = load("fengchi016_ordinary_host", PRIOR_DIR / "runtime016.py")
ctl = old.ctl
need, now, read, save, pin, check = old.need, old.now, old.read, old.save, old.pin, old.check


def model_gui(lane, scenes):
    gui = ctl.load(f"owned_017_{lane}_gui", ctl.GUI_SOURCE)
    gui.PRIVATE = RAW / lane / "runtime"
    gui.CYCLE = f"{CYCLE}-{lane}"
    gui.ASSET_SHAS = {row["sha256"]: "current" for row in scenes}
    return gui, gui.prepare()


def prepare_cell(folder, asset, gui, support, guide_ref=None):
    folder.mkdir(parents=True, exist_ok=False)
    work = folder / "work"
    work.mkdir()
    guide = None
    if guide_ref:
        guide = work / "guide.png"
        shutil.copyfile(check(guide_ref), guide)
        need(pin(guide)["sha256"] == guide_ref["sha256"], "Common task guide copy changed")
    owner = gui.Owned(folder / "native", asset, support,
                      {"cycle_id": gui.CYCLE, "status": "available", "token": secrets.token_hex(16)})
    owned = pin(owner.workspace / "input.blend")
    need(owned["sha256"] == asset["sha256"], "Copied current asset differs")
    return work, owner, guide, owned


def command(work, config, enabled):
    names = sorted(enabled)
    return {"command": str(ctl.OFFICIAL_PYTHON),
            "args": ["-I", "-B", "-X", "utf8", str(HERE / "budget_relay.py"), "--config", str(config)],
            "cwd": str(work), "required": True, "startup_timeout_sec": 90,
            "tool_timeout_sec": 185, "enabled_tools": names,
            "tools": {name: {"approval_mode": "approve"} for name in names}}


def configure(folder, work, owner, services):
    identity = old.actual_native()
    ledger = new(folder / "BUDGET.sqlite", folder.parent.name, CAP)
    profile = folder / "connector_profile"
    profile.mkdir()
    environment = {"BLENDER_HOST": owner.host, "BLENDER_PORT": str(owner.port),
                   "BLENDER_MCP_DISABLE_TELEMETRY": "1"}
    for key, leaf in (("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata"),
                      ("TEMP", "temp"), ("TMP", "temp"), ("XDG_CONFIG_HOME", "xdg")):
        path = profile / leaf
        path.mkdir(exist_ok=True)
        environment[key] = str(path)
    routes = {}

    def add(name, argv, env, tools):
        root = folder / name
        root.mkdir()
        file = folder / f"{name}.json"
        save(file, {"server": name, "root": str(root), "ledger": str(ledger), "cwd": str(work),
                    "environment": env, "downstream": argv})
        routes[name] = command(work, file, tools)

    add(NATIVE, [str(check(identity["entry"]))], environment, TOOLS)
    for service in services:
        out = folder / (service["name"] + "_native")
        out.mkdir()
        path = folder / f"{service['name']}_NATIVE.json"
        values = {"root": str(out), "host": owner.host, "port": owner.port, "blender_pid": owner.pid}
        values.update({key: str(owner.workspace / "input.blend") if val == "$input" else
                      str(owner.workspace) if val == "$work_root" else
                      str(folder) if val == "$slot_root" else val
                      for key, val in service["fields"].items()})
        save(path, values)
        launcher = check(service["source"])
        add(service["name"], [str(ctl.OFFICIAL_PYTHON), "-I", "-B", "-X", "utf8", str(launcher),
                             "--config", str(path)], {}, service["tools"])
    path = folder / "LAUNCH_BINDING.json"
    save(path, {"routes": routes, "ledger": str(ledger), "ordinary": identity, "scope": str(owner.workspace)})
    return path, ledger


def child_settings(work, binding=None):
    cfg = ctl.original_settings(work, None)
    if binding is not None:
        cfg.update({f"mcp_servers.{name}": body for name, body in read(binding)["routes"].items()})
    return cfg


ctl.r1.old_app.frozen_settings = child_settings


def open_actual(app, binding, guide):
    hello = app.launch()
    found = app.request("config/read", {"cwd": str(app.workspace), "includeLayers": False})["config"]
    proof = read(binding)
    expected = proof["routes"]
    effective = found["mcp_servers"]
    need(all(name in expected or row.get("enabled") is False for name, row in effective.items())
         and all(all(effective[name].get(key) == val for key, val in spec.items()) for name, spec in expected.items()),
         "Different effective native or additive route")
    need(found["sandbox_mode"] == "read-only" and found["approval_policy"] == "never"
         and found["model"] == MODEL and found["model_reasoning_effort"] == EFFORT and found["notify"] == []
         and found["web_search"] == "disabled" and found["project_doc_max_bytes"] == 0
         and all(found["features"].get(key) is (key == "code_mode_host") for key in ctl.r1.old_app.DENY_FEATURES),
         "Unexpected model permissions or settings")
    identity = ctl.prior.account_identity(app.request("account/read", {"refreshToken": False})["account"])
    need(identity == ctl.prior.activation_account_digest(), "Different current Pro identity")
    visible_models = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
    need(visible_models["nextCursor"] is None and ctl.prior.availability(visible_models)[MODEL],
         "Fixed Sol medium not available")
    opened = ctl.r1.open_cell(app, app.workspace)
    thread = opened["thread"]["id"]
    need(opened["runtimeWorkspaceRoots"] == [str(app.workspace)] and opened.get("cwd") == str(app.workspace)
         and set(app.workspace.iterdir()) == ({guide} if guide else set()), "Unexpected model-accessible files")
    save(app.folder / "THREAD_START.json", opened)
    catalog = app.request("mcpServerStatus/list", {"threadId": thread, "detail": "full"}, timeout_s=90)
    save(app.folder / "APP_CATALOG.json", catalog)
    tools = {row["name"]: row["tools"] for row in catalog["data"] if row["tools"]}
    need(catalog["nextCursor"] is None and set(tools) == set(expected)
         and all(set(tools[name]) == set(values["enabled_tools"]) for name, values in expected.items()),
         "Unqualified actual tool catalog")
    file = app.folder / "VISIBLE_CATALOG.json"
    save(file, tools)
    return {"hello": hello, "thread_id": thread, "account": identity, "catalog": pin(file),
            "pid": app.process.pid, "native": proof["ordinary"]}
