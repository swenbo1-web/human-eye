"""Run the frozen scene tool through the exact ordinary isolated App host."""
from __future__ import annotations

import argparse
from pathlib import Path

from run017 import metered, client_account
from runtime017 import HERE, RAW, NATIVE, check, ctl, model_gui, need, now, old, pin, read, save

SOURCE = HERE / "scene_detector"
BASE = RAW / "scene"
SERVER = "human_eye_scene"
TOOL = "inspect_scene_shape"


def main(api, detector_freeze, generation):
    start = now()
    public = pin(api)
    fixture = read(api)
    inputs = fixture["slots"]
    need(fixture["status"] == "qualified_current_only" and len(inputs) == 3
         and all(set(row) == {"id", "blend"} for row in inputs), "Unsafe or unexpected current-only manifest")
    # Pin only the actual candidate files here. No private scene labels enter a slot.
    seal = pin(detector_freeze)
    launch = pin(SOURCE / "service.py")
    services = {"A": [], "B": [{"name": SERVER, "source": launch, "tools": [TOOL],
                               "fields": {"input_blend": "$input"}}]}
    cases = [{"id": inputs[0]["id"], "arm": "A", "asset": inputs[0]["blend"]}]
    cases += [{"id": row["id"], "arm": "B", "asset": row["blend"]} for row in inputs]
    support_input = [row["blend"] for row in inputs]
    gui, support = model_gui("scene", support_input)
    directory = BASE / "runtime" / generation
    directory.mkdir(parents=True, exist_ok=False)
    plan = {"public": public, "candidate_freeze": seal, "slots": cases, "services": services,
            "native_stock": old.actual_native(), "mode": "zero_model_blind_scene_current"}
    source = save(directory / "INPUTS.json", plan)
    records, catalogs = [], {}
    old.accounting.install(metered, ctl, client_account, save)
    for row in cases:
        leaf = directory / row["id"] / row["arm"]
        requests = [{"server": NATIVE, "tool": "get_scene_info", "args": {"limit": 20}}]
        if row["arm"] == "A":
            requests += [{"server": NATIVE, "tool": "look", "args": {"mode": "camera", "shading": "rendered",
                                                                "max_size": 1000}}]
        else:
            requests += [{"server": SERVER, "tool": TOOL, "expand_scene_refs": True}]
        act = metered.attempt(leaf, row, plan, gui, support, requests)
        records.append({"id": row["id"], "arm": row["arm"], "status": act["status"],
                        "receipt": pin(leaf / "RESULT.json")})
        if act.get("opened"):
            catalogs[row["arm"]] = act["opened"]["catalog"]
        if act.get("app_cleanup_failure") or act.get("gui_cleanup_failure") or act["observed_turn_submissions"]:
            break
    same_tools = (len(catalogs) == 2 and
                  read(check(catalogs["A"]))[NATIVE] == read(check(catalogs["B"]))[NATIVE])
    result = {"status": "pass" if len(records) == 4 and same_tools and
              all(r["status"] == "pass" for r in records) else "fail", "inputs": source, "records": records,
              "catalogs": catalogs, "same_native_catalog": same_tools, "model_submissions": 0,
              "whole_wall_ns": now() - start}
    save(directory / "RESULT.json", result)
    print(pin(directory / "RESULT.json"), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--api", required=True, type=Path)
    p.add_argument("--detector-freeze", required=True, type=Path)
    p.add_argument("--generation", default="live_engineering_001")
    args = p.parse_args()
    main(args.api, args.detector_freeze, args.generation)
