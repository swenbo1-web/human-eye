"""Recount archived first turns, then exercise installed validators without a scene or model."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import json
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs")
OBSERVE = "human_eye_scene_observe"
SHORT = "human_eye_surface_nearest"
NATIVE_ID = re.compile(r"blender:[0-9a-f]{64}", re.ASCII)
HISTORY = HERE.parent / "m6_plugin_first_call_models_008_plan/history.py"
RELEASE = Path("D:/hefe/.human-eye/releases/9.7.2+k049ne002mm006")
PINS = ROOT / "M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009/candidate/PINS.json"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def body(item):
    for block in (item.get("result") or {}).get("content", []):
        if block["type"] == "text":
            try:
                value = json.loads(block["text"])
            except ValueError:
                continue
            if isinstance(value, dict):
                return value
    return {}


def category(args):
    query = args["query"]
    value = query["focal_id"]
    if "objects" in query:
        if isinstance(value, str) and query["objects"] == [{"name": value}]:
            return "repeated_typed_name"
        return "two_different_expressions"
    if not isinstance(value, str):
        return "nested_object"
    return "native_id_wrong_level" if NATIVE_ID.fullmatch(value) else "name_without_type"


def sufficient_after_duplicate(events, name):
    """Accept a measured nearest reply, or complete measured pairs against a bound directory."""
    others = set()
    distances = {}
    directory_ids = {}
    for index, (time, item) in enumerate(events, 1):
        b = body(item)
        if item["status"] != "completed":
            continue
        if (b.get("result_kind") == "surface_nearest" and b.get("status") == "complete"
                and b["focal"]["name"] == name and not b["unresolved"]):
            return index, time, [x["name"] for x in b["nearest_objects"]]
        if b.get("result_kind") == "scene_directory" and b["status"] == "complete":
            names = {o["name"] for o in b["objects"]}
            assert name in names and len(names) == len(b["objects"])
            others = names - {name}
            directory_ids = {o["name"]: o["object_id"] for o in b["objects"]}
        if b.get("result_kind") == "task_query" and others:
            objects = b["binding"]["objects"]
            pair = [o["name"] for o in objects]
            measure = b["facts"].get("surface_proximity", {})
            if (len(pair) == 2 and name in pair and measure.get("status") == "measured"
                    and b["binding"]["candidate_count"] == len(directory_ids)
                    and all(directory_ids.get(o["name"]) == o["object_id"] for o in objects)):
                other, = set(pair) - {name}
                distances[other] = measure["value"]["distance_m"]
                if others == distances.keys():
                    return index, time, sorted(k for k, v in distances.items() if v == min(distances.values()))
    raise ValueError(f"Incomplete observed coverage for {name}")


def history():
    helpers = module("frozen_history", HISTORY)
    studies = [*helpers.STUDIES, ("008", "M6-PLUGIN-FIRST-CALL-MODELS-008", 18),
               ("009", "M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009", 8)]
    sessions, misplaced, short_calls, ordinary = [], [], [], []
    turns = set()
    threads = set()
    for label, dirname, count in studies:
        folder = ROOT / dirname
        if label in {"008", "009"}:
            slots = read(folder / "runtime/formal_001/RESULT.json")["slots"]
            paths = [Path(s["receipt"]["path"]) for s in slots]
            assert all(digest(p) == s["receipt"]["sha256"] for s, p in zip(slots, paths, strict=True))
        else:
            paths = [slot / "RESULT.json" for slot in helpers.study_slots(folder, count)]
            slots = [{} for _ in paths]
        assert len(paths) == count
        for number, (path, meta) in enumerate(zip(paths, slots, strict=True), 1):
            slot = path.parent
            receipt = read(path)
            turn = read(slot / "turn_1/TURN.json")
            thread, turn_id = receipt["thread_id"], turn["turn_id"]
            assert thread not in threads and turn_id not in turns
            threads.add(thread)
            turns.add(turn_id)
            catalog = read(slot / "VISIBLE_CATALOG.json")
            all_events = list(helpers.receive_events(slot / "app_protocol"))
            catalogs = [server["tools"] for _, frame in all_events if isinstance(frame.get("result"), dict)
                        for server in frame["result"].get("data", [])
                        if isinstance(server, dict) and server.get("name") == "current_scene"]
            client_catalog, = catalogs
            assert client_catalog.keys() == catalog.keys()
            for tool, definition in catalog.items():
                assert all(client_catalog[tool].get(k) == definition.get(k)
                           for k in ("name", "description", "inputSchema"))
            events = []
            for time, frame in all_events:
                p = frame.get("params", {})
                if frame.get("method") != "item/completed" or p.get("turnId") != turn_id:
                    continue
                assert p["threadId"] == thread
                item = p["item"]
                if item["type"] == "mcpToolCall" and item["server"] == "current_scene":
                    events.append((time, item))
            key = f"{label}/{number:02d}"
            visible = SHORT in client_catalog
            session = {"key": key, "short_visible": visible, "calls": len(events),
                       "any_nearest_attempt": False, "used_short": False,
                       "archive": slot.relative_to(ROOT).as_posix(), "turn": turn_id,
                       "rx_sha256": digest(slot / "app_protocol/RX.jsonl"),
                       "clock_sha256": digest(slot / "app_protocol/RX_TIMES.jsonl")}
            sessions.append(session)
            directory = {}
            for index, (time, item) in enumerate(events, 1):
                args = item["arguments"]
                q = args.get("query", {})
                result = body(item)
                if item["tool"] == OBSERVE and label != "009":
                    ordinary.append({"key": key, "index": index, "arguments": args})
                if item["tool"] == SHORT:
                    session["used_short"] = session["any_nearest_attempt"] = True
                    assert visible
                    use = args["target"]
                    short_calls.append({"key": key, "index": index, "selector": use,
                                        "success": item["status"] == "completed" and result.get("result_kind") == "surface_nearest",
                                        "answer_status": result.get("status"),
                                        "arm": meta.get("arm"), "case": meta.get("case")})
                elif item["tool"] == OBSERVE and q.get("mode") == "surface_nearest":
                    session["any_nearest_attempt"] = True
                    if "focal_id" in q:
                        assert item["status"] == "failed"
                        kind = category(args)
                        row = {"key": key, "index": index, "short_visible": visible, "kind": kind, "arguments": args}
                        if kind == "native_id_wrong_level":
                            row["earlier_directory_name"] = directory.get(q["focal_id"])
                            assert row["earlier_directory_name"]
                            later = [body(i).get("focal", {}) for _, i in events[index:]
                                     if body(i).get("result_kind") == "surface_nearest"]
                            assert any(f.get("id") == q["focal_id"] and f.get("name") == row["earlier_directory_name"]
                                       for f in later)
                        if kind == "repeated_typed_name":
                            end_index, end, winners = sufficient_after_duplicate(events, q["focal_id"])
                            if body(events[end_index-1][1]).get("result_kind") == "task_query":
                                assert receipt["geometry_unchanged"] is True
                            row.update(sufficient_call=end_index, subsequent_calls=end_index-index,
                                       observed_error_to_evidence_s=round((end-time)/1e9, 6), winners=winners)
                        misplaced.append(row)
                if result.get("result_kind") == "scene_directory" and result.get("status") == "complete":
                    directory = {o["object_id"]: o["name"] for o in result["objects"]}
    return sessions, misplaced, short_calls, ordinary


def selector_probe(raw, validate):
    """Implement the narrow 004 rule on input copies for this offline study only."""
    q = raw.get("query", {})
    if (q.get("mode") != "surface_nearest" or set(q) != {"mode", "focal_id", "objects"}
            or "focal_id" in raw or not isinstance(q["focal_id"], str)
            or q["objects"] != [{"name": q["focal_id"]}] or NATIVE_ID.fullmatch(q["focal_id"].lower())):
        return raw
    out = {**raw, "query": {k: v for k, v in q.items() if k != "focal_id"}}
    return out if validate(out) else raw


def runtime(release):
    launcher = module("bound_entry", release / "admin/target_runtime_entry.py")
    proof = launcher.validate_binding(expected_python=sys.executable)
    sys.path.insert(0, proof["module_root"])
    launcher.verify_imported_runtime(proof)
    from human_eye_plugin.blender_host import BlenderSceneHost
    from human_eye_plugin.live_spatial_mcp import _validate_arguments
    from human_eye_plugin.task_query import SELECTOR_SCHEMA

    def valid(args):
        try:
            _validate_arguments(OBSERVE, args)
            return True
        except (TypeError, ValueError):
            return False

    results = []
    for case in json.load(sys.stdin):
        raw = case["arguments"]
        normalized = selector_probe(raw, valid)
        row = {"key": case["key"], "index": case["index"], "raw_valid": valid(raw),
               "after_rule_valid": valid(normalized), "changed": raw != normalized}
        if case.get("kind") == "native_id_wrong_level":
            hypothetical = {**raw, "focal_id": raw["query"]["focal_id"], "query": {"mode": "surface_nearest"}}
            row["separate_top_level_id_check"] = valid(hypothetical)
        results.append(row)

    def object_id(name, library=None):
        lib = SimpleNamespace(filepath=library) if library else None
        return BlenderSceneHost.object_id(SimpleNamespace(library=lib, name_full=name, name=name))

    bindings = {"rename_changes_id": object_id("old") != object_id("new"),
                "same_name_in_different_libraries": object_id("same", "a.blend") != object_id("same", "b.blend"),
                "same_library_path_name_reuse_same_id": object_id("same", "a.blend") == object_id("same", "a.blend")}
    assert all(bindings.values())
    print(json.dumps({"source_sha256": proof["source_sha256"], "rows": results, "identity_function_only": bindings,
                      "selector_fields": sorted(SELECTOR_SCHEMA["properties"])}))


def schema_probe(cases):
    available = ROOT / "M6-PLUGIN-006-DESKTOP-ACTIVATION/consumer/live_001/VISIBLE_CATALOG.json"
    official = read(available)[OBSERVE]["inputSchema"]
    proposed = deepcopy(official)
    query = proposed["properties"]["query"]
    query["properties"]["focal_id"] = {"type": "string", "minLength": 1,
        "not": {"pattern": "^[bB][lL][eE][nN][dD][eE][rR]:[0-9a-fA-F]{64}$"}}
    nearest, = [rule["then"] for rule in query["allOf"] if
                rule["if"].get("properties", {}).get("mode", {}).get("const") == "surface_nearest"]
    nearest["properties"]["focal_id"] = {}
    query["allOf"].append({"if": {"required": ["focal_id"]}, "then": {
        "required": ["mode", "objects"], "properties": {"mode": {"const": "surface_nearest"},
        "objects": {"minItems": 1, "maxItems": 1, "items": {"type": "object", "required": ["name"]}}}}})
    inputs = {"schemas": [official, proposed], "args": [c["arguments"] for c in cases]}
    # Run the general-purpose JSON Schema implementation shipped in the local PowerShell.
    ps = """$x = [Console]::In.ReadToEnd() | ConvertFrom-Json -AsHashtable
