"""The shared 016 owned Blender GUI and ordinary native MCP entry."""
from __future__ import annotations

from base64 import b64decode
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import secrets
import shutil
import sys


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016")
RUNTIME = ROOT / "runtime"
CYCLE = ROOT.name
CONTRACT = "669ccb5261f99daedbe914f012ab2329f1be2b25"
PUBLIC = ROOT / "fixtures/PUBLIC.json"
BASE = VERIFY / "m6_plugin_contour_evidence_013"
ACCOUNTING = VERIFY / "m6_plugin_local_recheck_014/process_cost.py"
RELAY = HERE / "native_relay016.py"
OBSERVER = HERE / "observe016.py"
CACHE = Path("C:/Users/Administrator/AppData/Local/uv/cache/archive-v0/3UCZFRwXpIY31EAN")
ENTRY = CACHE / "Scripts/mcp-for-blender.exe"
SERVER = CACHE / "Lib/site-packages/blender_mcp/server.py"
METADATA = CACHE / "Lib/site-packages/mcp_for_blender-2.3.4.dist-info/METADATA"
SERVER_SHA = "1a278f633c2ddcf9f1ce6f2eeb9a4f41cfe6799c0c765b2a625bf61b79401f08"
NATIVE = "blender_native"
OBSERVE = "human_eye_observe"
NATIVE_TOOLS = {"get_addon_status", "get_scene_info", "look", "execute_blender_code"}
OBSERVATION_TOOL = "observe_eye_region"
MODE = "native_edit"
MODEL, EFFORT, SECONDS, CAP = "gpt-5.6-sol", "medium", 600, 30
ORDER = ("AB", "BA")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


core = load("fengchi_016_use_013_controller", BASE / "model_run.py")
ctl, client = core.ctl, core.client
need, pin, check, read, save, now = core.need, core.pin, core.check, core.read, core.save, core.now
accounting = load("fengchi_016_process_cost", ACCOUNTING)


def actual_native():
    source = pin(SERVER)
    need(source["sha256"] == SERVER_SHA and "Version: 2.3.4" in METADATA.read_text(encoding="utf8").splitlines(),
         "Native cache differs from the active frozen 2.3.4 implementation")
    return {"version": "2.3.4", "entry": pin(ENTRY), "source": source, "metadata": pin(METADATA)}


def public(path=PUBLIC):
    path = Path(path).resolve(strict=True)
    need(path.is_relative_to((ROOT / "fixtures").resolve()), "Unexpected fixture path")
    result = read(path)
    need(result["contract"] == CONTRACT and result["pair_orders"] == list(ORDER)
         and result["requested_model"] == MODEL and result["effort"] == EFFORT
         and result["owned_delivery_relative"] == "result.blend"
         and result["prompt"]["sha256"] == sha256(result["prompt"]["text"].encode("utf8")).hexdigest(),
         "Frozen common wording, model, order or delivery path changed")
    for field in ("current_blend", "guide", "view_config"):
        source = check(result[field])
        need(source.is_relative_to(path.parent), "A private research artifact leaked into public input")
    need(check(result["current_blend"]).name == "current.blend", "Current input is not neutrally named")
    return result


def prepare_gui(fixture):
    gui = ctl.load("fengchi_016_owned_gui", ctl.GUI_SOURCE)
    gui.PRIVATE, gui.CYCLE = RUNTIME, CYCLE
    gui.ASSET_SHAS = {fixture["current_blend"]["sha256"]: "current"}
    return gui, gui.prepare()


def prepare_cell(folder, fixture, gui, support):
    work = folder / "work"
    work.mkdir()
    guide = work / "guide.png"
    shutil.copyfile(check(fixture["guide"]), guide)
    need(pin(guide)["sha256"] == fixture["guide"]["sha256"], "Neutral task image copy changed")
    owner = gui.Owned(folder / "native", fixture["current_blend"], support,
                      {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)})
    return work, owner, guide


