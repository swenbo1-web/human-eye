"""Qualify the ordinary repeated-name entry in isolated Blender and direct MCP stdio."""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import traceback
from time import perf_counter_ns as now


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
CYCLE = "M6-PLUGIN-NEAREST-REPEATED-NAME-010"
ROOT = RUNS / CYCLE
RAW = ROOT / "engineering"
BASE = RUNS / "M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009"
BASE_PINS = BASE / "candidate/PINS.json"
BASE_SOURCE = "3fb0dc5ef89372f58a22db944312efc1ba8c7f9efe34fb69f7f4d31257488aae"
CANDIDATE = ROOT / "candidate/PINS.json"
HISTORICAL = RUNS / "M6-PLUGIN-REDUNDANT-TARGET-004"
PAIR_FIXTURES = RUNS / "M6-PLUGIN-FIRST-ANSWER-001/fixtures"
PRIOR_DRIVER = HERE.parent / "m6_plugin_redundant_target_004/runtime/run.py"
spec = importlib.util.spec_from_file_location("_m6_plugin_004", PRIOR_DRIVER)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
eng = prior.e
eng.RAW, eng.CYCLE = RAW, CYCLE
pin, check, read, save, need = eng.pin, eng.check, eng.read, eng.save, eng.need
OBSERVE = eng.OBSERVE
MODE = "surface_nearest"
FOCAL = "Jin_421"
NESTED_ERROR = "surface_nearest query accepts only mode and optionally one object selector"


def arguments(name, *, repeated=False):
    query = {"mode": MODE, "objects": [{"name": name}]}
    if repeated:
        query["focal_id"] = name
    return {"session_id": "m6-010-scene-switch", "include_image": False,
            "response_detail": "full", "query": query}


def freeze():
    fixture_path = HISTORICAL / "fixtures/FREEZE.json"
    controls_path = HISTORICAL / "CONTROLS.json"
    recovery_path = BASE / "engineering/FREEZE.json"
    pair_path = PAIR_FIXTURES / "TRUTH.json"
    cases = read(fixture_path)["cases"]
    need(tuple(c["case_id"] for c in cases) == prior.CASES, "wrong primary denominator")
    for case in cases:
        check(case["asset"])
        check(case["native"])
        legal = deepcopy(case["original_arguments"])
        need(legal["query"].pop("focal_id") == case["focal"] and legal == case["valid_arguments"],
             "historical and legal requests differ beyond the redundant field")
    controls = read(controls_path)
    need(len(controls["historical"]) == 13 and len(controls["minimal"]) == 5,
         "wrong historical protection controls")
    switch = {c["case_id"]: c for c in read(pair_path)["cases"] if c["case_id"] in ("X1", "X2")}
    for case in switch.values():
        check(case["asset"])
        check(case["native"])
    need(switch["X1"]["focal"] == switch["X2"]["focal"] == FOCAL
         and switch["X1"]["nearest_all"] != switch["X2"]["nearest_all"],
         "two original scenes must share a name and have different correct winners")
    pinned = {
        "fixture": pin(fixture_path), "controls": pin(controls_path), "recovery": pin(recovery_path),
        "switch_truth": pin(pair_path), "baseline": pin(BASE_PINS), "cases": cases, "switch": switch,
        "driver": pin(Path(__file__)), "prior_driver": pin(PRIOR_DRIVER),
        "scope": "5 cold paired replays, protected/read-only controls, same ordinary session across scene switch",
        "model_turns": 0,
    }
    return save(RAW / "FREEZE.json", pinned)


