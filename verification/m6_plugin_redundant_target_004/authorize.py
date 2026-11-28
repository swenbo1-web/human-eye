"""Freeze the fixed wire inputs, install, and scope of stricter clients."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from freeze_controls import HERE, INSTALL, OBSERVE, RAW, checked, pin, read, require, save

REFERENCE = INSTALL.parents[1] / "consumer/qualification_001/RESULT.json"
SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
WHEEL = "6a1c971da66c968e160ac034707c2f4e564545c6867b60e9d23ef42d93107a3c"


def schema_scope(cases):
    direct = read(REFERENCE)
    catalogue = read(checked(direct["catalog"]))
    schema = catalogue[OBSERVE]["inputSchema"]
    query = schema["properties"]["query"]
    when_nearest, = [clause for clause in query["allOf"]
                     if clause.get("if", {}).get("properties", {}).get("mode", {}).get("const") == "surface_nearest"]
    local = when_nearest["then"]
    require(query["additionalProperties"] is False
            and local["additionalProperties"] is False and "focal_id" not in query["properties"]
            and set(local["properties"]) == {"mode", "objects"},
            "published nearest argument schema changed")
    outcomes = []
    for row in cases:
        original, valid = [row[k] for k in ("original_arguments", "valid_arguments")]
        removed = sorted(original["query"].keys() - local["properties"].keys())
        require(removed == ["focal_id"] and not (valid["query"].keys() - local["properties"].keys()),
                "fixture does not isolate the extra-field barrier")
        outcomes.append({"case_id": row["case_id"], "names_blocked_by_exact_published_clause": removed,
                         "legal_request_has_no_extra_fields_in_that_clause": True})
    return save(RAW / "SCHEMA_BOUNDARY.json", {
        "status": "pass", "actual_002_catalog": direct["catalog"], "checked_clause": when_nearest,
        "result": outcomes, "scope": "deterministic evaluation of one published additionalProperties clause; no separate upstream client launched",
        "historical_transport": "actual archived tool calls reached an MCP input boundary in the recorded Codex experiments",
        "placement": "isolated MCP request reader before the stock ordinary service; strict upstream schema validation blocks original input before this adapter",
    })


def authorize():
    candidate = read(INSTALL)
    require(candidate["source_sha256"] == SOURCE and candidate["wheel"]["sha256"] == WHEEL
            and candidate["version"] == "9.7.2+k049ne002", "wrong fixed installation")
    checked(candidate["wheel"])
    checked(candidate["launcher"])
    fixtures_file = RAW / "fixtures/FREEZE.json"
    fixtures = read(fixtures_file)
    cases = fixtures["cases"]
    require(len(cases) == 5 and {r["focal"] for r in cases} == {"Asha_886", "Daro_529", "Obj_014", "Obj_024", "Target"},
            "wrong fixed positive and partial targets")
    for case in cases:
        for name in ("asset", "native"):
            checked(case[name])
        changed = deepcopy(case["original_arguments"])
        require("focal_id" not in changed and changed["query"]["focal_id"] == case["focal"],
                "wrong focal shape for live experiment")
        changed["query"].pop("focal_id")
        require(changed == case["valid_arguments"], "expected originally valid comparison removed more than one key")
    controls_file = RAW / "CONTROLS.json"
    controls = read(controls_file)
    require(len(controls["historical"]) == 13 and len(controls["minimal"]) == 5, "wrong untouched control set")
    require(checked(controls["accepted_installation"]) == INSTALL.resolve(), "wrong control baseline")
    for row in controls["historical"]:
        for receipt in row["refs"].values():
            checked(receipt)
    adapter = HERE / "adapter/relay.py"
    runner = HERE / "runtime/run.py"
    offline = RAW / "adapter/BOUNDARIES.json"
    checks = read(offline)
    require(checks["status"] == "pass" and checks["new_model_turns"] == 0
            and checked(checks["adapter"]) == adapter.resolve(), "adapter did not pass fixed offline boundary")
    boundary = schema_scope(cases)
    return save(RAW / "RUN_GATE.json", {
        "status": "pass", "fixtures": pin(fixtures_file), "controls": pin(controls_file),
        "candidate": pin(INSTALL), "adapter": pin(adapter), "runner": pin(runner),
        "schema_boundary": boundary, "adapter_boundary": pin(offline), "model_sessions": 0,
        "launch_scope": "ordinary production stdio and owned Blender only",
    })


if __name__ == "__main__":
    print(authorize())
