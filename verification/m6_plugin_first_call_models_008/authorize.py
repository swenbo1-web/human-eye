"""Bind the first-turn experiment to its zero-model qualification receipts."""
from __future__ import annotations

from hashlib import file_digest
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-FIRST-CALL-MODELS-008")
RECEIPTS = {
    "plan": RAW / "inputs/PLAN.json",
    "geometry": RAW / "geometry/preflight_001/RESULT.json",
    "readiness": RAW / "runtime/preflight_001/RESULT.json",
    "runner": HERE / "runtime/run.py",
}
EXPECTED = {
    "plan": "d57fdbf8a993e6a03f157d4799171edd1da6ef0fa4f8c6bb27d80fb6478feb16",
    "geometry": "176bb0795db2b90c41f6d87a58e07bea518a93fa0aebbe67ad58d94c37d624ca",
    "readiness": "8f047224ba24f1f058352f4f2edbf3ac0a571ea1ddc42170c34f18183e33aba8",
    "runner": "f708ec2e60892f0297dc9c5e008d02530d1a7f9c4a92ebd1670cf1fa6618ce6d",
}


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def read(path):
    return json.loads(path.read_bytes())


def gate():
    bound = {name: pin(path) for name, path in RECEIPTS.items()}
    assert EXPECTED == {name: ref["sha256"] for name, ref in bound.items()}
    geometry, readiness = (read(RECEIPTS[key]) for key in ("geometry", "readiness"))
    assert geometry["status"] == readiness["status"] == "pass"
    assert geometry["model_turns"] == readiness["model_turns_submitted"] == readiness["paid_api_calls"] == 0
    assert readiness["source"] == bound["runner"] and geometry["inputs"] == bound["plan"]
    plan = read(RECEIPTS["plan"])
    assert {"B02", "X3"} == set(geometry["cases"]) == set(plan["cases"])
    expected_models = {slot["model"] for slot in plan["slots"]}
    assert len(plan["slots"]) == 18 and set(readiness["eligible_models"]) == expected_models
    assert readiness["official_arm"]["source_sha256"] == plan["arm"]["source_sha256"]
    output = RAW / "runtime/RUN_GATE.json"
    with output.open("x", encoding="utf-8", newline="\n") as file:
        json.dump({"status": "pass", "eligible_models": readiness["eligible_models"],
                   "planned_first_turns": 18, **bound}, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(pin(output))


if __name__ == "__main__":
    gate()