VALIDATE = r"""
$inputSet = [Console]::In.ReadToEnd() | ConvertFrom-Json -AsHashtable
$rows = foreach ($row in $inputSet.requests) {
    $schema = ConvertTo-Json -InputObject $inputSet.schemas[$row.tool] -Depth 100 -Compress
    $argsJson = ConvertTo-Json -InputObject $row.arguments -Depth 100 -Compress
    $messages = @()
    $ok = Test-Json -Json $argsJson -Schema $schema -ErrorAction SilentlyContinue -ErrorVariable +messages
    @{ label=$row.label; valid=[bool]$ok; validator_messages=@($messages | ForEach-Object {$_.Exception.Message}) }
}
@{ version=$PSVersionTable.PSVersion.ToString(); rows=@($rows) } | ConvertTo-Json -Compress -Depth 10
"""


def request(label, args, policy="strict", expected=None, tool=OBSERVE):
    return {"label": label, "arguments": args, "tool": tool, "policy": policy, "expected": expected}


def validate_requests(catalog, requests, folder, label):
    schemas = {row["name"]: row["inputSchema"] for row in catalog}
    payload = {"schemas": schemas, "requests": requests}
    input_ref = save(folder / f"{label}_SCHEMA_INPUT.json", payload)
    begin = now()
    proc = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", VALIDATE],
                          input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                          capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    (folder / f"{label}_VALIDATOR.stderr").write_bytes(proc.stderr)
    (folder / f"{label}_VALIDATOR.stdout").write_bytes(proc.stdout)
    proc.check_returncode()
    parsed = json.loads(proc.stdout)
    need([r["label"] for r in parsed["rows"]] == [r["label"] for r in requests],
         "strict validator did not evaluate every input")
    save(folder / f"{label}_SCHEMA_RESULT.json",
         {"elapsed_ns": now()-begin, "validator": "PowerShell Test-Json", "version": parsed["version"],
          "input": input_ref, "rows": parsed["rows"]})
    return {r["label"]: r["valid"] for r in parsed["rows"]}


def dispatch(client, catalog, requests, calls, folder, phase):
    decisions = validate_requests(catalog, requests, folder, phase)
    for row in requests:
        label = row["label"]
        validated = decisions[label]
        if row["expected"] is not None:
            need(validated is row["expected"], f"public schema verdict mismatch: {label}")
        send = validated or row["policy"] == "raw-control"
        call = client.tool(label, row["tool"], row["arguments"]) if send else None
        if call:
            actual = read(check(call["tx"]))["params"]
            need(actual == {"name": row["tool"], "arguments": row["arguments"]},
                 f"strict client did not send the unmodified arguments: {label}")
        calls[label] = {"schema_valid": validated, "policy": row["policy"],
                        "arguments": row["arguments"], "wire": call}


def work_evidence(client, calls, edition):
    wires = {label: row["wire"] for label, row in calls.items() if row["wire"] is not None}
    stages = prior.request_evidence(client, wires)
    traces, _ = client.traces()
    need(set(traces) == {row["id"] for row in wires.values()}, "unaccounted business requests")
    rows = {}
    for label, record in wires.items():
        evidence = stages[label]
        event = evidence["observation"]
        if event and "binding" in eng.body(record):
            need(eng.body(record)["binding"]["runtime_source_sha256"] == edition["source_sha256"],
                 "measurement did not come from the bound service")
        work = event.get("task_work", {}) if event else {}
        native_pairs = work.get("pairs", {})
        rows[label] = {**evidence, "nearest_kernel_calls": work.get("kernel_calls", 0),
                       "exact_rank_calls": work.get("exact_rank_calls", 0),
                       "narrow_phase_pairs": sum(p.get("surface_work", {}).get("narrow_phase_pairs", 0)
                                                 for p in native_pairs.values()),
                       "work_units": sum(p.get("surface_work", {}).get("work_units", 0)
                                         for p in native_pairs.values()),
                       "wire_ns": record["read_ns"]-record["write_ns"],
                       "tx_bytes": record["tx"]["bytes"], "rx_bytes": record["rx"]["bytes"]}
    return rows


