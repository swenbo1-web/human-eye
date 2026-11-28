"""Audit the private 006 release against fixed wheels, raw Blender traffic and 005 receipts."""
from base64 import urlsafe_b64encode
from collections import Counter
from contextlib import nullcontext
import csv
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
IMPL = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-PAIR-DISPLAY-ENTRY-006"
PREV = RUNS / "M6-PLUGIN-PAIR-DISPLAY-005/runtime/formal_001"
COMMIT = "07a5d0013dd6b14629af4ed808efea80ba8ba703"
PARENT = "ee8faa2622a8cb5c0458164cb0ff0eb54758d37d"
MANIFEST = "90e79662cbd837ad6c834a8393daca9673dfd5293a4d5fada7a33aa951fa561a"
FIELD = "human_eye_plugin/live_spatial_mcp.py"
PATCH = IMPL / "verification/m6_plugin_pair_display_entry_006/candidate/PAIR_DISPLAY.patch"


def read(file):
    return json.loads(Path(file).read_bytes())


def digest(content):
    return sha256(content).hexdigest()


def pinned(ref):
    file = Path(ref["path"])
    data = file.read_bytes()
    assert len(data) == ref["bytes"] and digest(data) == ref["sha256"]
    return file


def integrity():
    def git(*args):
        return subprocess.check_output(["git", "-C", str(IMPL), *args])
    assert git("rev-parse", COMMIT + "^").decode().strip() == PARENT
    changed = git("diff-tree", "--no-commit-id", "--name-only", "-r", COMMIT).decode().splitlines()
    for path in changed:
        assert path.startswith("verification/m6_plugin_pair_display_entry_006/")
        assert git("show", COMMIT + ":" + path) == (IMPL / path).read_bytes()
    manifest = ROOT / "RAW_INVENTORY.json"
    assert digest(manifest.read_bytes()) == MANIFEST
    entries = read(manifest)["files"]
    files = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()}
    assert files == {e["relative_path"] for e in entries} | {manifest.name} and len(files) == len(entries) + 1
    for ref in entries:
        assert pinned(ref) == ROOT / ref["relative_path"]
    return dict(commit=COMMIT, files=len(changed), raw_files=len(entries),
                raw_bytes=sum(e["bytes"] for e in entries), manifest=MANIFEST)


def wheel_payload(pins):
    with ZipFile(pinned(pins["wheel"])) as wheel:
        names = wheel.namelist()
        assert len(names) == len(set(names))
        record, = [n for n in names if n.endswith(".dist-info/RECORD")]
        listed = set()
        for name, stamp, size in csv.reader(io.StringIO(wheel.read(record).decode("utf8"))):
            listed.add(name)
            if name == record:
                assert not stamp and not size
                continue
            data = wheel.read(name)
            encoded = urlsafe_b64encode(sha256(data).digest()).decode().rstrip("=")
            assert stamp == "sha256=" + encoded and int(size) == len(data)
        assert listed == set(names)
        manifest_file, = [n for n in names if n.endswith(".dist-info/runtime_sources.json")]
        manifest = json.loads(wheel.read(manifest_file))
        assert manifest == pins["source_manifest"] and len(manifest) == 145
        for row in manifest:
            name = row["path"]
            data = wheel.read(name)
            assert digest(data) == row["sha256"] and data == (Path(pins["site"]) / name).read_bytes()
        ident = pins["identity"]
        canonical = {"files": manifest, "base_version": ident["base_version"],
                     "implementation_revision": ident["implementation_revision"]}
        assert digest(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()) == pins["source_sha256"]
        return {n: wheel.read(n) for n in names if ".dist-info/" not in n}


