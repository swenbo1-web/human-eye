"""Independently reconcile per-slot OS shutdown evidence after the formal seal."""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys


spec = importlib.util.spec_from_file_location("_guidance_lifecycle_transport", Path(__file__).with_name("transport.py"))
t = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = t
spec.loader.exec_module(t)


def one(row):
    receipt = t.checked(row["result_ref"])
    folder = receipt.parent
    r = t.read(receipt)
    seen = {(item["role"], item["pid"]): item for item in r["process_exits"]}
    results = []
    for path in sorted(folder.glob("relay/relay_*/LAUNCH.json")):
        launch = t.read(path)
        leaf = path.with_name("RESULT.json")
        for role, field in (("relay", "relay_pid"), ("production", "service_pid")):
            item = seen.pop((role, launch[field]))
            t.checked(item["launch"], path)
            results.append({"role": role, "pid": launch[field], "launch": t.pin(path),
                            "in_job_before_close": item["in_job_before_close"],
                            "held_process_handle_signalled": item.get("signalled_after_close"),
                            "exit_code": item.get("exit_code"), "relay_self_close": t.pin(leaf) if leaf.is_file() else None})
    t.require(not seen, "unbound process exit")
    return {"slot": row["slot"], "result": row["result_ref"],
            "app_wrapper": row["owned_app_and_gui"]["app_and_owned_job"],
            "Blender_and_private_port": row["owned_app_and_gui"]["Blender_and_private_port"],
            "relay_and_production_launch_roles": results,
            "actual_production_interpreter_constructor_pids": row["ordinary_constructor_pids"]}


def run(transport):
    raw = t.read(transport)
    t.checked(raw["formal_seal"])
    slots = [one(row) for row in raw["slots"].values()]
    roles = [role for r in slots for role in r["relay_and_production_launch_roles"]]
    return {"transport": t.pin(transport), "slots": slots, "total_launch_roles": len(roles),
            "held_handles_observed_signalled": sum(r["held_process_handle_signalled"] is True for r in roles),
            "exit_codes_of_held_handles": dict(Counter(str(r["exit_code"]) for r in roles
                                                        if r["held_process_handle_signalled"] is True)),
            "discovery_roles_not_in_job_at_close_exit_code_unobserved": sum(not r["in_job_before_close"] for r in roles),
            "distinct_relay_self_close_receipts": len({r["relay_self_close"]["sha256"] for r in roles if r["relay_self_close"]}),
            "empty_unforced_closed_app_jobs": sum(r["app_wrapper"]["clean"] is True for r in slots),
            "clean_Blender_and_private_port_release": sum(r["Blender_and_private_port"]["clean"] is True for r in slots),
            "normal_relay_exit_attested": all(r["exit_code"] == 0 and r["relay_self_close"] for r in roles)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("transport", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    print(json.dumps(t.save(args.output, run(args.transport))))