def lane(folder, arm, edition, case, gui, support, business, after_snapshot=None):
    folder.mkdir(parents=True, exist_ok=False)
    start = now()
    host = client = before = None
    calls, errors = {}, []
    result = {"status": "fail", "arm": arm, "asset": case["asset"], "install": edition["pin"],
              "model_turns": 0, "errors": errors, "calls": calls}
    snap = after_snapshot or (lambda owner, label, place: prior.snapshot(owner, label, place, case))
    try:
        access = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        host = gui.Owned(folder / "native", pin(check(case["asset"])), support, access)
        result["GUI_ready_ns"] = now()-start
        before = snap(host, "BEFORE", folder)
        client = eng.Client(None, folder / "service", host, edition, False)
        catalog, result["identity"] = client.open()
        result["ready_ns"] = now()-start
        need(len(catalog) == 6 and {row["name"] for row in catalog} == eng.ORDINARY | {eng.NEAREST},
             "ordinary tool index no longer has the fixed six entries")
        result["catalog"] = save(folder / "CATALOG.json", catalog)
        business(client, catalog, calls, folder, host)
        result["production"] = work_evidence(client, calls, edition)
        result["audit"] = pin(client.audit)
    except Exception:
        errors.append({"stage": "launch_or_business", "traceback": traceback.format_exc()})
    finally:
        if client is not None:
            closing = now()
            try:
                result["stdio_close"] = client.close()
                need(read(check(result["stdio_close"]))["clean"] and not (client.folder / "STATE.json").exists(),
                     "stdio close or read-only connector state failed")
            except Exception:
                errors.append({"stage": "stdio_close", "traceback": traceback.format_exc()})
            result["stdio_close_ns"] = now()-closing
        if host is not None:
            try:
                after = snap(host, "AFTER", folder)
                result["geometry_unchanged"] = before is not None and eng.prior.geokey(before) == eng.prior.geokey(after)
                need(result["geometry_unchanged"], "owned original scene changed")
            except Exception:
                errors.append({"stage": "original_scene_readback", "traceback": traceback.format_exc()})
            closing = now()
            try:
                close = host.close()
                result["GUI_close"] = close
                need(close["status"] == "pass" and close["process_reaped"] and close["forced"] is None
                     and close["exit_code"] == 0 and not close["released_port"]["any_listener"]
                     and close["source_unchanged"] and close["owned_copy_unchanged"]
                     and close["original_addon_unchanged"], "owned Blender lifecycle failed")
                actual = prior.native_request_totals(host)
                result["native_requests"] = actual
                need(actual["business_native_request_count"] ==
                     sum(r["span_counts"]["host.capture"] for r in result["production"].values()),
                     "actual native commands differ from marked host captures")
            except Exception:
                errors.append({"stage": "Blender_close", "traceback": traceback.format_exc()})
            result["GUI_close_ns"] = now()-closing
    result["full_wall_ns"] = now()-start
    result["status"] = "fail" if errors else "pass"
    save(folder / "RESULT.json", result)
    print(folder.parent.name, folder.name, result["status"], flush=True)
    return result


def wire(row, label):
    return row["calls"][label]["wire"]


def read_count(row, label, native, solve):
    evidence = row["production"][label]
    spans = evidence["span_counts"]
    need(spans["host.capture"] == native and spans["observation.surface_nearest"] == solve,
         f"unexpected native or nearest-stage execution in {label}")
    return evidence


def validate_catalog(a, b):
    left, right = [{tool["name"]: tool for tool in read(check(row["catalog"]))} for row in (a, b)]
    need(list(left) == list(right), "visible tools were added, removed, or reordered")
    for name in left:
        if name == OBSERVE:
            a_schema, b_schema = (tools[name]["inputSchema"] for tools in (left, right))
            need(a_schema != b_schema, "strict actual observation schema did not change")
            a_body, b_body = ({k: v for k, v in tools[name].items() if k != "inputSchema"}
                              for tools in (left, right))
            need(a_body == b_body, "extra observation catalog metadata or description changed")
        else:
            need(left[name] == right[name], f"unrelated tool changed: {name}")


