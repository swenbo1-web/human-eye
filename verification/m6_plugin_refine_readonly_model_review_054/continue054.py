"""Link actual App exec IDs and resume only the never-submitted fourth question."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import run054 as run


def provider_scene_ids(folder):
    """A custom tool result (itemId) can contain several distinct exec callIds."""
    seen, unbound = set(), []
    for transcript in sorted((folder / "service_wire").glob("*/IN.jsonl")):
        for number, row in enumerate(transcript.read_bytes().split(b"\n")[:-1], 1):
            frame = json.loads(row)
            if frame.get("method") != "tools/call":
                continue
            metadata = frame["params"].get("_meta") or {}
            execution = metadata.get("callId")
            if not isinstance(execution, str) or not execution.startswith("exec-"):
                candidate = metadata.get("itemId")
                execution = candidate if isinstance(candidate, str) and candidate.startswith("exec-") else None
            if execution is None:
                unbound.append({"source": str(transcript), "line": number, "request": frame.get("id")})
            else:
                if execution in seen:
                    unbound.append({"source": str(transcript), "line": number, "request": frame.get("id"),
                                    "repeated_execution_id": execution})
                seen.add(execution)
    return seen, unbound


def closed_prefix(folder):
    """Require complete process-owned attempts before selecting the single suffix."""
    last = run.read(folder / "RESULT.json")
    assert list(last["cells"]) == list(run.SLOTS)
    scoped = {}
    for name in ("s01", "s02", "s03"):
        leaf = folder / name
        row = run.read(run.checked(last["cells"][name]))
        app = row["app_close"]
        owner = run.read(run.checked(row["owner_exit"]))
        run.need(run.safe(row) and row["observed_turn_submissions"] == 1 and
                 len(run.transmitted(leaf, row["opened"])) == 1 and app["readers_joined"] and
                 app["exit_code"] == 0 and owner["process_reaped"] and not owner["released_port"]["any_listener"],
                 f"Cannot prove custody of consumed slot {name}")
        scoped[name] = run.pin(leaf / "RESULT.json")
    leaf = folder / "s04"
    hold = leaf/"CONTROLLER_HOLD.json"
    row = run.read(run.checked(last["cells"]["s04"]))
    run.need(set(entry.name for entry in leaf.iterdir()) == {hold.name, "RESULT.json"} and
             run.read(hold)["attempts_previously_submitted_in_this_leaf"] == 0 and
             row["captured_before"] is None and row["observed_turn_submissions"] is None
             and "FileExistsError" in row["native_or_custody_failure"] and not run.transmitted(leaf),
             "Original runner does not prove zero fourth submissions")
    return scoped, run.pin(hold), run.pin(leaf/"RESULT.json")


def replay(source, directory):
    """Correct the denominator from immutable raw logs without changing live gate receipts."""
    entries = {}
    for name in ("s01", "s02", "s03"):
        leaf = source / name
        path = leaf / "COMBINED_BUSINESS_ATTEMPTS.json"
        captured = run.read(path)
        provider, unbound = provider_scene_ids(leaf)
        observed = set(captured["scene_app_items"])
        budget_path = leaf / "BUDGET.json"
        budget = run.read(budget_path)
        entries[name] = {"actual_unique_combined": len(observed.union(provider)) + len(unbound),
            "actual_app_only": sorted(observed - provider), "relay_call_ids": sorted(provider),
            "app_call_ids": sorted(observed), "relay_unbound": unbound,
            "real_ledger_admitted": budget["admitted"], "real_ledger_forwarded": budget["forwarded"],
            "real_ledger_returned": budget["returned"], "old_guard_provisional": captured["unique_combined_attempts"],
            "old_guard_indicated_limit": captured["over_cap"], "old_guard_receipt": run.pin(path),
            "old_ledger": run.pin(budget_path)}
    run.put(directory/"REPLAYED_PRIOR_ATTEMPTS.json", entries)
    return entries


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--generation", required=True)
    args = cli.parse_args()
    origin, hold, rejected = closed_prefix(args.source)
    claims = run.read(args.source/"EXCLUSIVE_CLAIM.json")
    run.need(run.checked(claims["freeze"]) == run.ROOT/"intake/PLAN.json" and
             run.read(run.checked(claims["qualification"]))["status"] == "pass" and
             claims["order"] == list(run.SLOTS) and claims["max_calls_each"] == run.CAP,
             "Fixed original model work drifts")
    result_folder = run.ROOT/"formal"/args.generation
    result_folder.mkdir(parents=True, exist_ok=False)
    with (result_folder.parent/"FOURTH_RESUME_CLAIM.json").open("x", encoding="utf8") as lock:
        json.dump({"original_result": run.pin(args.source/"RESULT.json"), "original_claim": run.pin(args.source/"EXCLUSIVE_CLAIM.json"),
            "preserved": origin, "hold": hold, "old_zero_proof": rejected, "same_preflight": claims["qualification"],
            "same_prompt": claims["freeze"], "never_replayed": ["s01", "s02", "s03"],
            "only_remaining": "s04", "requested_ns": run.now(), "resume_controller": run.pin(Path(__file__))},
            lock, ensure_ascii=False, indent=2)
    corrected = replay(args.source, result_folder)
    assert all(row["actual_unique_combined"] <= run.CAP for row in corrected.values())
    run.provider_scene_ids = provider_scene_ids
    src = run.select()
    run.need(src == claims["source"], "Product export changed at qualification")
    leaf = result_folder/"s04"
    result = run.slot(leaf, "s04", src)
    put = {"original_three": origin, "s04": run.pin(leaf/"RESULT.json"),
           "selection_order": list(run.SLOTS), "safe": bool(run.safe(result)), "source": src,
           "prior_count_replay": run.pin(result_folder/"REPLAYED_PRIOR_ATTEMPTS.json"), "wall_completed_ns": run.now()}
    run.put(result_folder/"RESULT.json", put)
    return result["observed_turn_submissions"] == 1


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