def packaging(a, b):
    left, right = wheel_payload(a), wheel_payload(b)
    assert left.keys() == right.keys()
    assert [n for n in left if left[n] != right[n]] == [FIELD]
    assert PATCH.read_bytes() == pinned(b["patch"]).read_bytes()
    with TemporaryDirectory() as scratch:
        candidate = Path(scratch) / FIELD
        candidate.parent.mkdir()
        candidate.write_bytes(left[FIELD])
        subprocess.run(["git", "-c", "core.autocrlf=false", "apply", str(PATCH)],
                       cwd=scratch, check=True, capture_output=True)
        assert candidate.read_bytes() == right[FIELD]
    return {p["version"]: {"source_sha256": p["source_sha256"], "wheel_sha256": p["wheel"]["sha256"],
                           "runtime_sources": len(p["source_manifest"])} for p in (a, b)}


def historical_frames(slot):
    calls = []
    for relay in (slot / "relay").glob("relay_*"):
        tx = [json.loads(x) for x in (relay / "SERVICE_TX.bin").read_bytes().splitlines()]
        for request in (x for x in tx if x["method"] == "tools/call"):
            frames = []
            for name in ("SERVICE_RX.bin", "CLIENT_RX.bin"):
                replies = [json.loads(x) for x in (relay / name).read_bytes().splitlines()]
                reply, = [r for r in replies if r.get("id") == request["id"]]
                frames.append(reply)
            calls.append((request, *frames))
    item, = calls
    return item


def result_body(packet):
    return json.loads(packet["result"]["content"][0]["text"])


def catalog_names(pins):
    sys.path.insert(0, pins["site"])
    from human_eye_plugin import live_spatial_mcp as product
    assert Path(product.__file__).resolve() == (Path(pins["site"]) / FIELD).resolve()
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    reply = product.LiveSpatialMCPServer(object()).handle_jsonrpc_message(request)
    return [t["name"] for t in reply["result"]["tools"]]


def installed_checks(pins, arm):
    # Use a separate interpreter per installation. This engine supplies frozen
    # measurements, leaving the ordinary query validation and publication in use.
    sys.path.insert(0, pins["site"])
    from human_eye_plugin import live_spatial_mcp as product
    assert Path(product.__file__).resolve() == (Path(pins["site"]) / FIELD).resolve()

    class Source:
        def __init__(self, body):
            self.body = body
            self.reads = 0
            self.budgets = []

        def _request_budget(self):
            return nullcontext()

        def _check_request_budget(self, stage, **kwargs):
            self.budgets.append(stage)

        def observe(self, session_id, **kwargs):
            self.reads += 1
            return self.body

    wires = []
    for slot in sorted(PREV.glob("s[0-9][0-9]")):
        request, raw, visible = historical_frames(slot)
        body = result_body(raw)
        source = Source(deepcopy(body))
        server = product.LiveSpatialMCPServer(source)
        returned = server.handle_jsonrpc_message(deepcopy(request))
        assert not returned["result"]["isError"] and source.reads == 1
        assert source.body == body and "before_task_publication" in source.budgets
        if arm == "A":
            assert returned == raw
        else:
            receipt = result_body(returned)
            value = receipt["facts"]["surface_proximity"]["value"]
            mm = value.pop("distance_mm")
            assert mm == 1000 * value["distance_m"] and receipt == body
            if raw != visible:
                assert returned == visible
        assert server.handle_jsonrpc_message(deepcopy(request)) == returned and source.body == body
        wires.append({"slot": slot.name, "matches_historical_model_B": arm == "B" and raw != visible})

    # Run the original catalog test body with only the single stale expected
    # list updated in memory. The on-disk test and its historical failures stand.
    suite = IMPL / "verification/test_live_spatial_mcp.py"
    old = '            "human_eye_clearance_segment", "human_eye_arm_twist_observe"]'
    new = old[:-1] + ', "human_eye_surface_nearest"]'
    code = suite.read_text(encoding="utf8")
    assert code.count(old) == 1
    namespace = {"__name__": "catalog_review", "__file__": str(suite)}
    exec(compile(code.replace(old, new, 1), str(suite), "exec"), namespace)
    test = namespace["LiveSpatialMCPTests"]("test_tool_list_preserves_three_tools_and_adds_bounded_goal")
    result = test.run()
    assert result.wasSuccessful() and result.testsRun == 1, (result.failures, result.errors)
    return {"archived_slots": wires, "six_name_expectation_test": result.testsRun}