def primary(folder, case, editions, gui, support):
    def check_lane(arm):
        def act(client, catalog, calls, place, _host):
            planned = [request("original", case["original_arguments"], expected=arm == "B")]
            if arm == "A":
                planned.append(request("legal", case["valid_arguments"], expected=True))
            dispatch(client, catalog, planned, calls, place, "PRIMARY")
        return lane(folder / arm, arm, editions[arm], case, gui, support, act)

    a, b = [check_lane(arm) for arm in "AB"]
    output = {"status": "fail", "lanes": {r["arm"]: pin(folder / r["arm"] / "RESULT.json") for r in (a, b)}}
    try:
        need(a["status"] == b["status"] == "pass", "a primary lane failed")
        validate_catalog(a, b)
        need(wire(a, "original") is None and not a["calls"]["original"]["schema_valid"]
             and wire(b, "original") is not None and "original" not in a["production"],
             "A must stop at strict client validation while B sends the unmodified request")
        left, right = wire(a, "legal"), wire(b, "original")
        comparison = {}
        for arm, row, label in (("A", a, "legal"), ("B", b, "original")):
            rec = wire(row, label)
            facts = prior.correct(rec, case, editions[arm])
            if case["case_id"] == "C2_partial":
                reason = case["truth"]["expected_unknown_reason"]
                unresolved, = facts["unresolved"]
                need(reason in json.dumps(unresolved), "C2 changed the original unresolved reason")
            evidence = read_count(row, label, 1, 1)
            event = evidence["observation"]
            session = case["original_arguments"]["session_id"]
            need(event["engine_invoked"] and not event["task_work"]["result_cache_hit"]
                 and evidence["explicit_session"] == event["session_id"] == session,
                 "cold query used unexpected cache state or lost its original session")
            comparison[arm] = {"facts": facts, "exact_rank_calls": evidence["exact_rank_calls"],
                               "kernel_calls": evidence["nearest_kernel_calls"],
                               "narrow_phase_pairs": evidence["narrow_phase_pairs"],
                               "work_units": evidence["work_units"], "wire_ns": evidence["wire_ns"],
                               "host_reads": row["native_requests"]["business_native_request_count"],
                               "full_wall_ns": row["full_wall_ns"]}
        need(prior.semantic(left) == prior.semantic(right),
             "full public reply changed (geometry, witness, coverage or another field)")
        for metric in ("exact_rank_calls", "kernel_calls", "narrow_phase_pairs", "work_units", "host_reads"):
            need(comparison["A"][metric] == comparison["B"][metric], f"same cold computation changed {metric}")
        work_a = a["production"]["legal"]["observation"]["task_work"]
        work_b = b["production"]["original"]["observation"]["task_work"]
        need(work_a == work_b, "individual competitor work differs")
        output.update(status="pass", paired=comparison)
    except Exception:
        output["error"] = traceback.format_exc()
    save(folder / "RESULT.json", output)
    return output


