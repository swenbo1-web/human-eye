"""Account for all consumed attempts and keep nested diagnostics separate from wall time."""
from __future__ import annotations

import argparse
from pathlib import Path
from statistics import median

from run020 import check, need, pin, read, save


def native_cost(leaf):
    clocks = []
    for path in sorted((leaf / "evidence").glob("*/*/NATIVE_CLOCK.json")):
        clock = read(path)
        job = path.parent
        record = job / "NATIVE.json"
        row = {"clock": pin(path), "queue_and_blender_ns": clock["end_ns"] - clock["begin_ns"],
               "socket_request_bytes": clock["request_bytes"], "socket_reply_bytes": clock["reply_bytes"]}
        if record.exists():
            result = read(record)
            native = result["wall_ns"]
            render = sum(f["render_ns"] for f in result["frames"].values())
            snapshot, rays = result["snapshot_ns"], result["rays_ns"]
            need(native >= render + snapshot + rays, "Overlapping or invalid native timing")
            row.update(record=pin(record), native_render_count=result["render_count"], blender_script_ns=native,
                       snapshot_ns=snapshot, rays_ns=rays, render_ns=render,
                       native_script_remainder_ns=native - snapshot - rays - render,
                       native_cpu_ns=result["cpu_ns"])
        else:
            row["native_phase_unavailable"] = True
        clocks.append(row)
    return clocks


def close_cost(leaf, result, raw_turn):
    begin, end = result["began_ns"], result["ended_ns"]
    ready = result.get("ready_ns")
    clocks = {"entire_attempt_ns": end - begin}
    if ready is not None:
        clocks["start_to_ready_ns"] = ready - begin
    posted = raw_turn.get("post_ns") if raw_turn else None
    if posted is not None:
        turn, = (read(check(ref)) for ref in result["turns"])
        terminal = raw_turn["terminal_ns"]
        clocks["ready_to_send_ns"] = posted - ready
        if terminal is not None and terminal <= turn["controller_end_ns"]:
            clocks["send_to_terminal_ns"] = terminal - posted
            clocks["terminal_to_controller_return_ns"] = turn["controller_end_ns"] - terminal
        else:
            clocks["send_to_controller_return_ns"] = turn["controller_end_ns"] - posted
        clocks["controller_return_to_clean_end_ns"] = end - turn["controller_end_ns"]
        parts = [elapsed for stage, elapsed in clocks.items() if stage != "entire_attempt_ns"]
        need(all(t >= 0 for t in parts) and sum(parts) == end - begin, "Turn-phase wall clock is incomplete")
    elif ready is not None:
        clocks["ready_to_end_without_post_ns"] = end - ready
    elif result["turns"]:
        raise ValueError("Unbound actual turn")
    else:
        clocks["pre_ready_failure_ns"] = end-begin
    return clocks


def attempt(receipt, raw):
    path = check(receipt)
    current = read(path)
    leaf = path.parent
    turns = raw.get("turns", [])
    turn = turns[0] if turns else None
    clocks = close_cost(leaf, current, turn)
    costs = {}
    for name, rel in (("owned_app_job", "APP_CPU.json"), ("owned_blender_gui", "native/GUI_CPU.json")):
        source = leaf / rel
        costs[name] = {"cpu_ns": read(source)["cpu_ns"], "receipt": pin(source)} if source.exists() else None
    calls = raw.get("calls", [])
    captured = [r["eye"] for r in calls if r.get("eye")]
    return {"receipt": receipt, "wall": clocks, "cpu": costs,
            "posted": current["observed_turn_submissions"], "status": current["status"],
            "app_native_clean": raw.get("closed_app_and_blender"), "budget": raw.get("budget"),
            "native": native_cost(leaf), "usage": turn.get("usage") if turn else None,
            "unavailable_usage": "Provider showing cache-token classes only; vendor billing and image token split are unavailable.",
            "host_metadata": turn.get("host_metadata") if turn else None,
            "application_rx": raw.get("app_frames"),
            "observed_business_calls": len(calls),
            "relay_response_bytes": sum(r["relay_response_bytes"] for r in calls),
            "exact_eye_app_completion_bytes": sum(r["client_frame_bytes"] for r in captured),
            "eye_text_bytes": sum(r["response_text_bytes"] for r in captured),
            "received_png_bytes": sum(r["png_bytes"] for r in captured)}


def aggregate(rows):
    scopes = {}
    for arm in "AB":
        ran = [a for row in rows if row["arm"] == arm for a in row["attempts"]]
        native = [n for a in ran for n in a["native"]]
        full = [a["wall"]["entire_attempt_ns"] for a in ran]
        phases = sorted({k for a in ran for k in a["wall"]})
        scopes[arm] = {"attempts": len(ran), "posted": sum(a["posted"] == 1 for a in ran),
                       "wall_total_ns": sum(full), "wall_median_attempt_ns": median(full) if full else None,
                       "wall_phases_ns": {key: sum(a["wall"].get(key, 0) for a in ran) for key in phases},
                       "clean_app_and_blender": sum(a["app_native_clean"] is True for a in ran),
                       "native_socket_jobs": len(native),
                       "native_summary": {key: sum(n.get(key, 0) for n in native) for key in
                                          ("queue_and_blender_ns", "blender_script_ns", "snapshot_ns", "rays_ns",
                                           "render_ns", "native_render_count", "native_script_remainder_ns", "native_cpu_ns")},
                       "native_phase_unavailable": sum(bool(n.get("native_phase_unavailable")) for n in native),
                       "cpu_ns": {k: sum(a["cpu"][k]["cpu_ns"] for a in ran if a["cpu"][k] is not None) for k in
                                  ("owned_app_job", "owned_blender_gui")},
                       "raw_app_rx_bytes": sum(a["application_rx"]["bytes"] for a in ran if a["application_rx"]),
                       **{k: sum(a[k] for a in ran) for k in ("observed_business_calls", "relay_response_bytes",
                                                             "exact_eye_app_completion_bytes", "eye_text_bytes", "received_png_bytes")}}
    return scopes


def collect(result_path, wire_path, out):
    result, wire = read(result_path), read(wire_path)
    indexed = {r["id"]:r for r in wire["slots"]}
    need(wire["status"] == "pass" and len(indexed) == len(result["slots"]), "Actual cost wire not qualified")
    rows = []
    for slot in result["slots"]:
        evidence = indexed[slot["id"]]["attempts"]
        rows.append({"id":slot["id"], "arm":slot["arm"], "status":slot["status"], "attempts":
                     [attempt(p, next(r for r in evidence if r["receipt"] == p)) for p in slot.get("attempts", [])]})
    save(out, {"result": pin(result_path), "wire": pin(wire_path), "slots": rows, "by_arm": aggregate(rows),
               "formal_batch_wall_ns": result["wall_ns"],
               "timing_scope": "Native and CPU stages are diagnostics within the full attempt, not added to its elapsed wall.",
               "paid_api_calls": 0})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("result", type=Path)
    cli.add_argument("wire", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli_args = cli.parse_args()
    collect(cli_args.result, cli_args.wire, cli_args.out)