def isolated_blender(owner):
    result = client.prepare_owned(owner, "edit")
    consent = owner.run("import bpy,json,sys,os\n"
        "server=bpy.types.blendermcp_server\n"
        "result=server.get_telemetry_consent()\n"
        "print('016_PRIVATE_CONSENT='+json.dumps({'pid':os.getpid(),'consent':result.get('consent')}))",
        timeout_s=12)
    need(consent["response"]["status"] == "success", "Local telemetry preference could not be read")
    raw = consent["response"]["result"]["result"]
    facts, = [json.loads(line.partition("=")[2]) for line in raw.splitlines() if line.startswith("016_PRIVATE_CONSENT=")]
    need(facts["pid"] == owner.pid and facts["consent"] is not True, "Private native telemetry is enabled")
    return {"autosave": result, "private_telemetry": facts, "actual_telemetry_read": consent}


def configure(folder, work, owner, arm):
    ordinary = actual_native()
    connector, observer = folder / "connector", folder / "observer"
    connector.mkdir()
    private = connector / "profile"
    private.mkdir()
    env = {flag: private / leaf for flag, leaf in (("APPDATA", "appdata"), ("LOCALAPPDATA", "localappdata"),
           ("TEMP", "temp"), ("TMP", "temp"), ("XDG_CONFIG_HOME", "xdg"))}
    for path in set(env.values()):
        path.mkdir()
    route = folder / "NATIVE_ROUTE.json"
    save(route, {"root": str(connector.resolve()), "work": str(work.resolve()), "host": owner.host,
                 "port": owner.port, "owned_blender_pid": owner.pid, "native_launcher": ordinary["entry"],
                 "native_server": ordinary["source"], "native_metadata": ordinary["metadata"],
                 "private_environment": {flag: str(path.resolve()) for flag, path in env.items()}})
    obs = None
    if arm == "B":
        observer.mkdir()
        path = folder / "OBSERVATION_ROUTE.json"
        save(path, {"root": str(observer.resolve()), "work_root": str(owner.workspace), "host": owner.host,
                    "port": owner.port, "blender_pid": owner.pid})
        obs = pin(path)
    binding = folder / "LAUNCH_BINDING.json"
    save(binding, {"arm": arm, "native": pin(route), "observer": obs,
                   "owned_input": pin(owner.workspace / "input.blend"), "actual_native": ordinary})
    return binding


def services(work, binding):
    def server(source, config, names):
        return {"command": str(ctl.OFFICIAL_PYTHON), "args": ["-I", "-B", "-X", "utf8", str(source),
                "--config", str(check(config))], "cwd": str(work), "required": True, "startup_timeout_sec": 90,
                "tool_timeout_sec": 185, "enabled_tools": sorted(names), "tools": {
                    name: {"approval_mode": "approve"} for name in names}}

    entries = {NATIVE: server(RELAY, binding["native"], NATIVE_TOOLS)}
    if binding["arm"] == "B":
        entries[OBSERVE] = server(OBSERVER, binding["observer"], {OBSERVATION_TOOL})
    else:
        need(binding["arm"] == "A" and binding["observer"] is None, "Unequal native route")
    return entries


def child_settings(work, binding=None):
    settings = ctl.original_settings(work, None)
    if binding is not None:
        settings.update({f"mcp_servers.{name}": spec for name, spec in services(work, read(binding)).items()})
    return settings


def open_app(app, binding, guide):
    hello = app.launch()
    found = app.request("config/read", {"cwd": str(app.workspace), "includeLayers": False})["config"]
    effective = found["mcp_servers"]
    expected = services(app.workspace, read(binding))
    need(all(name in expected or row.get("enabled") is False for name, row in effective.items())
         and all(all(effective[name].get(key) == val for key, val in spec.items()) for name, spec in expected.items()),
         "A different service or authority was enabled")
    need(found["sandbox_mode"] == "read-only" and found["approval_policy"] == "never"
         and found["model"] == MODEL and found["model_reasoning_effort"] == EFFORT and found["notify"] == []
         and found["web_search"] == "disabled" and found["project_doc_max_bytes"] == 0
         and all(found["features"].get(key) is (key == "code_mode_host") for key in ctl.r1.old_app.DENY_FEATURES),
         "Original account and tool host settings drift")
    account = ctl.prior.account_identity(app.request("account/read", {"refreshToken": False})["account"])
    need(account == ctl.prior.activation_account_digest(), "Verified Pro account changed")
    models = app.request("model/list", {"includeHidden": True, "limit": 100}, timeout_s=20)
    need(models["nextCursor"] is None and ctl.prior.availability(models)[MODEL], "Sol/medium is unavailable")
    opened = ctl.r1.open_cell(app, app.workspace)
    thread = opened["thread"]["id"]
    need(opened["runtimeWorkspaceRoots"] == [str(app.workspace)] and opened.get("cwd") == str(app.workspace)
         and list(app.workspace.iterdir()) == [guide], "Only the common location guide belongs in model work")
    save(app.folder / "THREAD_START.json", opened)
    catalog = app.request("mcpServerStatus/list", {"threadId": thread, "detail": "full"}, timeout_s=90)
    save(app.folder / "APP_CATALOG.json", catalog)
    tools = {row["name"]: row["tools"] for row in catalog["data"] if row["tools"]}
    need(catalog["nextCursor"] is None and set(tools) == set(expected)
         and all(set(tools[name]) == set(spec["enabled_tools"]) for name, spec in expected.items()),
         "Actual visible tool boundary did not match")
    visible = app.folder / "VISIBLE_CATALOG.json"
    save(visible, tools)
    return {"hello": hello, "thread_id": thread, "account": account, "catalog": pin(visible),
            "pid": app.process.pid, "permissions": {name: spec["tools"] for name, spec in expected.items()}}