def protected(folder, plan, editions, gui, support):
    controls = read(check(plan["controls"]))
    history = [request(f"archived_{i:02}", r["arguments"], "raw-control", tool=r["tool"])
               for i, r in enumerate(controls["historical"], 1)]
    minimal = [request(r["case_id"], r["arguments"], "raw-control", tool=r["tool"])
               for r in controls["minimal"]]
    recovery = read(check(plan["recovery"]))["cases"]
    for row in recovery.values():
        for key in ("receipt", "call_evidence", "raw_app_rx", "raw_host_audit"):
            check(row[key])
    case = next(row for row in plan["cases"] if row["case_id"] == "B02_Obj024")

    def act(client, catalog, calls, path, _host):
        checks = [
            request("conflict_by_case", {**case["original_arguments"], "query": {
                **case["original_arguments"]["query"], "focal_id": case["focal"].swapcase()}}, "raw-control"),
            request("explicit_recovery", recovery["explicit"]["request"]["arguments"], "raw-control", False),
            request("implicit_recovery", recovery["implicit"]["request"]["arguments"], "raw-control", False),
        ]
        dispatch(client, catalog, history + minimal + checks, calls, path, "PRESERVE")
        followups = []
        for mode in ("explicit", "implicit"):
            error = eng.body(calls[mode+"_recovery"]["wire"])
            follow = error["correction"]["by_name"]
            canonical = ({"name": OBSERVE, "arguments": case["valid_arguments"]} if mode == "explicit"
                         else {"name": eng.NEAREST, "arguments": {"target": {"name": case["focal"]}}})
            if mode == "explicit":
                canonical["arguments"] = {
                    **recovery[mode]["request"]["arguments"],
                    "query": {"mode": MODE, "objects": [{"name": case["focal"]}]},
                }
            need(follow == canonical, f"009 emitted different executable {mode} correction")
            followups.append(request(mode + "_consume", follow["arguments"], expected=True, tool=follow["name"]))
        dispatch(client, catalog, followups, calls, path, "CONSUME")
        object_id = eng.body(calls["explicit_consume"]["wire"])["focal"]["id"]
        need(object_id.startswith("blender:") and object_id != case["focal"], "missing true internal ID")
        explicit_id = {**case["valid_arguments"], "query": {"mode": MODE}, "focal_id": object_id}
        legal = [request("legal_top_id", explicit_id, expected=True),
                 request("legal_short_id", {"target": {"id": object_id}}, expected=True, tool=eng.NEAREST)]
        dispatch(client, catalog, legal, calls, path, "VALID_ID")

    a, b = [lane(folder / arm, arm, editions[arm], case, gui, support, act) for arm in "AB"]
    output = {"status": "fail", "lanes": {r["arm"]: pin(folder / r["arm"] / "RESULT.json") for r in (a, b)}}
    try:
        need(a["status"] == b["status"] == "pass", "a protected lane failed")
        validate_catalog(a, b)
        legal_nearest = {"explicit_consume", "implicit_consume", "legal_top_id", "legal_short_id"}
        allowed_host = legal_nearest | {"already_legal"}
        schema_differences = {"different_names", "conflict_by_case"}
        for label in a["calls"]:
            if label in schema_differences:
                need(not a["calls"][label]["schema_valid"] and b["calls"][label]["schema_valid"],
                     f"candidate schema did not pass this structural conflict: {label}")
            elif label not in {"missing_required_session"}:
                need(a["calls"][label]["schema_valid"] == b["calls"][label]["schema_valid"],
                     f"unrelated historical/control schema changed: {label}")
            left, right = wire(a, label), wire(b, label)
            need(prior.semantic(left) == prior.semantic(right), f"historical, conflict or recovery result changed: {label}")
            for arm, row, rec in (("A", a, left), ("B", b, right)):
                read_count(row, label, int(label in allowed_host), int(label in legal_nearest))
                if label in legal_nearest:
                    prior.correct(rec, case, editions[arm])
                elif label == "already_legal":
                    eng.reject(rec, "acquisition_selector_not_found")
                else:
                    eng.reject(rec, NESTED_ERROR if label.endswith("_recovery") else None)
        output.update(status="pass", historical=len(history), minimal=len(minimal),
                      controls_per_arm=len(a["calls"]), structural_conflicts=sorted(schema_differences))
    except Exception:
        output["error"] = traceback.format_exc()
    save(folder / "RESULT.json", output)
    return output


def gui_command(host, directory, label, script):
    rec = host.run(script, timeout_s=30)
    need(rec["response"]["status"] == "success", f"{label} QA failed: {rec['response']}")
    text = rec["response"]["result"]["result"]
    match, = [line.split(":", 1)[1] for line in text.splitlines() if line.startswith("M6_010_SCENE:")]
    metadata = json.loads(match)
    need(metadata["pid"] == host.pid and metadata["main_thread"], "QA did not run on actual Blender main thread")
    save(directory / (label + ".json"), metadata)
    return metadata


