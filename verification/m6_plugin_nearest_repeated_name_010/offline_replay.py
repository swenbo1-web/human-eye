"""Replay the fixed selector study against actual 009/010 MCP dispatch and published schemas."""
from __future__ import annotations

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs")
TRIAL = ROOT / "M6-PLUGIN-NEAREST-REPEATED-NAME-010"
PLAN = "65c074ec89727bf68525e1a0a82b943178a7c9f3"
TOOL = "human_eye_scene_observe"


def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as file:
        file.write(raw)


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def git_blob(path):
    return subprocess.check_output(["git", "show", PLAN + ":" + path], cwd=HERE, timeout=15)


def freeze(out):
    for rel in ("m6_plugin_nearest_selector_study/study.py",
                "m6_plugin_nearest_selector_study/RESULTS.json",
                "m6_plugin_first_call_models_008_plan/history.py"):
        write(out / rel, git_blob("verification/" + rel))
    study_dir = out / "m6_plugin_nearest_selector_study"
    study = import_file("selector_study", study_dir / "study.py")
    _, misplaced, _, rows = study.history()
    archived = json.loads((study_dir / "RESULTS.json").read_bytes())
    assert len(rows) == archived["ordinary_requests_replayed"] == 90
    kinds = {(row["key"], row["index"]): row["kind"] for row in misplaced}
    expected = {(row["key"], row["index"]): row for row in archived["schema"]["cases"]}
    cases = []
    for row in rows + archived["controls"]:
        key = (row["key"], row["index"])
        probe = expected[key]
        cases.append({**row, "b_dispatch_delta": kinds.get(key) == "repeated_typed_name",
                      "strict": [probe["original"], probe["research_schema"]]})
    return cases


class DispatchCapture:
    def observe(self, session_id, **kwargs):
        self.calls.append({"session_id": session_id, **kwargs})
        return {"status": "observed"}


def runtime(launcher_path):
    launcher = import_file("entry", launcher_path)
    proof = launcher.validate_binding(expected_python=sys.executable)
    sys.path.insert(0, proof["module_root"])
    launcher.verify_imported_runtime(proof)
    from human_eye_plugin.live_spatial_mcp import LiveSpatialMCPServer

    probe = DispatchCapture()
    server = LiveSpatialMCPServer(probe, "default-probe")
    special = LiveSpatialMCPServer(probe, "default-probe", spatial_task_only=True)
    list_tools = {"method": "tools/list", "id": 1, "jsonrpc": "2.0"}
    calls = []
    for row in json.load(sys.stdin):
        probe.calls = []
        original = deepcopy(row["arguments"])
        response = server.handle_jsonrpc_message({"method": "tools/call", "jsonrpc": "2.0", "id": 1,
                   "params": {"name": TOOL, "arguments": row["arguments"]}})
        assert row["arguments"] == original
        calls.append({"service_calls": probe.calls, "response": response})
    print(json.dumps({"source": proof["source_sha256"], "calls": calls,
                      "tools": server.handle_jsonrpc_message(list_tools)["result"]["tools"],
                      "special_tools": special.handle_jsonrpc_message(list_tools)["result"]["tools"]}))


def strict(cases, schemas):
    inp = {"args": [row["arguments"] for row in cases], "schemas": schemas}
    cmd = """$x = [Console]::In.ReadToEnd() | ConvertFrom-Json -AsHashtable
$sets = foreach ($s in $x.schemas) {
    $schema = ConvertTo-Json -InputObject $s -Depth 100 -Compress
    $rows = foreach ($a in $x.args) {
        $arg = ConvertTo-Json -InputObject $a -Depth 100 -Compress
        Test-Json -Json $arg -Schema $schema -ErrorAction SilentlyContinue
    }
    ,@($rows)
}
@{version=$PSVersionTable.PSVersion.ToString(); results=@($sets)} | ConvertTo-Json -Compress -Depth 8"""
    result = subprocess.check_output(["pwsh", "-NoProfile", "-NonInteractive", "-Command", cmd],
                                     input=json.dumps(inp).encode("ascii"), timeout=120)
    return json.loads(result)


def main(attempt):
    out = TRIAL / 'offline' / attempt
    start = perf_counter_ns()
    out.mkdir(parents=True, exist_ok=False)
    cases = freeze(out)
    write(out / "CASES.json", encode(cases))
    pins = [ROOT / "M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009/candidate/PINS.json",
            TRIAL / "candidate/PINS.json"]
    readings = []
    for pin in pins:
        settings = json.loads(pin.read_bytes())
        argv = [settings["dependency_python"], "-I", "-B", str(Path(__file__).resolve()),
                "--runtime", settings["launcher"]["path"]]
        captured = subprocess.check_output(argv, input=json.dumps(cases).encode("ascii"), timeout=120)
        reading = json.loads(captured)
        assert reading["source"] == settings["source_sha256"]
        readings.append(reading)
    a, b = readings
    write(out / "A.json", encode(a))
    write(out / "B.json", encode(b))
    ac, bc = ({item["name"]: item for item in row["tools"]} for row in readings)
    assert ac.keys() == bc.keys() and len(ac) == 6 and a["special_tools"] == b["special_tools"]
    assert [key for key in ac if ac[key] != bc[key]] == [TOOL]
    check = strict(cases, [catalog[TOOL]["inputSchema"] for catalog in (ac, bc)])
    schema_a, schema_b = check["results"]
    results = []
    for row, x, y, s_a, s_b in zip(cases, a["calls"], b["calls"], schema_a, schema_b, strict=True):
        assert [s_a, s_b] == row["strict"], (row, s_a, s_b)
        if row["b_dispatch_delta"]:
            assert not x["service_calls"] and len(y["service_calls"]) == 1
            observed, = y["service_calls"]
            request = deepcopy(row["arguments"])
            del request["query"]["focal_id"]
            request.pop("response_detail", None)  # Encoding option, not an observe() keyword.
            assert observed == {"task_instruction": "", "focal_id": None, "reference_id": None, **request}
        else:
            assert x == y, (row, x, y)
        results.append({"key": row["key"], "index": row["index"], "schema": [s_a, s_b],
                        "service_calls": [len(r["service_calls"]) for r in (x, y)]})
    assert len(results) == 100 and sum(row["b_dispatch_delta"] for row in cases) == 4
    compact = lambda value: len(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    write(out / "RESULT.json", encode({"status": "pass", "historical": 90, "controls": 10,
          "dispatch_deltas": 4, "validator": "PowerShell Test-Json " + check["version"],
          "compact_observe_schema_bytes": [compact(c[TOOL]["inputSchema"]) for c in (ac, bc)],
          "model_or_host_calls": 0, "elapsed_ns": perf_counter_ns() - start, "results": results}))
    print(out / "RESULT.json")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--runtime":
        runtime(Path(sys.argv[2]))
    else:
        import argparse
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("attempt", choices=("attempt_001", "attempt_002"))
        main(parser.parse_args().attempt)

