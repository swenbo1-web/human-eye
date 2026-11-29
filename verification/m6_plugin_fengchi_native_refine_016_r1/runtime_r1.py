"""Bind the unchanged 016 tools and model controller to the isolated R1 root."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
OLD_SOURCE = HERE.parent / "m6_plugin_fengchi_native_refine_016"
OLD_ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016")
ROOT = Path(str(OLD_ROOT) + "-R1")
RUNTIME = ROOT / "runtime"
CYCLE = ROOT.name
CONTRACT = "89017770e9a0ea1e027d967ee82dbf0a6dd080f4"
PUBLIC = OLD_ROOT / "fixtures/PUBLIC_003.json"
PUBLIC_SHA = "04bd41c20717ef44c02c93db72b0bf1e5358a256a88272f0744fd015085398d8"
ASSET_SHA = "1fade9f54649d65e4554cfc8a7e8ab109d4692ec19e5a6bfa01d27578d7b7a67"
ORIGINAL = OLD_ROOT / "runtime/formal_001/RESULT.json"
ORIGINAL_SHA = "4b37f157c4cff1688ac90af8d123ab2a6a6efb80ebcf6f6613d2a57c1bb8c145"
SUPPORT = RUNTIME / "audit_support"
SCOPED_FILES = {"audit_capture.py", "audit_native_snapshot.py"}
ADAPTED_FILES = SCOPED_FILES | {"native_relay016.py"}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


sys.path.insert(0, str(OLD_SOURCE))
old = load("runtime016", OLD_SOURCE / "runtime016.py")
model = load("m6_r1_original_controller", OLD_SOURCE / "model016.py")
helper = load("m6_r1_original_preflight", OLD_SOURCE / "preflight016.py")
need, pin, check, read, save, now = old.need, old.pin, old.check, old.read, old.save, old.now


def support_bytes(name):
    src = (OLD_SOURCE / name).read_bytes()
    if name in SCOPED_FILES:
        previous = b'D:/HumanEye/runs/M6-PLUGIN-FENGCHI-NATIVE-REFINE-016'
        need(src.count(previous) == 1, "Expected exactly one 016 run-root guard in audit source")
        src = src.replace(previous, previous + b"-R1")
    return src


def prepare_scope():
    SUPPORT.mkdir(parents=True, exist_ok=True)
    for name in sorted(ADAPTED_FILES):
        path = SUPPORT / name
        payload = support_bytes(name)
        if path.is_file():
            need(path.read_bytes() == payload, "Generated 016 scope support changed")
        else:
            with path.open("xb") as file:
                file.write(payload)
    # The mirrored native relay imports its sibling scoped audit support in the
    # child. This process uses that same audit implementation.
    capture = load("m6_r1_scoped_native_audit", SUPPORT / "audit_capture.py")
    old.RUNTIME, old.CYCLE, old.RELAY = RUNTIME, CYCLE, SUPPORT / "native_relay016.py"
    model.capture = helper.capture = capture.capture
    return {name: {"original": pin(OLD_SOURCE / name), "scoped": pin(SUPPORT / name),
                   "delta": "run_root_only" if name in SCOPED_FILES else "none"}
            for name in sorted(ADAPTED_FILES)}


def public_fixture():
    need(pin(PUBLIC)["sha256"] == PUBLIC_SHA, "Contract PUBLIC_003 changed")
    fixture = old.public(PUBLIC)
    original_fixture = old.public(old.PUBLIC)
    need(fixture["current_blend"]["sha256"] == ASSET_SHA and check(fixture["current_blend"]).parent.name == "input_003"
         and fixture["prompt"] == original_fixture["prompt"] and fixture["guide"]["sha256"] == original_fixture["guide"]["sha256"]
         and fixture["view_config"]["sha256"] == original_fixture["view_config"]["sha256"],
         "Current fixture or unchanged user-facing input is inconsistent")
    return fixture


def untouched_slots():
    need(pin(ORIGINAL)["sha256"] == ORIGINAL_SHA, "Original stopped denominator changed")
    previous = read(ORIGINAL)
    rows = previous["slots"]
    need(previous["status"] == "stopped" and previous["model_turns_submitted"] == 1
         and [row["observed_turn_submissions"] for row in rows] == [1, 0, 0, 0]
         and rows[0]["id"] == "s01" and rows[0]["arm"] == "A" and rows[0]["slot_consumed"],
         "Only the original three unused cells may run")
    selected = [{key: row[key] for key in ("id", "pair", "position", "arm")} for row in rows[1:]]
    need([(row["id"], row["arm"]) for row in selected] == [("s02", "B"), ("s03", "B"), ("s04", "A")],
         "The original order must be retained")
    return selected
