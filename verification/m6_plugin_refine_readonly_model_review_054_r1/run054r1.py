"""Repeat only the two interrupted 054 controls with a qualified counter."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from functools import partial
import sys
from time import perf_counter_ns as now
import traceback
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
OLD_SCRIPTS = HERE.parent / "m6_plugin_refine_readonly_model_review_054"
sys.path.insert(0, str(OLD_SCRIPTS))
import audit_app054 as witness
import audit054_wire as previous_wire
import run054 as previous

OLD = previous.ROOT
ROOT = OLD.with_name(OLD.name + "-R1")
CONTRACT = "600314f396772572ca11a2e531c27d0e708b21e0:docs/M6_PLUGIN_REFINE_READONLY_MODEL_REVIEW_054_R1_TASK.md"
CONTRACT_BLOB = "ebe40b246d57b6f29b735b5b4594e35a09f05c79"
BASE = "e0b747e566f6eb9ce26f8460403f92ced5d4da35"
RUBRIC_SHA = "9245f2fa2a5ac2ad3c984bdcacb72a5d802beea901787faf691676fcfb8e5a88"
ORDER = ("s02", "s03")
need, read, put, pin, checked = previous.need, previous.read, previous.put, previous.pin, previous.checked


def sealed_old(slot):
    folder = OLD / "formal/formal_001" / slot
    report = read(folder / "RESULT.json")
    need(report["native_unchanged"] and report["observed_turn_submissions"] == 1 and
         report["status"] == "formal_attempt_limit", "The old interrupted independent control does not match")
    return folder, pin(folder / "RESULT.json")


def select():
    previous.ROOT = ROOT
    source = previous.select()
    git = previous.scene.old.git
    need(git("rev-parse", CONTRACT).decode().strip() == CONTRACT_BLOB and
         not git("diff", "--name-only", previous.PRODUCT, BASE, "--", "human_eye_plugin"),
         "Incorrect fixed R1 contract or product")
    frozen = OLD / "intake/PLAN.json"
    original = read(frozen)
    need(original["prompt"] == previous.PROMPT and original["tool_budget"] == 12
         and original["duration_ns"] == 300_000_000_000 and original["source"] == source,
         "Original source, prompts or budgets are different")
    previous.ROOT = ROOT
    previous.scene.ROOT = ROOT
    plan = ROOT / "intake/PLAN.json"
    if not plan.exists():
        plan.parent.mkdir(parents=True, exist_ok=True)
        put(plan, {"contract": CONTRACT, "contract_blob": CONTRACT_BLOB, "source": source,
                   "old_plan": pin(frozen), "dossier": pin(previous.DOSSIER),
                   "order": list(ORDER), "prompt": original["prompt"], "model": original["model"],
                   "effort": original["effort"], "time_limit_ns": original["duration_ns"],
                   "business_attempt_limit": original["tool_budget"],
                   "unchanged_prompt_and_context": True, "slots": {name: original["paired_files"][name] for name in ORDER},
                   "prior_closed_controls": {name: sealed_old(name)[1] for name in ORDER}})
    need(read(plan)["source"] == source, "The pinned R1 product changed")
    return source


def direct_case(slot):
    def invoke(app, opened, ref, result):
        args = {"op": "review", "session_id": previous.SESSION, "profile_detail": "opposite_eye_change",
                "preview_ref": "current", "reference_ref": ref}
        reply = previous.APP.old.invoke(app, opened, previous.SERVER, previous.TOOL, args, result["calls"])
        value = previous.body(reply)
        comparison = value["bilateral_change"]
        need(value["read_only"] and value["writes"] == 0 and comparison["writes"] == 0,
             "A genuinely read-only preflight result is required")
        if slot == "s02":
            need(not reply["isError"] and value["status"] == "reviewed" and
                 comparison["binding"]["before_file_sha256"] == comparison["binding"]["current_file_sha256"] and
                 comparison["patch"]["common"]["valid"] == 251 and comparison["patch"]["common"]["total"] == 377 and
                 comparison["patch"]["nominal"] == {"closer": 0, "farther": 0, "within_numeric_resolution": 251},
                 "App did not receive the full unchanged true same-file read")
        else:
            need(reply["isError"] and value["status"] == "unknown" and comparison ==
                 {"status": "unknown", "reason": "historical_live_reopen_does_not_match_pinned_draft", "writes": 0},
                 "App did not receive fail-closed evidence from the altered physical scene")
        result["app_proof"] = {"receipt": result["calls"][0], "active_ref": ref}
    return invoke


def pin_physical(leaf):
    old_leaf, _ = sealed_old("s03")
    then = old_leaf / "ACTUAL_FOREGROUND.json"
    now_file = leaf / "ACTUAL_FOREGROUND.json"
    first, current = read(then), read(now_file)
    need(current == first, "Exact original physical foreground, ray hits or object name differ")
    return {"old": pin(then), "new": pin(now_file), "evidence_equal": True}


def qualify(leaf, slot):
    result = read(leaf / "RESULT.json")
    custody = previous_wire.stable_native(leaf, result)
    catalog = previous_wire.catalog(leaf, result)
    frames, incoming, answers = witness.pairs(leaf / "app_protocol")
    need(result["models_allowed"] == result["observed_turn_submissions"] == 0
         and not any(row.get("method") in {"turn/start", "turn/steer"} for _, row in frames),
         "Model computation crossed the new preflight")
    stamps = [row for _, row in witness.wire(leaf / "app_protocol/RX_TIMES.jsonl")]
    need(len(stamps) == len(incoming) and all(clock["offset"] == raw["offset"] and clock["bytes"] == raw["bytes"]
         for clock, (raw, _) in zip(stamps, incoming, strict=True)), "Raw App receive and timing stream differ")
    times = {row["offset"]: row for row in stamps}
    binding = read(leaf / "LAUNCH_BINDING.json")
    sources = [witness.audited_source(path.parent, binding["ordinary"]["identity"]["source_sha256"])
               for path in sorted((leaf / "service_wire").glob("*/IN.jsonl"))]
    offers = [source["catalog"] for source in sources if source["catalog"] is not None]
    need(offers and all(book == offers[0] for book in offers), "Provider tool schema differs between genuine instances")
    witness.compare_catalog(read(leaf / "VISIBLE_CATALOG.json")[previous.SERVER], offers[0])
    budget = read(leaf / "BUDGET.json")
    need(budget["gate"]["cap"] == 12 and budget["gate"]["deadline_ns"] - budget["gate"]["begin_ns"] == 300_000_000_000
         and budget["admitted"] == budget["forwarded"] == budget["returned"] == len(budget["requests"]) == 1,
         "Direct control escaped the original attempt or deadline")
    trace = read(checked(result["calls"][0]))
    receipt = witness.prove_call(trace, frames, answers, times, sources, result["opened"]["thread_id"], budget)
    scope = read(leaf / "LIVE_SAVED_053.json")["local_refine"]
    native = scope["input_sha256"]
    before = scope["review_file"]["sha256"]
    frozen = read(ROOT / "intake/PLAN.json")["slots"][slot]
    need(native == frozen["selected"]["sha256"] and before == frozen["comparison"]["sha256"],
         "R1 controls must use the original matched input file pair")
    file = {"status": "pass", "models": 0, "slot": slot, "native": custody, "public": catalog,
            "actual_app_receipt": receipt, "direct_response": result["calls"][0],
            "reply_status": previous.body(trace["reply"])["bilateral_change"]["status"],
            "input_file_sha256": native, "comparison_file_sha256": before,
            "preflight_result": pin(leaf/"RESULT.json")}
    if slot == "s03":
        file["actual_foreground"] = pin_physical(leaf)
    put(leaf / "GATE.json", file)
    return file


def preflight(generation, source):
    directory = ROOT / "preflight" / generation
    directory.mkdir(parents=True, exist_ok=False)
    results = {}
    for name in ORDER:
        leaf = directory / name
        with patch.object(previous, "direct", direct_case(name)):
            proof = previous.slot(leaf, name, source, preflight=True)
        if (proof["status"] != "preflight_transport_read" or proof["observed_turn_submissions"] != 0
                or not previous.safe(proof)):
            results[name] = {"status": "failed_or_blocked", "artifact": pin(leaf/"RESULT.json")}
            break
        try:
            proof = qualify(leaf, name)
            results[name] = {"status": proof["status"], "artifact": pin(leaf/"GATE.json")}
        except Exception as error:
            results[name] = {"status": "independent_receipt_check_failed", "error": repr(error),
                             "artifact": pin(leaf/"RESULT.json")}
            print(name, results[name]["error"], flush=True)
            break
    complete = len(results) == 2 and all(slot["status"] == "pass" for slot in results.values())
    put(directory / "RESULT.json", {"status": "pass" if complete else "failed", "models": 0,
                                     "source": source, "slots": results})
    return complete


class CounterApp(previous.LiveApp):
    """Persist exact App frames before giving one observer the same ordered events."""

    def __init__(self, folder, work, binding, *, ledger):
        self.counter_ledger = ledger
        self.counter_error = None
        self.counter_bound = False
        super().__init__(folder, work, binding)

    def _read(self, stream, leaf, listen):
        if not listen:
            return super()._read(stream, leaf, listen)
        from counter054_r1 import observe

        offset = 0
        with (self.archive / leaf).open("xb", buffering=0) as raw:
            with (self.archive / "RX_TIMES.jsonl").open("xb", buffering=0) as times:
                for line in iter(stream.readline, b""):
                    stamp = now()
                    mark = json.dumps({"at_ns": stamp, "bytes": len(line), "offset": offset},
                                      separators=(",", ":")).encode("utf8") + b"\n"
                    need(raw.write(line) == len(line) and times.write(mark) == len(mark),
                         "Could not preserve actual App bytes and ordering")
                    offset += len(line)
                    if self.counter_bound and self.counter_error is None:
                        try:
                            observe(self.counter_ledger, stamp, json.loads(line))
                        except Exception:
                            self.counter_error = {"at_ns": stamp, "reason": traceback.format_exc()}
                            put(self.folder / "COUNTER_OBSERVER_ERROR.json", self.counter_error)
                            previous.BASE.close(self.counter_ledger)
                    self.messages.put((stamp, line))
        self.messages.put((now(), None))

    def route_failure(self, since):
        return self.counter_error or super().route_failure(since)


def formal_route(leaf, work, info, source):
    from counter054_r1 import initialize
    from relay054_r1 import command

    tools = leaf / "service_wire"
    tools.mkdir()
    budget = previous.BASE.SERVICE.SETUP.new(leaf / "BUDGET.sqlite", info["row"]["id"], previous.CAP)
    initialize(budget)
    configuration = leaf / "SERVICE_WIRE.json"
    python = previous.scene.product.BASE.PYTHON
    put(configuration, {"server": previous.SERVER, "root": str(tools), "ledger": str(budget),
                        "cwd": str(previous.SRC), "downstream": [str(python), "-B", "-X", "utf8", "-m",
                               "human_eye_plugin.production_server", "--config", str(info["ordinary_config"])],
                        "environment": {key: "1" for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS",
                                                              "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS")}})
    binding = leaf / "LAUNCH_BINDING.json"
    put(binding, {"routes": {previous.SERVER: command(work, configuration, python)}, "ordinary": source,
                  "scope": str(info["owner"].workspace), "config": pin(info["ordinary_config"])})
    return binding, budget


def qualify_formal_app(leaf, opened, direct_leaf):
    # Compare both real App openings. The opaque reference belongs to each private host.
    live = read(checked(opened["catalog"]))[previous.SERVER]
    direct = read(direct_leaf / "VISIBLE_CATALOG.json")[previous.SERVER]
    for catalogue in (live, direct):
        prop = catalogue[previous.TOOL]["inputSchema"]["properties"]["reference_ref"]
        need(type(prop.pop("const", None)) is str, "The App reference is not the registered form")
    need(live == direct, "R1 formal App tool definitions differ from its real direct control")
    observed = []
    for folder, relay in ((leaf, HERE / "relay054_r1.py"),
                          (direct_leaf, OLD_SCRIPTS / "readonly_relay054.py")):
        config = read(folder / "EFFECTIVE_READONLY.json")
        route = config["tool_route"]
        args = route["args"]
        need(args[:4] == ["-I", "-B", "-X", "utf8"] and Path(args[4]).resolve() == relay
             and args[5:] == ["--config", str(folder / "SERVICE_WIRE.json")]
             and Path(route.pop("cwd")).resolve() == folder / "work",
             "Effective App relay route was not the qualified one")
        del route["args"]
        observed.append(config)
    need(observed[0] == observed[1], "R1 formal App approval or executable configuration differs")
    result = leaf / "APP_CONFIG_PARITY.json"
    put(result, {"status": "pass", "formal": pin(leaf / "EFFECTIVE_READONLY.json"),
                 "direct": pin(direct_leaf / "EFFECTIVE_READONLY.json"), "catalog_count": len(live),
                 "formal_catalog": opened["catalog"], "direct_catalog": pin(direct_leaf / "VISIBLE_CATALOG.json"),
                 "comparison_ignores_only": ["owned workspace", "pinned relay and config paths",
                                             "opaque reference per private scene"]})
    return pin(result)


def run_formal_client(leaf, info, source, result, preflight, *, direct_leaf):
    from counter054_r1 import accounting, bind_thread
    need(not preflight, "Formal-only admission cannot be used for direct tooling")
    app = ledger = None
    try:
        if leaf.name == "s03":
            result["physical_foreground"] = pin_physical(leaf)
        work = leaf / "work"
        work.mkdir()
        binding, ledger = formal_route(leaf, work, info, source)
        result["binding"] = pin(binding)
        app = CounterApp(leaf, work, binding, ledger=ledger)
        opened, _ = previous.open_app(app, binding, leaf)
        result["opened"] = opened
        result["app_config_parity"] = qualify_formal_app(leaf, opened, direct_leaf)
        start = now()
        deadline = start + previous.WINDOW_NS
        need(deadline + 11_000_000_000 <= info["owner"].deadline_ns, "Private host lacks the fixed 300-second window")
        bind_thread(ledger, opened["thread_id"])
        app.counter_bound = True
        previous.BASE.arm(ledger, start, deadline)
        result.update(ready_ns=start, budget_deadline_ns=deadline)
        turn = previous.BASE.ordinary_turn(app, opened["thread_id"], leaf, 1, previous.PROMPT, deadline,
                                          {previous.SERVER: previous.ALLOW})
        result["turn"] = pin(leaf / "turn_1/TURN.json")
        result["status"] = "answered" if turn["status"] == "pass" else "formal_turn_failed"
    except Exception:
        result["failure"] = traceback.format_exc()
        print(result["failure"], flush=True)
    finally:
        with (patch.object(previous.BASE, "TOOLS", tuple(previous.ALLOW)),
              patch.object(previous.BASE.SERVICE, "SERVER", previous.SERVER)):
            previous.BASE.cleanup_app(app, ledger, result, leaf)
        try:
            result["observed_turn_submissions"] = len(previous.transmitted(leaf, result.get("opened")))
            if ledger is not None:
                meter = leaf / "COMBINED_BUSINESS_ATTEMPTS.json"
                put(meter, accounting(ledger))
                result["combined_budget"] = pin(meter)
            if app and app.counter_error:
                result["counter_observer_failure"] = app.counter_error
        except Exception:
            result["submission_boundary_failure"] = traceback.format_exc()


def formal(generation, source, preflight_path, counter_path):
    qualified = read(preflight_path)
    counter = read(counter_path)
    rubric = ROOT / "audit/FROZEN_R1_RUBRIC.json"
    need(pin(rubric)["sha256"] == RUBRIC_SHA, "Independent frozen R1 rubric changed")
    need(qualified["status"] == "pass" and qualified["models"] == 0 and qualified["source"] == source
         and list(qualified["slots"]) == list(ORDER) and counter["status"] == "pass",
         "Both controls and combined counter must qualify before one formal submission")
    need(counter["models"] == 0 and counter["counter"] == pin(HERE / "counter054_r1.py")
         and counter["relay"] == pin(HERE / "relay054_r1.py")
         and read(checked(counter["original_four_replay"]))["status"] == "pass",
         "Counter qualification was not the same sealed source")
    direct_leaves = {}
    for name, expected in zip(ORDER, ("sampled", "unknown"), strict=True):
        gate = checked(qualified["slots"][name]["artifact"])
        row = read(gate)
        need(row["status"] == "pass" and row["models"] == 0 and row["slot"] == name
             and row["reply_status"] == expected, "Original actual no-model control did not pass")
        direct_leaves[name] = gate.parent
    folder = ROOT / "formal" / generation
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.mkdir(exist_ok=False)
    plan = {"order": list(ORDER), "preflight": pin(preflight_path), "counter_validation": pin(counter_path),
            "independent_rubric": pin(rubric), "input_plan": pin(ROOT/"intake/PLAN.json"),
            "source": source, "runner": pin(Path(__file__)), "original_runner": pin(Path(previous.__file__)),
            "counter": pin(HERE/"counter054_r1.py"), "live_relay": pin(HERE/"relay054_r1.py"),
            "claimed_ns": now(), "max_submissions": 2}
    with (folder.parent / "FORMAL_CLAIM.json").open("x", encoding="utf8") as lock:
        json.dump(plan, lock, ensure_ascii=False, indent=2)
    put(folder/"EXCLUSIVE_CLAIM.json", plan)
    results = {}
    for name in ORDER:
        leaf = folder / name
        client = partial(run_formal_client, direct_leaf=direct_leaves[name])
        with patch.object(previous, "client_flow", client):
            result = previous.slot(leaf, name, source)
        results[name] = pin(leaf/"RESULT.json")
        if not previous.safe(result) or result.get("counter_observer_failure"):
            break
    complete = len(results) == len(ORDER)
    put(folder / "RESULT.json", {"planned": list(ORDER), "cells": results, "complete": complete,
                                  "formal_no_replacement": True})
    return complete


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("preflight", "formal"))
    cli.add_argument("--generation", required=True)
    cli.add_argument("--preflight", type=Path)
    cli.add_argument("--counter", type=Path)
    args = cli.parse_args()
    source = select()
    if args.mode == "preflight":
        return preflight(args.generation, source)
    need(args.preflight and args.counter, "Use the sealed no-model and counter receipts")
    return formal(args.generation, source, args.preflight, args.counter)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