def live(arm, pins, expected_catalog):
    folder = ROOT / "runtime/formal_001" / arm
    service = folder / "service"
    record = read(folder / "RESULT.json")
    before, after = read(folder / "BEFORE.json"), read(folder / "AFTER.json")
    assert before["geometry"] == after["geometry"] and before["frame"] == after["frame"]
    x1 = read(RUNS / "M6-PLUGIN-PAIR-DISPLAY-005/fixtures/FREEZE.json")["cases"][0]
    assert digest((folder / "native/input.blend").read_bytes()) == x1["asset"]["sha256"]
    for name, row in x1["geometry"].items():
        assert {k: v for k, v in row.items() if k != "instance"} == {
            k: v for k, v in before["geometry"][name].items() if k != "instance"}
    assert read(service / "003_catalog/RX.bin")["result"]["tools"] == expected_catalog
    identity = read(service / "001_initialize/RX.bin")["result"]["_meta"]["human_eye"]
    assert (identity["source_kind"], identity["source_sha256"], identity["distribution_version"]) == (
        "installed_distribution", pins["source_sha256"], pins["version"])
    assert read(service / "LAUNCH.json")["argv"][3:] == [str(pinned(pins["launcher"])), "serve", "--config", str(service / "CONFIG.json")]
    audit = [json.loads(x) for x in (service / "AUDIT.jsonl").read_bytes().splitlines()]
    stdout = (folder / "native/GUI.stdout.txt").read_text(encoding="utf8").splitlines()
    commands = Counter(s.removeprefix("Queued command: ") for s in stdout if s.startswith("Queued command: "))
    assert sum(commands.values()) == sum(s.startswith("Connected to client:") for s in stdout)
    for tx in (folder / "native/qa_wire").glob("*.TX.bin"):
        cmd = read(tx)["type"]
        assert commands[cmd] > 0 and read(tx.with_name(tx.name.replace(".TX.", ".RX.")))["status"] == "success"
        commands[cmd] -= 1
    assert +commands == Counter(execute_code=2)

    metrics, facts = {}, []
    original = historical_frames(PREV / "s01")[0]["params"]["arguments"]
    for kind, package in (("cold", "004_cold"), ("repeat", "005_repeat")):
        request = (service / package / "TX.bin").read_bytes()
        reply = (service / package / "RX.bin").read_bytes()
        packet = json.loads(request)
        assert packet["params"] == {"name": "human_eye_scene_observe", "arguments": original}
        body = result_body(json.loads(reply))
        assert body["binding"]["runtime_source_sha256"] == pins["source_sha256"]
        assert [o["name"] for o in body["binding"]["objects"]] == ["Jin_421", "Nori_847"]
        fact = body["facts"]["surface_proximity"]
        assert fact["status"] == "measured"
        value = fact["value"]
        assert value["distance_m"] == 0.31640625 and value["nearest_witness"] == {
            "a": [-0.0625, -0.03125, 0.09375], "b": [-0.0625, -0.03125, 0.41015625],
            "direction_a_to_b": [0, 0, 1]}
        if arm == "B":
            assert value.pop("distance_mm") == 316.40625
        facts.append(fact)
        observed, = [a for a in audit if a["event"] == "observe" and a["trace_id"] == body["trace_id"]]
        trace, = [a for a in audit if a["event"] == "request_trace" and a["trace_id"] == body["trace_id"]]
        spans = {s["name"]: s["duration_ns"] for s in trace["trace"]["spans"]}
        work = observed["task_work"]
        assert sum(s["name"] == "host.capture" for s in trace["trace"]["spans"]) == 1
        assert work["result_cache_hit"] == (kind == "repeat") and work["surface_pair_count"] == (kind == "cold")
        units = work.get("surface_work", {}).get("work_units", 0)
        assert units == (49 if kind == "cold" else 0)
        recorded = record["calls"][kind]
        assert digest(reply) == recorded["rx"]["sha256"] and digest(request) == recorded["tx"]["sha256"]
        metrics[kind] = dict(request_bytes=len(request), response_bytes=len(reply),
                             elapsed_ns=recorded["read_ns"] - recorded["write_ns"],
                             blender_capture_ns=spans["host.capture"], encode_ns=spans["mcp.content_encode"],
                             surface_solves=work["surface_pair_count"], work_units=units, result_cache_hit=work["result_cache_hit"])
    close = read(service / "CLOSE.json")
    assert close["clean"] and close["reader_joined"] and not close["forced"]
    assert all(p["exit_code"] == 0 and p["exit_time_100ns"] > 0 for p in close["processes"].values())
    gui = record["GUI_closed"]
    assert gui["exit_code"] == 0 and gui["process_reaped"] and not gui["released_port"]["any_listener"]
    assert read(folder / "native/GUI_CLOSED.json")["pid"] == gui["pid"]
    return dict(calls=metrics, scene_reads=2, complete_ns=record["ended_ns"]-record["began_ns"],
                clean_processes=1 + len(close["processes"])), facts