SCENE_REPORT = """
import json, os, threading
scene = bpy.context.scene
objects = sorted(((obj.name, obj.name_full, str(obj.library.filepath) if obj.library else '',
                   str(obj.session_uid)) for obj in scene.objects))
print('M6_010_SCENE:'+json.dumps({'scene':scene.name,'objects':objects,'pid':os.getpid(),
      'main_thread':threading.current_thread() is threading.main_thread()}))
"""


def switch_assets(folder, plan, editions, gui, support):
    x1, x2 = (plan["switch"][key] for key in ("X1", "X2"))
    query = arguments(FOCAL)

    def act(client, catalog, calls, path, host):
        original_scene_name = read(path / "BEFORE.json")["scene"]
        request_args = query if "A" == path.name else arguments(FOCAL, repeated=True)
        dispatch(client, catalog, [request("before_switch", request_args, expected=True)],
                 calls, path, "BEFORE_SWITCH")
        copy = host.workspace / "scene_switch_X2.blend"
        shutil.copyfile(check(x2["asset"]), copy)
        need(pin(copy)["sha256"] == x2["asset"]["sha256"], "X2 copy no longer contains the frozen asset")
        switched = gui_command(host, path, "SWITCHED_SCENE", f"""
import bpy
original = bpy.context.scene
with bpy.data.libraries.load({str(copy)!r}, link=True) as (data_from, data_to):
    data_to.objects = data_from.objects
linked_objects = tuple(data_to.objects)
new_scene = bpy.data.scenes.new("HE010 independent current X2")
new_scene.unit_settings.scale_length = original.unit_settings.scale_length
new_scene.frame_set(original.frame_current, subframe=original.frame_subframe)
for obj in linked_objects:
    new_scene.collection.objects.link(obj)
bpy.context.window.scene = new_scene
bpy.context.view_layer.update()
{SCENE_REPORT}
""")
        matches = [r for r in switched["objects"] if r[0] == FOCAL]
        need(len(matches) == 1 and matches[0][2], "switched current name is not from the independent library")
        dispatch(client, catalog, [request("after_switch", request_args, expected=True)],
                 calls, path, "AFTER_SWITCH")
        duplicate = gui_command(host, path, "DUPLICATE_SCENE", f"""
import bpy
local_name = bpy.data.objects.get(({FOCAL!r}, None))
assert local_name is not None and local_name.library is None
bpy.context.scene.collection.objects.link(local_name)
bpy.context.view_layer.update()
{SCENE_REPORT}
""")
        matches = [r for r in duplicate["objects"] if r[0] == FOCAL]
        need(len(matches) == 2 and len({r[2] for r in matches}) == len({r[3] for r in matches}) == 2,
             "duplicate control does not contain two distinct current-scope same-named objects")
        dispatch(client, catalog, [request("ambient_duplicate", request_args, expected=True)],
                 calls, path, "DUPLICATE")
        gui_command(host, path, "ORIGINAL_RESTORED", f"""
import bpy
bpy.context.window.scene = bpy.data.scenes.get({original_scene_name!r})
bpy.context.view_layer.update()
{SCENE_REPORT}
""")
        check(x2["asset"])
        need(pin(copy)["sha256"] == x2["asset"]["sha256"], "linked X2 copy changed")

    a, b = [lane(folder / arm, arm, editions[arm], x1, gui, support, act, eng.prior.loadsnap) for arm in "AB"]
    result = {"status": "fail", "lanes": {r["arm"]: pin(folder / r["arm"] / "RESULT.json") for r in (a, b)}}
    try:
        need(a["status"] == b["status"] == "pass", "one or more scene-switch lanes failed")
        validate_catalog(a, b)
        cross_scene = {}
        for arm, lane_result in (("A", a), ("B", b)):
            facts = {}
            for loaded, label in ((x1, "before_switch"), (x2, "after_switch")):
                rec = wire(lane_result, label)
                source = {**loaded, "truth": {
                    **loaded, "unknown_names": [], "best_known_all": loaded["nearest_all"],
                    "coverage_total": loaded["coverage_total"],
                }}
                fact = prior.correct(rec, source, editions[arm])
                evidence = read_count(lane_result, label, 1, 1)
                need(evidence["explicit_session"] == evidence["observation"]["session_id"] == query["session_id"]
                     and evidence["observation"]["engine_invoked"]
                     and not evidence["observation"]["task_work"]["result_cache_hit"],
                     "same explicit session used an unexpected cached answer")
                facts[label] = fact
            need(facts["before_switch"]["focal"]["id"] != facts["after_switch"]["focal"]["id"],
                 "same display name remained bound to previous object")
            eng.reject(wire(lane_result, "ambient_duplicate"), "acquisition_selector_ambiguous")
            read_count(lane_result, "ambient_duplicate", 1, 0)
            cross_scene[arm] = facts
        for label in ("before_switch", "after_switch", "ambient_duplicate"):
            left, right = wire(a, label), wire(b, label)
            # The identical linked bytes use one different absolute library path per isolated lane.
            if label == "after_switch":
                for arm in "AB":
                    facts = dict(cross_scene[arm][label])
                    for key in ("coverage", "distance_m", "best_known_distance_m", "status", "unit"):
                        need(facts[key] == cross_scene["A"][label][key],
                             f"linked scene parity failed: {key}")
            else:
                need(prior.semantic(left) == prior.semantic(right), f"scene control changed: {label}")
        result.update(status="pass", measured=cross_scene)
    except Exception:
        result["error"] = traceback.format_exc()
    save(folder / "RESULT.json", result)
    return result


