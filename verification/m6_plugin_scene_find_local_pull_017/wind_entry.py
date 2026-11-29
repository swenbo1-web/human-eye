"""Bind ordinary App dispatch to the qualified Wind source and lifecycle."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

from run017 import client_account, formal, metered, preflight
from runtime017 import EFFORT, HERE, MODEL, NATIVE, RAW, check, ctl, need, old, pin, read, save


SERVER, OBSERVE, PULL = "human_eye_observe", "observe_eye_region", "local_surface_pull"


def setup(engineering, generation):
    qualified = read(engineering)
    need(qualified["status"] == "pass", "Native edit, undo, restore and reopen must qualify first")
    fixture_path = check(qualified["fixture"])
    fixture = read(fixture_path)
    prompt = fixture["prompt"]
    need(sha256(prompt["text"].encode("utf-8")).hexdigest() == prompt["sha256"], "Frozen user prompt changed")
    need((fixture["requested_model"], fixture["effort"]) == (MODEL, EFFORT), "Model setting changed")
    for source in qualified["source_files"]:
        check(source)
    common_to_both = [NATIVE, SERVER]
    observe = {"server": SERVER, "tool": OBSERVE, "expected_status": "observed", "require_image": True}
    settings = qualified["frozen_request"]
    preview = {"server": SERVER, "tool": PULL, "expected_status": "preview_adjusted", "require_image": True,
               "bind_wind_witness": {"view": "front", "pixel": [458, 419]},
               "args": {"action": "preview", **{k: settings[k] for k in ("direction_world", "radius_m", "strength_m")}}}
    undo = {"server": SERVER, "tool": PULL, "expected_status": "preview_adjusted", "require_image": True,
            "args": {"action": "undo"}}
    stock_read = {"server": NATIVE, "tool": "get_scene_info", "args": {"limit": 10}}
    requests = {"A": [stock_read, observe], "B": [stock_read, observe, preview, undo]}
    services = {arm: [{"name": SERVER, "source": pin(HERE / "wind/wind_service.py"),
                       "tools": [OBSERVE] if arm == "A" else [OBSERVE, PULL],
                       "fields": {"work_root": "$slot_root", "variant": arm}}] for arm in "AB"}
    sources = [pin(HERE / name) for name in ("wind_entry.py", "runtime017.py", "run017.py", "budget.py", "budget_relay.py")]
    sources += qualified["source_files"]
    plan = {"engineering": pin(engineering), "common_services": common_to_both, "fixture": pin(fixture_path),
            "guide": fixture["guide"], "prompt": prompt["text"], "wind_object_mode": True,
            "slots": [{"id": f"wind_s0{i}", "arm": arm, "asset": fixture["current_blend"]}
                      for i, arm in enumerate("AB", 1)],
            "services": services, "requests": requests, "sources": sources}
    pre = RAW / "wind/runtime" / (generation + "_INPUTS.json")
    save(pre, plan)
    preflight("wind", pre, generation)
    finalize(generation, pre)


def finalize(generation, pre):
    root = RAW / "wind/runtime" / generation
    entry = root / "RESULT.json"
    live = read(entry)
    need(live["status"] == "pass" and live["assets"] == pin(pre), "Ordinary App preflight failed or inputs changed")
    plan = read(pre)
    for entry_source in plan["sources"]:
        archived_runner = root / "AS_RUN_wind_entry.py"
        if Path(entry_source["path"]) == Path(__file__).resolve() and archived_runner.exists():
            need(pin(archived_runner)["sha256"] == entry_source["sha256"], "As-run coordinator bytes changed")
        else:
            check(entry_source)
    catalogs = {arm: read(check(live["catalogs"][arm])) for arm in "AB"}
    need(all(set(catalogs[arm]) == set(plan["common_services"]) for arm in "AB"), "Unexpected tools server")
    a, b = catalogs["A"][SERVER], catalogs["B"][SERVER]
    need(set(a) == {OBSERVE} and set(b) == {OBSERVE, PULL} and a[OBSERVE] == b[OBSERVE],
         "Optional pull catalog isolated")
    plan.pop("requests")
    plan["sources"] = [pin(Path(__file__)) if Path(row["path"]) == Path(__file__).resolve() else row
                       for row in plan["sources"]]
    final = RAW / "wind/runtime/FORMAL_PLAN.json"
    save(final, {**plan, "entry": pin(entry), "catalogs": live["catalogs"]})
    print(pin(final), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preflight", "finalize", "formal"))
    parser.add_argument("--engineering", type=Path)
    parser.add_argument("--generation", default="entry_001")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    old.accounting.install(metered, ctl, client_account, save)
    if args.stage == "preflight":
        setup(args.engineering, args.generation)
    elif args.stage == "finalize":
        finalize(args.generation, RAW / "wind/runtime" / (args.generation + "_INPUTS.json"))
    else:
        need(args.confirm, "Explicit one-batch release required")
        formal("wind", RAW / "wind/runtime/FORMAL_PLAN.json")
