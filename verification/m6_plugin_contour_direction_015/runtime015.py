"""The same scoped read-only App Server and Blender route in both 015 arms."""
from __future__ import annotations

from hashlib import sha256
import importlib.util
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent
PRIOR = VERIFY / "m6_plugin_contour_evidence_013"
RECHECK = VERIFY / "m6_plugin_local_recheck_014"
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-DIRECTION-015")
RUNTIME = ROOT / "runtime"
CYCLE = ROOT.name
CONTRACT = "ed10bed3d32d427cf72743d5bd86c544c3d86f54"
PUBLIC = ROOT / "fixtures/public/PUBLIC.json"
PUBLIC_SHA = "e70f8c77a947ccff63cc855bda80b05795a0e12a10fdbbaeafea3b5912f81878"
BROKER = HERE / "broker015.py"
RUNNER = PRIOR / "model_run.py"
MODE = "read_only"
PROMPT = "请对照参照图检查角色肩袖。哪里有可见的局部偏差，当前形状偏向哪里，朝哪边调会更接近参照？给一处可以在图或模型上复查的依据。只做检查。"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


core = load("contour_direction_015_use_013_controller", RUNNER)
ctl, client = core.ctl, core.client
need, now, pin, check, read, save = core.need, core.now, core.pin, core.check, core.read, core.save
TOOLS = frozenset(core.tools_for(MODE, "B"))
standard_open = client.open_app
standard_service = client.service_command
standard_slot = core.run_slot


def public_schedule(path=PUBLIC):
    path = Path(path).resolve(strict=True)
    need(path.is_relative_to((ROOT / "fixtures").resolve()) and pin(path)["sha256"] == PUBLIC_SHA,
         "The exact contract publication is required")
    config = read(path)
    slots, controls = config["slots"], config["controls"]
    need(config["contract"] == CONTRACT and len(slots) == 4 and len(controls) == 2
         and config["pair_orders"] == list(core.ORDER) and config["requested_model"] == ctl.MODEL
         and config["effort"] == ctl.EFFORT and config["prompt"]["text"] == PROMPT
         and config["prompt"]["sha256"] == sha256(PROMPT.encode("utf8")).hexdigest(),
         "Frozen contract prompt, two controls, schedule or model changed")
    cases, seen, rows = {}, set(), []
    for index, case in enumerate([*slots, *controls]):
        source_id = case["id"]
        blend, reference = check(case["blend"]), check(case["reference"])
        need(re.fullmatch(r"[a-z][a-z0-9]{4,15}", source_id) and source_id not in seen
             and blend.name == "current.blend" and reference.name == "reference.png"
             and blend.parent == reference.parent and blend.parent.name == source_id
             and blend.is_relative_to(path.parent), "Model-facing fixture label or path is unexpected")
        seen.add(source_id)
        common = {"fixture_id": source_id, "input_blend": case["blend"], "reference": case["reference"]}
        if index >= len(slots):
            cases[("normal", "occlusion")[index - len(slots)]] = common
            continue
        pair = index + 1
        cases[f"p{pair:02}"] = common
        for position, arm in enumerate(core.ORDER[index], 1):
            rows.append({**common, "id": f"s{len(rows)+1:02}", "pair": pair, "position": position, "arm": arm})
    return config, cases, rows


def service_command(work, binding):
    launched = standard_service(work, binding)
    launcher = check(binding["broker"])
    need(launcher == BROKER.resolve() and binding["arm"] == "B" and binding["mode"] == MODE,
         "Expected the common read-only broker")
    launched["args"] = ["-I", "-B", "-X", "utf8", str(launcher), "--config", str(check(binding["config"]))]
    need(set(launched["enabled_tools"]) == set(launched["tools"]) == TOOLS, "Only the four read tools are approved")
    return launched


def configure(folder, owner, plan, row):
    server = folder / "server"
    server.mkdir(exist_ok=False)
    owned = pin(owner.workspace / "input.blend")
    need(owned["sha256"] == row["input_blend"]["sha256"] and check(row["reference"]).is_file(),
         "Owned input differs from the published observation pair")
    config = server / "CONFIG.json"
    save(config, {"root": str(server.resolve()), "public_reference": row["reference"], "camera": plan["camera"],
                  "host": owner.host, "port": owner.port, "input_blend": owned, "arm": "B", "variant": row["arm"],
                  "mode": MODE, "tool_cap": core.CAP, "profile": "isolated"})
    link = folder / "LAUNCH_BINDING.json"
    save(link, {"arm": "B", "mode": MODE, "broker": pin(BROKER), "config": pin(config)})
    return link, owned


def prepare_gui(rows):
    gui = ctl.load("contour_direction_015_owned_gui", ctl.GUI_SOURCE)
    gui.PRIVATE, gui.CYCLE = RUNTIME, CYCLE
    gui.ASSET_SHAS = {row["input_blend"]["sha256"]: "current" for row in rows}
    return gui, gui.prepare()


def open_app(app, link, variant, mode):
    binding = read(link)
    require_variant = read(check(binding["config"]))["variant"]
    need(variant == require_variant and variant in "AB" and mode == MODE, "Unexpected private launcher scope")
    return standard_open(app, link, "B", MODE)


def run_slot(plan, row, gui, support, catalog, client):
    # Existing operation accounting expects the single reference at plan scope.
    return standard_slot({**plan, "reference": row["reference"]}, row, gui, support, catalog, client)


def close_owned(owner, mode):
    """Normal GUI exit and custody for the one known private host recovery cache."""
    need(mode == MODE, "Unexpected shutdown mode")
    started = now()
    transient = owner.workspace / "temp/quit.blend"
    prior = transient.is_file()
    receipt = owner.close()
    need(not prior, "A private quit cache existed before ordinary shutdown")
    folder = owner.workspace.parent / "lifecycle"
    folder.mkdir(exist_ok=False)
    saved = original = None
    if transient.is_file():
        original = pin(transient)
        archived = folder / transient.name
        transient.rename(archived)
        saved = pin(archived)
        need(saved["bytes"] == original["bytes"] and saved["sha256"] == original["sha256"],
             "Private quit-cache custody changed bytes")
    lifecycle = folder / "GUI_QUIT_CACHE.json"
    save(lifecycle, {"scope": "private Blender normal-exit recovery cache",
                     "existed_before_shutdown": prior, "written_original": original,
                     "archived": saved, "geometry_write_or_deliver_tool": False,
                     "ordinary_gui_exit": pin(owner.workspace / "TERMINAL_OWNERSHIP.json"),
                     "elapsed_ns": now() - started})
    return {**receipt, "exit_cache": pin(lifecycle)}


client.BROKER = BROKER
client.service_command = service_command
client.open_app = open_app
client.close_owned = close_owned
ctl.r1.old_app.frozen_settings = client.child_settings
ctl.ALLOWED = {arm: TOOLS for arm in "AB"}
core.tools_for = lambda mode, arm: TOOLS if mode == MODE and arm in "AB" else frozenset()
core.configure = configure
core.prepare_gui = lambda plan: prepare_gui(plan["slots"])
core.run_slot = run_slot