def run(attempt):
    frozen = RAW / "FREEZE.json"
    plan = read(frozen)
    for key in ("fixture", "controls", "recovery", "switch_truth", "baseline", "driver", "prior_driver"):
        check(plan[key])
    editions = {"A": eng.install(BASE_PINS), "B": eng.install(CANDIDATE)}
    a, b = editions.values()
    need(a["source_sha256"] == BASE_SOURCE and a["version"] == "9.7.2+k049ne002mm006arg009"
         and b["source_sha256"] != a["source_sha256"] and a["source_file_count"] == b["source_file_count"] == 145
         and a["command_prefix"][0] == b["command_prefix"][0], "unmatched ordinary installations")
    stage = RAW / attempt
    stage.mkdir(exist_ok=False)
    start = now()
    opening = save(stage / "OPEN.json", {"fixture": pin(frozen), "A": a["pin"], "B": b["pin"], "began_ns": start})
    assets = {c["case_id"]: c for c in plan["cases"]} | plan["switch"]
    prior.RAW, prior.CYCLE = RAW, CYCLE
    gui, support = prior.awake_gui(assets)
    outcomes = {}
    for case in plan["cases"]:
        key = case["case_id"]
        outcomes[key] = primary(stage / key, case, editions, gui, support)
    outcomes["protected"] = protected(stage / "protected", plan, editions, gui, support)
    outcomes["scene_identity"] = switch_assets(stage / "scene_identity", plan, editions, gui, support)
    outcome = "pass" if all(value["status"] == "pass" for value in outcomes.values()) else "fail"
    result = save(stage / "RESULT.json", {
        "status": outcome, "opening": opening,
        "outcomes": {key: {"status": value["status"], "receipt": pin(stage / key / "RESULT.json")}
                     for key, value in outcomes.items()},
        "elapsed_ns": now()-start, "new_model_turns": 0,
    })
    print(outcome, result["path"], flush=True)
    return outcome == "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "formal"))
    parser.add_argument("--attempt", default="attempt_001")
    args = parser.parse_args()
    if args.phase == "freeze":
        print(freeze())
        return
    raise SystemExit(0 if run(args.attempt) else 1)


if __name__ == "__main__":
    main()
