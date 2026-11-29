"""Exact 013 app/Blender primitives with the two 014 plugin launch routes."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
VERIFY = HERE.parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-RECHECK-014")
RUNTIME = ROOT / "runtime"
CYCLE = ROOT.name
CONTRACT = "817d6caa0b553e2389cfefd7b3379f3e9c15a536"
OLD = VERIFY / "m6_plugin_contour_evidence_013"
RUNNER_SOURCE = OLD / "model_run.py"
BROKER = {"A": OLD / "broker.py", "B": HERE / "broker014.py"}
PROMPT = "请对照参照图检查肩袖，有局部轮廓偏离就纠正，已经吻合就保留，给出前后证据。"
PUBLIC_FREEZE = ROOT / "scoring/freeze/PUBLIC.json"
PUBLIC_FREEZE_SHA = "620a26af0a1b6a2fb5a30904f5b376edf70be8e73ac18a64dfecbca497e6b5c0"
FORMAL_013 = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/formal_recovery_001")
CATALOG_013 = Path("D:/HumanEye/runs/M6-PLUGIN-CONTOUR-EVIDENCE-013/runtime/preflight_002/B/VISIBLE_CATALOG.json")


def load(name, source):
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


core = load("local_recheck_013_verified_controller", RUNNER_SOURCE)
ctl = core.ctl
client = core.client
need, now, pin, check, read, save = core.need, core.now, core.pin, core.check, core.read, core.save
MODE = "edit"
TOOLS = frozenset(core.tools_for(MODE, "B"))
# Preserve the exact accepted app settings; only the isolated service launcher changes by variant.
same_service = client.service_command


def public_schedule():
    manifest, rows = core.schedule()
    need(pin(PUBLIC_FREEZE)["sha256"] == PUBLIC_FREEZE_SHA, "Frozen 014 input plan changed")
    frozen = read(PUBLIC_FREEZE)
    for name in ("source_013_public", "fixture_manifest", "reference"):
        check(frozen[name])
    need(frozen["contract"] == CONTRACT and frozen["fixture_manifest"] == pin(core.PUBLIC)
         and frozen["slots"] == manifest["slots"] and frozen["camera"] == manifest["camera"]
         and frozen["reference"] == manifest["reference"] and frozen["prompt"]["text"] == PROMPT
         and frozen["pair_orders"] == list(core.ORDER)
         and frozen["requested_model"] == core.MODELS["label"] and frozen["effort"] == core.MODELS["effort"],
         "014 did not retain 013 exact scene inputs, wording or sequence")
    return manifest, rows


def service_command(work, binding):
    kind = binding["variant"]
    desc = same_service(work, binding)
    launcher = check(binding["broker"])
    need(launcher == BROKER[kind].resolve(), "Fixed variant launcher changed")
    desc["args"] = ["-I", "-B", "-X", "utf8", str(launcher), "--config", str(check(binding["config"]))]
    need(set(desc["enabled_tools"]) == TOOLS and set(desc["tools"]) == TOOLS,
         "Both arms must be the original full plugin")
    return desc


def configure(folder, owner, plan, row):
    root = folder / "server"
    root.mkdir(exist_ok=False)
    variant = row["arm"]
    owned = pin(owner.workspace / "input.blend")
    need(owned["sha256"] == row["input_blend"]["sha256"], "Owned copy differs from fixed current input")
    config = root / "CONFIG.json"
    save(config, {"root": str(root.resolve()), "public_reference": plan["reference"], "camera": plan["camera"],
                  "host": owner.host, "port": owner.port, "input_blend": owned, "arm": "B",
                  "mode": MODE, "tool_cap": core.CAP, "profile": "isolated"})
    route = folder / "LAUNCH_BINDING.json"
    save(route, {"mode": MODE, "arm": "B", "variant": variant, "broker": pin(BROKER[variant]),
                 "config": pin(config)})
    return route, owned


def open_same_app(app, launcher, arm, mode):
    need(arm in BROKER and mode == MODE, "Wrong 014 variant or mode")
    return standard_open(app, launcher, "B", MODE)


def prepare_gui(rows):
    gui = ctl.load("m6_local_recheck_014_owned_gui", ctl.GUI_SOURCE)
    gui.PRIVATE, gui.CYCLE = RUNTIME, CYCLE
    gui.ASSET_SHAS = {p["input_blend"]["sha256"]: "current" for p in rows}
    return gui, gui.prepare()


def actual_catalog(receipt):
    catalog = read(check(receipt["catalog"]))
    need(catalog == read(CATALOG_013), "Initial 013 plugin tool descriptions or schemas changed")
    return catalog


def install_route():
    client.service_command = service_command
    client.open_app = open_same_app
    ctl.r1.old_app.frozen_settings = client.child_settings
    ctl.ALLOWED = {p: TOOLS for p in "AB"}
    core.tools_for = lambda mode, arm: TOOLS
    core.configure = configure
    core.prepare_gui = lambda plan: prepare_gui(plan["slots"])


standard_open = client.open_app
install_route()