$sets = foreach ($s in $x.schemas) {
    $schema = ConvertTo-Json -InputObject $s -Depth 100 -Compress
    $rows = foreach ($a in $x.args) {
        $arg = ConvertTo-Json -InputObject $a -Depth 100 -Compress
        Test-Json -Json $arg -Schema $schema -ErrorAction SilentlyContinue
    }
    ,@($rows)
}
@{version=$PSVersionTable.PSVersion.ToString(); results=@($sets)} | ConvertTo-Json -Compress -Depth 8"""
    proc = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", ps], check=True,
                          input=json.dumps(inputs).encode(), stdout=subprocess.PIPE)
    payload = json.loads(proc.stdout)
    a, b = payload["results"]
    assert len(cases) == len(a) == len(b)
    def wire_bytes(s):
        return len(json.dumps(s, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    return {"catalog_sha256": digest(available), "validator": "PowerShell Test-Json " + payload["version"],
            "compact_schema_utf8_bytes": [wire_bytes(official), wire_bytes(proposed)],
            "cases": [{"key": c["key"], "index": c["index"], "original": x, "research_schema": y}
                      for c, x, y in zip(cases, a, b, strict=True)]}


def main():
    sessions, misplaced, short, ordinary = history()
    natural = [s for s in sessions if not s["key"].startswith("009/")]
    errors = [e for e in misplaced if not e["key"].startswith("009/")]
    forced_short = [s for s in short if s["key"].startswith("009/")]
    natural_short = [s for s in short if not s["key"].startswith("009/")]
    by_study = {}
    for lab in dict.fromkeys(s["key"].split("/")[0] for s in sessions):
        rows = [s for s in sessions if s["key"].startswith(lab + "/")]
        by_study[lab] = {k: sum(s[k] for s in rows) for k in ("short_visible", "used_short", "calls", "any_nearest_attempt")}
        by_study[lab]["sessions"] = len(rows)
    assert len(natural) == 66 and len(sessions) == 74 and len(errors) == 19
    assert len(natural_short) == 33 and all(s["success"] and set(s["selector"]) == {"name"} for s in natural_short)
    wrong = [s for s in forced_short if "id" in s["selector"]]
    assert len(wrong) == 4 and all(not s["success"] and s["case"] == "default" for s in wrong)
    assert Counter(s["arm"] for s in wrong) == {"A": 2, "B": 2}
    base = deepcopy(next(e["arguments"] for e in errors if e["kind"] == "repeated_typed_name"))
    controls = []
    for name in ("canonical", "name_conflict", "case_difference", "missing_session", "outer_conflict",
                 "wrong_mode", "image", "extra_key", "duplicate_id_shape", "unrelated_directory"):
        a = deepcopy(base)
        q = a["query"]
        if name == "canonical":
            del q["focal_id"]
        elif name == "name_conflict":
            q["focal_id"] = "Another"
        elif name == "case_difference":
            q["focal_id"] = q["focal_id"].swapcase()
        elif name == "missing_session":
            del a["session_id"]
        elif name == "outer_conflict":
            a["focal_id"] = "another-id"
        elif name == "wrong_mode":
            q["mode"] = "directory"
        elif name == "image":
            a["include_image"] = True
        elif name == "extra_key":
            q["extra"] = 1
        elif name == "duplicate_id_shape":
            q["focal_id"] = q["objects"][0]["name"] = "blender:" + "a"*64
        elif name == "unrelated_directory":
            a["query"] = {"mode": "directory"}
        controls.append({"key": name, "index": 0, "arguments": a})
    errors_by_call = {(e["key"], e["index"]): e for e in errors}
    cases = [errors_by_call.get((e["key"], e["index"]), e) for e in ordinary] + controls
    pins = read(PINS)
    validators = {}
    for label, release in (("006", RELEASE), ("009", Path(pins["release"]))):
        python = read(release / "admin/RUNTIME_BINDING.json")["dependency_python"]
        result = subprocess.run([python, "-I", "-B", str(Path(__file__).resolve()), "--runtime", str(release)],
                                input=json.dumps(cases).encode(), stdout=subprocess.PIPE, check=True)
        validators[label] = json.loads(result.stdout)
    assert validators["006"]["source_sha256"] == "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
    assert validators["009"]["source_sha256"] == pins["source_sha256"]
    assert validators["006"]["rows"] == validators["009"]["rows"]
    schema = schema_probe(cases)
    for c, r, s in zip(cases, validators["006"]["rows"], schema["cases"], strict=True):
        if "kind" in c:
            recover = c["kind"] == "repeated_typed_name"
            assert not r["raw_valid"] and not s["original"]
            assert r["changed"] == r["after_rule_valid"] == recover, (c["key"], r)
            assert s["research_schema"] == recover, (c["key"], s)
            if "separate_top_level_id_check" in r:
                assert r["separate_top_level_id_check"]
        elif c["index"] == 0:
            assert not r["changed"]
            assert r["raw_valid"] == r["after_rule_valid"] == s["original"] == (c["key"] in ("canonical", "unrelated_directory"))
            assert s["research_schema"] == (c["key"] in ("canonical", "unrelated_directory", "name_conflict", "case_difference"))
        else:
            assert not r["changed"] and r["raw_valid"] == r["after_rule_valid"]
            assert s["original"] == s["research_schema"], (c["key"], c["index"], s)
    out = {"scope": "Historical transfer study. Optional routes tested offline; no new Blender, model, or product run.",
           "natural_turns": len(natural), "ordinary_requests_replayed": len(ordinary),
           "natural_error_sessions": len({e["key"] for e in errors}),
           "natural_misplaced_by_kind": dict(Counter(e["kind"] for e in errors)),
           "natural_misplaced_with_short_visible": dict(Counter(e["kind"] for e in errors if e["short_visible"])),
           "study_counts": by_study, "natural_errors": errors, "short_calls": short, "sessions": sessions,
           "schema": schema, "installed_validators": validators, "controls": controls}
    HERE.joinpath("RESULTS.json").write_text(json.dumps(out, indent=2, ensure_ascii=False)+"\n",
                                              encoding="utf-8", newline="\n")
    for key in ("natural_error_sessions", "natural_misplaced_by_kind", "natural_misplaced_with_short_visible", "study_counts"):
        print(key, out[key])
    for e in errors:
        if "observed_error_to_evidence_s" in e:
            print(e["key"], e["observed_error_to_evidence_s"], e["subsequent_calls"], e["winners"])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--runtime":
        runtime(Path(sys.argv[2]))
    else:
        main()