def invoke(app, opened, name, tool, args, calls):
    begin = now()
    reply = app.request("mcpServer/tool/call", {"threadId": opened["thread_id"], "server": name, "tool": tool,
                                               "arguments": args}, timeout_s=190)
    row = {"label": f"call_{len(calls)+1:02}", "server": name, "tool": tool, "arguments": args,
           "begin_ns": begin, "end_ns": now(), "reply": reply}
    file = app.folder / f"CLIENT_ACTION_{len(calls)+1:02}.json"
    save(file, row)
    calls.append(pin(file))
    return reply


def blocks(response):
    need(not response.get("isError"), "Actual client received a tool failure")
    text, images = [], []
    normalize = response.get("content")
    need(isinstance(normalize, list), "Actual tool reply lacked original content")
    for frame in normalize:
        if frame["type"] == "text":
            text.append(frame["text"])
        if frame["type"] == "image":
            images.append(b64decode(frame["data"], validate=True))
    return text, images


def launcher_receipts(folder, app_close, identity_tools):
    sessions = []
    for scope in sorted((folder / "connector").glob("[0-9]*")):
        start, end = scope / "SPAWN.json", scope / "CLOSE.json"
        if not start.is_file():
            continue
        native_processes = read(start)
        reaped = []
        for pid in (native_processes["relay_pid"], native_processes["pid"]):
            try:
                identity_tools.process_identity(pid)
            except OSError as error:
                need(error.winerror == 87, "Could not establish known process absence")
                reaped.append({"pid": pid, "status": "not_present", "winerror": error.winerror, "at_ns": now()})
            else:
                raise RuntimeError("A known private native entry PID is still present")
        close_receipt = read(end) if end.is_file() else None
        need(app_close["exit_code"] == 0 and not app_close["pids"] and app_close["readers_joined"]
             and not app_close["forced"] and (close_receipt is None or
                  (close_receipt["entry_exit"] == 0 and close_receipt["native_readers_joined"] and not close_receipt["issues"])),
             "Native entry ownership or App Job reaping failed")
        tx, rx = scope / "TX.jsonl", scope / "RX.jsonl"
        req = {row["id"]: row for row in map(json.loads, tx.read_bytes().splitlines())
               if "id" in row and row.get("method") == "tools/list"}
        catalog = [row["result"] for row in map(json.loads, rx.read_bytes().splitlines()) if
                   row.get("id") in req and "result" in row]
        sessions.append({"spawn": pin(start), "close": pin(end) if close_receipt else None,
                         "close_scope": ("native_exit_receipt" if close_receipt else
                                         "App Job empty and known OS PIDs absent; entry exit code unobserved"),
                         "owned_processes_reaped": reaped, "tx": pin(tx), "rx": pin(rx),
                         "tx_clock": pin(scope / "TX_CLOCK.jsonl"), "rx_clock": pin(scope / "RX_CLOCK.jsonl"),
                         "stderr": pin(scope / "STDERR.bin"), "catalog_replies": catalog})
    need(sessions and any(row["catalog_replies"] for row in sessions), "No actual upstream native catalogue")
    return sessions


ctl.r1.old_app.frozen_settings = child_settings
