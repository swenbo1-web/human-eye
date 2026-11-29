"""Run the actual isolated App client, one session per frozen slot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
from types import SimpleNamespace
import traceback

from setup018 import (ACTIVATED, CAP, CYCLE, DURATION_NS, EFFORT, EYE_SERVER, EYE_TOOL, HEALTH,
                    MEASURE_SERVER, MODEL, NEAREST, RUNTIME, VERIFY, check, common_observation_spec,
                    configure, ctl, need, now, old, pin, prepare_gui, previous, production, read, save)
from budget import arm, close, snapshot
from turns import run


def post_count(leaf, turns):
    actual = ctl.prior.observed_transmit(leaf)
    expected = [read(leaf / f"turn_{i}/PROMPT.json") for i, t in enumerate(turns, 1)
                if t.get("posted_ns") is not None]
    need([item["params"] for item in actual] == expected and len(actual) <= 2,
         "Unknown or duplicate actual submission")
    return len(actual)


def cell(leaf, row, spec, gui, support, probes=None):
    leaf.mkdir(exist_ok=False)
    work = leaf / "work"
    work.mkdir()
    owner = app = ledger = None
    turns, calls = [], []
    result = {"id": row["id"], "began_ns": now(), "status": "fail",
              "calls": calls, "turns": [], "observed_turn_submissions": None}
    try:
        asset = row["asset"]
        check(asset)
        owner = gui.Owned(leaf / "native", asset, support,
                          {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)})
        result.update(source=asset, owned_input=pin(owner.workspace / "input.blend"),
                      native_identity=old.isolated_blender(owner), gui_ready_ns=now())
        binding, ledger = configure(leaf, work, owner, row, spec["006"], spec.get("service"))
        result["binding"] = pin(binding)
        app = ctl.r1.App(leaf, work, binding)
        actual = previous.open_actual(app, binding, None)
        result["opened"] = actual
        if expected := spec.get("catalogs", {}).get(row["arm"]):
            need(read(check(expected)) == read(check(actual["catalog"])), "Deployed tool catalog changed")
        result["ready_ns"] = now()
        began = now()
        deadline = began + DURATION_NS
        need(deadline + 11_000_000_000 <= owner.deadline_ns, "Original authorized session window too short")
        arm(ledger, began, deadline)
        if probes is not None:
            for probe in probes:
                reply = old.invoke(app, actual, probe["server"], probe["tool"], probe.get("args", {}), calls)
                need(not reply.get("isError"), "Actual App rejected a frozen read probe")
            result["status"] = "pass"
        else:
            allowed = {name: set(route["enabled_tools"]) for name, route in read(binding)["routes"].items()}
            thread = actual["thread_id"]
            turns.append(run(app, thread, leaf, 1, row["prompt"], deadline, allowed))
            if row.get("followup") and turns[0]["status"] == "pass" and now() < deadline:
                turns.append(run(app, thread, leaf, 2, row["followup"], deadline, allowed))
            result["status"] = turns[0]["status"]
            result["followup_status"] = (turns[1]["status"] if len(turns) == 2 else
                                         ("unrun" if row.get("followup") else "not_scheduled"))
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        for i, turn in enumerate(turns, 1):
            result["turns"].append(pin(leaf / f"turn_{i}/TURN.json"))
        if ledger:
            try:
                close(ledger)
            except Exception:
                result["budget_cleanup_failure"] = traceback.format_exc()
        if app:
            try:
                owned_app_spawned = app.process is not None
                finish = result["app_close"] = app.close()
                need((finish["exit_code"] == 0 if owned_app_spawned else finish["exit_code"] is None)
                     and not finish["forced"] and not finish["pids"]
                     and finish["readers_joined"], "Owned App closure unverified")
            except Exception:
                result["app_cleanup_failure"] = traceback.format_exc()
        if owner:
            try:
                finish = result["gui_close"] = lifetimes.close_owned(owner, "read_only")
                need(finish["exit_code"] == 0 and finish["process_reaped"] and not finish["forced"]
                     and finish["source_unchanged"] and finish["owned_copy_unchanged"]
                     and finish["original_addon_unchanged"] and not finish["released_port"]["any_listener"],
                     "Owned GUI closure or native source custody failed")
            except Exception:
                result["gui_cleanup_failure"] = traceback.format_exc()
        elif (leaf / "native").exists():
            proof = old.core.recovered_gui_startup(leaf / "native", gui, support)
            if proof:
                result["known_reaped_startup_failure"] = proof
            else:
                result["gui_cleanup_failure"] = "Unverified owned startup cleanup"
        if ledger:
            try:
                save(leaf / "BUDGET.json", snapshot(ledger))
                result["budget"] = pin(leaf / "BUDGET.json")
            except Exception:
                result["budget_audit_failure"] = traceback.format_exc()
        try:
            result["observed_turn_submissions"] = post_count(leaf, turns)
        except Exception:
            result["submission_boundary_failure"] = traceback.format_exc()
        result["ended_ns"] = now()
        save(leaf / "RESULT.json", result)
    print(row["id"], result["status"], result["observed_turn_submissions"], flush=True)
    return result


metered = SimpleNamespace(attempt=cell)
lifetimes = SimpleNamespace(close_owned=lambda owner, _: owner.close())


def unusable(record):
    return any(key in record for key in ("budget_cleanup_failure", "app_cleanup_failure", "gui_cleanup_failure",
                                        "budget_audit_failure", "submission_boundary_failure"))


def nearest_smoke(generation):
    directory = RUNTIME / generation
    directory.mkdir(parents=True, exist_ok=False)
    started = now()
    installation = production()
    asset = pin(VERIFY / "scale_diag_001/fixtures/G508.blend")
    gui, support = prepare_gui([asset])
    probes = [{"server": MEASURE_SERVER, "tool": HEALTH},
              {"server": MEASURE_SERVER, "tool": NEAREST, "args": {"target": {"name": "Target"}}}]
    spec = {"006": installation, "probes": probes, "asset": asset, "installation_record": pin(ACTIVATED)}
    save(directory / "INPUTS.json", spec)
    leaf = directory / "cell"
    result = metered.attempt(leaf, {"id": "nearest_control", "arm": "A", "asset": asset},
                             spec, gui, support, probes)
    return nearest_verify(result, leaf / "RESULT.json", directory / "RESULT.json", started)


def nearest_verify(result, receipt, destination, started):
    verified = result["status"] == "pass" and result["observed_turn_submissions"] == 0 and not unusable(result)
    measurement = None
    source = VERIFY / "scale_diag_001"
    oracle_path = source / "ORACLE.json"
    oracle = next(row for row in read(oracle_path)["snapshots"] if row["id"] == "G508")["global_nearest_unsigned"]
    names = {obj["logical_id"]: obj["name"] for obj in read(source / "fixtures/G508.json")["objects"]}
    if verified:
        text, _ = old.blocks(read(check(result["calls"][-1]))["reply"])
        measurement = json.loads(text[0])
        body = measurement.get("surface_nearest", measurement)
        verified = (body["status"] == "complete"
                    and [obj["name"] for obj in body.get("nearest_objects", [])] == [names[i] for i in oracle["nearest_ids"]]
                    and oracle["distance_lower_m"] <= body["distance_m"] <= oracle["distance_upper_m"])
    save(destination, {"status": "pass" if verified else "fail", "receipt": pin(receipt), "truth": pin(oracle_path),
          "result": measurement, "model_turns": result["observed_turn_submissions"], "verification_wall_ns": now()-started})
    return verified


def engineering(spec, generation):
    directory = RUNTIME / generation
    directory.mkdir(parents=True, exist_ok=False)
    started = now()
    gui, support = prepare_gui([row["asset"] for row in spec["slots"]])
    statuses, catalogs = [], {}
    for row in spec["slots"]:
        leaf = directory / row["id"]
        probes = [{**p, "args": {key: row["goal"] if val == "$goal" else val for key, val in p["args"].items()}}
                  for p in spec["requests"][row["arm"]]]
        result = metered.attempt(leaf, row, spec, gui, support, probes)
        statuses.append({"case": row["case"], "arm": row["arm"], "status": result["status"],
                         "receipt": pin(leaf / "RESULT.json")})
        if result.get("opened"):
            actual = result["opened"]["catalog"]
            if row["arm"] not in catalogs:
                catalogs[row["arm"]] = actual
            else:
                need(read(check(catalogs[row["arm"]])) == read(check(actual)), "App engineering catalog changed across cases")
        if unusable(result):
            break
    catalog_guard = common_observation_spec(catalogs) if set(catalogs) == set("AB") else None
    ready = all(read(check(row["receipt"]))["observed_turn_submissions"] == 0 for row in statuses) and catalog_guard
    save(directory / "RESULT.json", {"status": "captured" if ready else "fail",
         "catalogs": catalogs, "route_parity": catalog_guard, "slots": statuses, "wall_ns": now() - started})


def formal(path):
    spec = read(path)
    need(spec["cycle_id"] == CYCLE and spec["model"] == MODEL and spec["effort"] == EFFORT,
         "Frozen experiment settings changed")
    gate = read(check(spec["engineering"]))
    common_observation_spec(spec["catalogs"])
    need(gate["qualifying_pairs"] == spec["qualifying_pairs"], "Formal case admission drift")
    for ref in spec["sources"]:
        check(ref)
    need(len(spec["slots"]) == 20 and len({row["id"] for row in spec["slots"]}) == 20, "Expected full original denominator")
    directory = RUNTIME / "formal_001"
    directory.mkdir(parents=True, exist_ok=False)
    started = now()
    admitted = [row for row in spec["slots"] if row["case"] in gate["qualifying_pairs"]]
    gui, support = prepare_gui([row["asset"] for row in admitted]) if admitted else (None, None)
    statuses, blocked = [], False
    for row in spec["slots"]:
        if blocked or row["case"] not in gate["qualifying_pairs"]:
            statuses.append({"id": row["id"], "case": row["case"], "status": "unrun_cleanup" if blocked else
                             "unrun_engineering", "arm": row["arm"], "observed_turn_submissions": 0})
            continue
        leaf = directory / row["id"]
        result = metered.attempt(leaf, row, spec, gui, support)
        status = {"id": row["id"], "case": row["case"], "arm": row["arm"], "receipt": pin(leaf / "RESULT.json"),
                  "status": result["status"], "observed_turn_submissions": result["observed_turn_submissions"]}
        statuses.append(status)
        blocked = unusable(result)
        save(directory / (row["id"] + "_STATUS.json"), status)
    save(directory / "RESULT.json", {"status": "held_for_custody" if blocked else "complete", "plan": pin(path),
         "slots": statuses, "first_sessions": sum(row["observed_turn_submissions"] in (1, 2) for row in statuses),
         "followup_turns": sum(row["observed_turn_submissions"] == 2 for row in statuses),
         "paid_api_calls": 0, "wall_ns": now() - started})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("nearest", "verify-nearest", "engineering", "formal"))
    parser.add_argument("--spec", type=Path)
    parser.add_argument("--generation", default="nearest_control_001")
    parser.add_argument("--confirm", action="store_true")
    cli = parser.parse_args()
    old.accounting.install(metered, ctl, lifetimes, save)
    if cli.stage == "nearest":
        raise SystemExit(0 if nearest_smoke(cli.generation) else 1)
    if cli.stage == "verify-nearest":
        directory = RUNTIME / cli.generation
        receipt = directory / "cell/RESULT.json"
        raise SystemExit(0 if nearest_verify(read(receipt), receipt, directory / "ORACLE_CHECK.json", now()) else 1)
    if cli.stage == "engineering":
        engineering(read(cli.spec), cli.generation)
    if cli.stage == "formal":
        need(cli.confirm, "Explicit coordinator release after frozen engineering check required")
        formal(cli.spec)
