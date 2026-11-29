"""Independently reconcile the original four positions and actual R1 submissions."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path

RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-FENGCHI-NATIVE-REFINE-016-R1"
PRIOR = RUNS / "M6-PLUGIN-FENGCHI-NATIVE-REFINE-016"
FIXTURE = PRIOR / "fixtures/PUBLIC_003.json"
SLOTS = {"s02": "B", "s03": "B", "s04": "A"}
EXPECTED_ASSET = "1fade9f54649d65e4554cfc8a7e8ab109d4692ec19e5a6bfa01d27578d7b7a67"
ORIGINAL_SHA = "92070bdc4af299a0623929c5b2e3d0f42788d9c6ccf8094c3d66205cfb812924"
ORIGINAL = Path("D:/codex data/2026-09-22/fps-blender-models/outputs/character_orbit_refined_v22.blend")


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "sha256": file_digest(stream, "sha256").hexdigest(),
                "bytes": path.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def checked(ref):
    path = Path(ref["path"])
    assert pin(path) == ref
    return path


def actual_prompt(path, fixture):
    if not path.is_file():
        return []
    events = [json.loads(line) for line in path.read_bytes().splitlines()]
    turns = [event["params"] for event in events if event.get("method") == "turn/start"]
    for turn in turns:
        assert (turn["model"], turn["effort"]) == (fixture["requested_model"], fixture["effort"])
        msg, image = turn["input"]
        assert msg == {"type": "text", "text": fixture["prompt"]["text"], "text_elements": []}
        assert image["type"] == "localImage" and pin(Path(image["path"]))["sha256"] == fixture["guide"]["sha256"]
    return turns


def check_slot(folder, row, fixture):
    attempts = []
    delivered = []
    for directory in sorted(folder.glob("attempt_*")):
        claim = directory / "RESULT.json"
        log = directory / "app_protocol/TX.jsonl"
        sent = actual_prompt(log, fixture)
        record = {"attempt": directory.name, "actual_starts": len(sent),
                  "capture": pin(log) if log.is_file() else None,
                  "intent": (directory / "SUBMISSION_INTENT.json").is_file()}
        if claim.is_file():
            result = read(claim)
            assert result["observed_turn_submissions"] == len(sent)
            if sent:
                assert checked(result["owned_input"]).is_relative_to(directory)
                assert result["owned_input"]["sha256"] == EXPECTED_ASSET
            if candidate := result.get("delivery"):
                saved = checked(candidate)
                assert saved.is_relative_to(directory) and saved.name == fixture["owned_delivery_relative"]
                delivered.append(candidate)
            record.update(receipt=pin(claim), status=result["status"])
        attempts.append(record)
    actual = sum(item["actual_starts"] for item in attempts)
    assert actual == row["observed_turn_submissions"] and actual <= 1
    return {"slot": row["id"], "arm": row["arm"], "status": row["status"], "actual": actual,
            "attempts": attempts, "actual_saved_candidate": delivered}


def close(formal_path, output):
    prior_path = PRIOR / "runtime/formal_001/RESULT.json"
    prior = read(prior_path)
    assert [(row["id"], row["observed_turn_submissions"]) for row in prior["slots"]] == [
        ("s01", 1), ("s02", 0), ("s03", 0), ("s04", 0)]
    fixture = read(FIXTURE)
    assert pin(checked(fixture["current_blend"]))["sha256"] == EXPECTED_ASSET
    assert pin(ORIGINAL)["sha256"] == ORIGINAL_SHA
    formal = read(formal_path)
    assert [(row["id"], row["arm"]) for row in formal["slots"]] == list(SLOTS.items())
    rows = [check_slot(formal_path.parent / row["id"], row, fixture) for row in formal["slots"]]
    submitted = sum(row["actual"] for row in rows)
    assert submitted == formal["model_turns_submitted"] and 1 + submitted <= 4
    report = {"status": "checked", "asset": fixture["current_blend"], "original": pin(ORIGINAL),
              "prior_formal": pin(prior_path), "r1_formal": pin(formal_path),
              "formal_allocation": 4, "original_s01_submissions": 1,
              "R1_actual_submissions": submitted, "cumulative_submissions": 1 + submitted,
              "baseline_changed_cross_input_comparison_isolated": ["s01", "s02"],
              "only_possible_same_input_pair": ["s03", "s04"],
              "actual_slots": rows}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(pin(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--formal", type=Path, default=ROOT / "runtime/formal_001/RESULT.json")
    parser.add_argument("--out", type=Path, default=ROOT / "engineering/CUSTODY.json")
    args = parser.parse_args()
    close(args.formal, args.out)
