"""Independently bind the strict-client qualification and the frozen 009 launch gate."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009")
PLAN = RAW / "runtime/PLAN.json"
FIXTURE = RAW / "engineering/FREEZE.json"
ENGINEERING = RAW / "engineering/attempt_001/RESULT.json"
PINS = RAW / "candidate/PINS.json"
RUNNER = HERE / "runtime/run.py"
SCOPE = RAW / "STRICT_CLIENT_SCOPE.json"
EXPECTED_BASE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
EXPECTED_CANDIDATE = "3fb0dc5ef89372f58a22db944312efc1ba8c7f9efe34fb69f7f4d31257488aae"


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    path = path.resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": digest}


def checked(ref):
    path = Path(ref["path"])
    assert pin(path) == ref, path
    return path


def save(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(value, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")
    return pin(path)


def strict():
    trial = read(PLAN)
    catalog_path = checked(trial["catalog"])
    advertised = read(catalog_path)["human_eye_scene_observe"]["inputSchema"]["properties"]["query"]
    assert advertised["additionalProperties"] is False and "patternProperties" not in advertised
    assert "focal_id" not in advertised["properties"]
    originals = []
    for formal, engineer in [("explicit", "explicit"), ("default", "implicit")]:
        case = trial["cases"][formal]
        fixed = read(FIXTURE)["cases"][engineer]
        tool, args = case["original_tool"], case["original_arguments"]
        assert fixed["request"] == {"name": tool, "arguments": args}
        assert args["query"]["mode"] == "surface_nearest" and set(args["query"]) == {"mode", "focal_id"}
        invalid = sorted(args["query"].keys() - advertised["properties"].keys())
        assert invalid == ["focal_id"]
        originals.append({"variant": formal, "request": fixed["request"], "strict_unknown_query_fields": invalid})
    doc = {"status": "pass", "plan": pin(PLAN), "catalog": pin(catalog_path), "engineering_fixture": pin(FIXTURE),
           "applicable_schema_rule": "query.additionalProperties=false and no focal_id property",
           "observation": "A client enforcing this schema before dispatch must reject both requests locally.",
           "plugin_hint_when_not_dispatched": False, "observed_model_client_submissions_here": 0, "requests": originals}
    return save(SCOPE, doc)


def authorize(ready_path):
    plan = read(PLAN)
    e, q = (read(path) for path in (ENGINEERING, ready_path))
    assert e["status"] == q["status"] == "pass"
    assert read(SCOPE)["status"] == "pass" and checked(read(SCOPE)["plan"]) == PLAN
    pkg = read(PINS)
    assert plan["A_source_sha256"] == EXPECTED_BASE and pkg["source_sha256"] == EXPECTED_CANDIDATE
    assert pkg["dependency_python"] == plan["arm"]["command_prefix"][0]
    assert len(plan["slots"]) == plan["pro_sessions_cap"] == 8 and plan["paid_api_sessions"] == 0
    return save(RAW / "runtime/RUN_GATE.json", {"status":"pass", "plan":pin(PLAN),
                "engineering":pin(ENGINEERING), "readiness":pin(ready_path), "candidate":pin(PINS),
                "runner":pin(RUNNER), "strict_client_scope":pin(SCOPE)})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=("strict", "allow"))
    cli.add_argument("--readiness", type=Path, default=RAW / "runtime/preflight_001/RESULT.json")
    args = cli.parse_args()
    print(strict() if args.phase == "strict" else authorize(args.readiness))