def retained_tests(old_hash, new_hash):
    root = ROOT / "audit/attempt_001"
    a, b = [read(root / (arm + "_RESULT.json")) for arm in "AB"]
    threshold_counts = []
    for baseline, candidate in zip(a["scan"]["thresholds"], b["scan"]["thresholds"], strict=True):
        assert baseline["case"] == candidate["case"]
        for result, expected_hash in ((baseline, old_hash), (candidate, new_hash)):
            assert result["engine"]["binding"]["runtime_source_sha256"] == expected_hash
        expected_engine = deepcopy(baseline["engine"])
        expected_engine["binding"]["runtime_source_sha256"] = new_hash
        assert expected_engine == candidate["engine"]
        count = len(baseline["engine"]["matches"])
        for mode in ("omitted", "brief", "full"):
            left = baseline["modes"][mode]
            right = candidate["modes"][mode]
            assert left["wire_text"].count(old_hash) == 1
            assert left["wire_text"].replace(old_hash, new_hash, 1) == right["wire_text"]
            receipt = result_body(left["wire_packets"][0])
            assert len(receipt["matches"]) == count
            if mode != "full":
                for row in receipt["matches"]:
                    assert row[-1] == row[-2] * 1000
        threshold_counts.append([baseline["case"], count])
    assert [c for _, c in threshold_counts] == [0, 1, 1, 1, 1]
    converted = []
    assert a["controls"].keys() == b["controls"].keys()
    for name, check in b["controls"].items():
        baseline = a["controls"][name]
        expected = check["expected_mm_if_candidate"]
        if expected is None:
            assert check["wire_text"] == baseline["wire_text"]
            continue
        left = result_body(baseline["wire_packets"][0])
        right = result_body(check["wire_packets"][0])
        actual = right["facts"]["surface_proximity"]["value"].pop("distance_mm")
        assert json.dumps(actual) == json.dumps(expected) and left == right
        converted.append(name)
    tests = [read(ROOT / ("regressions/qualified/" + arm + ".json"))["tests"] for arm in "AB"]
    assert tests[0] == tests[1]
    failures = [t for t in tests[0] if t["status"] != "pass"]
    failure, = failures
    assert "human_eye_surface_nearest" in failure["traceback"]
    return dict(controls_per_arm=len(b["controls"]), eligible_controls=converted,
                scan_cases=threshold_counts, scan_comparisons=len(threshold_counts)*3,
                regressions_per_arm=len(tests[0]), prior_failure=failure["id"])


def prior_partial_queries():
    roots = [
        "M6-R3-NEAREST-ANSWER-002-R2/runtime/formal_001",
        "M6-PLUGIN-FIRST-ANSWER-001/runtime/formal_001",
        "M6-PLUGIN-NEAREST-ENTRY-002/consumer/live_001",
        "M6-PLUGIN-NEAREST-GUIDANCE-003/runtime/formal_001",
        "M6-PLUGIN-PAIR-DISPLAY-005/runtime/formal_001",
    ]
    out = {}
    for root in roots:
        folder = RUNS / root
        logs = sorted(folder.glob("*/app_protocol/RX.jsonl")) + list(folder.glob("app_protocol/RX.jsonl"))
        nearest_sessions = 0
        incomplete = []
        for file in logs:
            receipts = []
            for line in file.read_bytes().splitlines():
                event = json.loads(line)
                item = event.get("params", {}).get("item", {})
                if event.get("method") != "item/completed" or item.get("type") != "mcpToolCall":
                    continue
                text_blocks = (item.get("result") or {}).get("content") or []
                body = {}
                for block in text_blocks:
                    raw = block.get("text", "").strip()
                    if not raw.startswith("{"):
                        continue
                    try:
                        parsed = json.loads(raw)
                    except ValueError:
                        continue
                    if isinstance(parsed, dict) and parsed.get("result_kind") == "surface_nearest":
                        body = parsed
                        break
                receipts.append(body)
            nearest_sessions += any(receipts)
            for idx, body in enumerate(receipts):
                if body.get("status") in {"partial", "unknown"}:
                    incomplete.append({"slot": file.parent.parent.name, "status": body["status"],
                                       "unresolved": [obj["name"] for obj in body["unresolved"]],
                                       "further_calls": len(receipts) - idx - 1})
        out[root] = dict(sessions=len(logs), sessions_with_nearest=nearest_sessions, incomplete=incomplete)
    return out


def main():
    files = integrity()
    b = read(ROOT / "candidate/PINS.json")
    a = read(pinned(b["baseline"]))
    sources = packaging(a, b)
    presets = read(RUNS / "M6-PLUGIN-NEAREST-ENTRY-002/consumer/qualification_001/VISIBLE_CATALOG.json")
    catalog = read(ROOT / "runtime/formal_001/A/service/003_catalog/RX.bin")["result"]["tools"]
    assert {t["name"]: t for t in catalog} == presets and len(catalog) == 6
    runs, supplement, paired = {}, {}, []
    for arm, pins in (("A", a), ("B", b)):
        runs[arm], facts = live(arm, pins, catalog)
        paired.extend(facts)
        command = [pins["dependency_python"], "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()),
                   "--installed", arm, str(ROOT / "candidate/PINS.json")]
        supplement[arm] = json.loads(subprocess.check_output(command))
    assert all(f == paired[0] for f in paired)
    old = read(pinned(a["baseline"]))
    launch = [a["dependency_python"], "-I", "-B", "-X", "utf8", str(Path(__file__).resolve())]
    original_catalog = json.loads(subprocess.check_output(launch + ["--catalog", str(pinned(a["baseline"]))]))
    assert [t["name"] for t in catalog] == original_catalog + ["human_eye_surface_nearest"]
    return dict(files=files, sources=sources, direct_plugin_replays=supplement,
                ordinary_blender=runs, historical_checks=retained_tests(a["source_sha256"], b["source_sha256"]),
                prior_049={"source_sha256": old["source_sha256"], "ordinary_catalog": original_catalog},
                archived_partial_queries=prior_partial_queries())


if __name__ == "__main__":
    if sys.argv[1:2] == ["--catalog"]:
        output = catalog_names(read(sys.argv[2]))
    elif sys.argv[1:2] == ["--installed"]:
        p = read(sys.argv[3])
        if sys.argv[2] == "A":
            p = read(pinned(p["baseline"]))
        output = installed_checks(p, sys.argv[2])
    else:
        output = main()
    print(json.dumps(output, ensure_ascii=False, indent=2))
