"""Freeze and run the two ordinary direct-stdio X1 display-entry lanes."""

from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction
import importlib.util
from pathlib import Path
import secrets
from time import perf_counter_ns as now
import traceback


HERE = Path(__file__).resolve().parent
REUSE = HERE.parents[1] / "m6_plugin_redundant_target_004/runtime/run.py"
spec = importlib.util.spec_from_file_location("display_entry_replay_helpers", REUSE)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
e = prior.e
check, read, pin, need = e.check, e.read, e.pin, e.need
CYCLE = "M6-PLUGIN-PAIR-DISPLAY-ENTRY-006"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
PLAN = ROOT / "LIVE_PLAN.json"
GATE = ROOT / "RUN_GATE.json"
STOCK = ROOT.parent / "M6-PLUGIN-NEAREST-ENTRY-002/candidate/PINS.json"
STOCK_RECEIPT = STOCK.parent.parent / "qualify/attempt_001/X3/service/candidate/RESULT.json"
PREVIOUS = ROOT.parent / "M6-PLUGIN-PAIR-DISPLAY-005"
NAMES = ("Jin_421", "Nori_847")
STOCK_SOURCE = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"
e.RAW = ROOT
e.CYCLE = CYCLE
save = e.save


def freeze():
    fixture_path = PREVIOUS / "fixtures/FREEZE.json"
    fixture = read(fixture_path)
    case, = [row for row in fixture["cases"] if row["case_id"] == "X1_pair"]
    truth_path = check(fixture["truth"])
    truth, = [row for row in read(truth_path)["cases"] if row["case_id"] == "X1_pair"]
    sealed_path = PREVIOUS / "runtime/formal_001/SEALED_ANSWERS.json"
    stock_slot = read(check(read(sealed_path)["slots"][0]))
    need((stock_slot["slot"], stock_slot["arm"], stock_slot["case_id"]) == ("s01", "A", "X1_pair"),
         "005 stock request changed")
    call_path = check(stock_slot["call_evidence"])
    call_doc = read(call_path)
    call, = call_doc["operational_relay_calls"]
    request = call["request"]["params"]
    body, = [row["body"] for item in call_doc["calls"] for row in item["body_trace_pairs"]
             if row["body"].get("result_kind") == "task_query"]
    value = body["facts"]["surface_proximity"]["value"]
    witness = value["nearest_witness"]
    native_path = check(truth["proof"]["native_reopen"])
    native = read(native_path)
    exact = Fraction(truth["exact_squared_m"])
    gap = sum((Fraction(y) - Fraction(x)) ** 2 for x, y in zip(witness["a"], witness["b"], strict=True))
    need(gap == exact == Fraction(value["distance_m"]) ** 2 and value["distance_m"] == 0.31640625,
         "frozen archived witness did not attain the independent distance")
    need(all(witness[key] in native["objects"][name]["vertices_world"] for key, name in zip(("a", "b"), NAMES)),
         "frozen witness is not on both original native surfaces")
    args = request["arguments"]
    expected = {"include_image": False, "query": {"mode": "task",
                "objects": [{"name": name} for name in NAMES], "requested_facts": ["surface_proximity"]},
                "response_detail": "full"}
    need(request["name"] == e.OBSERVE and args == expected and args == call_doc["calls"][0]["arguments"],
         "005 baseline and source actual tool arguments differ")
    for key in ("asset", "native"):
        check(case[key])
    archive = read(STOCK_RECEIPT)
    need(archive["status"] == "pass" and len(archive["catalog"]) == 6, "archive ordinary catalog invalid")
    return save(PLAN, {"case": {key: case[key] for key in ("case_id", "asset", "native")}, "arguments": args,
                       "truth": {"names": list(NAMES), "distance_m": value["distance_m"], "distance_mm": 316.40625,
                                 "witness": witness, "exact_squared_m": str(exact), "pair_order": body["pair_order"],
                                 "stable_objects": body["binding"]["objects"]},
                       "installed_A": pin(STOCK), "stock_ordinary_catalog_receipt": pin(STOCK_RECEIPT),
                       "sources": {"fixtures_005": pin(fixture_path), "truth_005": pin(truth_path),
                                   "native_vertices": pin(native_path), "formal_seal": pin(sealed_path),
                                   "actual_call_evidence": pin(call_path)},
                       "model_turns": 0, "repeat": "repeat the identical arguments on the same open stdio service"})


def inputs():
    gate = read(GATE)
    need(gate["status"] == "pass" and check(gate["trial"]) == PLAN.resolve()
         and check(gate["runner"]) == Path(__file__).resolve(), "actual live gate is unbound")
    candidate_path = check(gate["candidate"])
    offline = check(gate["offline"])
    need(all(path.is_relative_to(ROOT.resolve()) for path in (candidate_path, offline)),
         "input escaped private 006 run")
    need(read(offline)["status"] == "pass", "offline source and scope qualification absent")
    plan = read(PLAN)
    a, b = e.install(check(plan["installed_A"])), e.install(candidate_path)
    need(a["source_sha256"] == STOCK_SOURCE and a["version"] == "9.7.2+k049ne002"
         and b["source_sha256"] != STOCK_SOURCE and b["version"] == "9.7.2+k049ne002mm006",
         "wrong stock or new actual ordinary installation")
    for key in ("asset", "native"):
        check(plan["case"][key])
    for ref in plan["sources"].values():
        check(ref)
    return plan, {"A": a, "B": b}


def state_sample(client):
    target = client.folder / "STATE.json"
    return {"state": pin(target) if target.is_file() else None,
            "state_lock_present": (client.folder / "STATE.json.lock").is_file()}


def cache_source_scope(stage, editions):
    sources = {
        "live_service.py": ("def _observe_task(", "result, hit = context.result(key, lambda: task_result(",
                            "work['result_cache_hit'] = hit", "engine_invoked=(work['exact_pair_count'] > 0"),
        "read_context.py": ("def result(self, key, compute,", "self._results.move_to_end(key)",
                            "return copy.deepcopy(cached), True", "self._results[key] = value"),
        "task_query.py": ("def _surface_pair_measurement(", "diagnostics['surface_pair_count'] += 1",
                          "result, diagnostics['surface_pair_cache_hit'] = cache.pair_measurement("),
        "scene_cache.py": ("def pair_measurement(", "self._measurements.move_to_end(key)",
                           "self._measurements[key] = (encoded, elapsed_ms)"),
    }
    records = {}
    for name, markers in sources.items():
        files = {arm: Path(edition["site_packages"]) / "human_eye_plugin" / name for arm, edition in editions.items()}
        data = {arm: pin(path) for arm, path in files.items()}
        need(data["A"]["sha256"] == data["B"]["sha256"], "cache source differs across installed versions")
        lines = files["A"].read_text(encoding="utf-8").splitlines()
        anchors = {marker: [number for number, text in enumerate(lines, 1) if marker in text]
                   for marker in markers}
        need(all(anchors.values()), "installed cache branch anchors missing")
        records[name] = {"installed_file_pins": data, "exact_line_matches": anchors}
    display = Path(editions["B"]["site_packages"]) / "human_eye_plugin/live_spatial_mcp.py"
    lines = display.read_text(encoding="utf-8").splitlines()
    wire_anchors = {marker: [number for number, text in enumerate(lines, 1) if marker in text]
                    for marker in ("def _pair_distance_display(", "displayed = _pair_distance_display(value, query)",
                                   "result = _tool_result(displayed,")}
    need(all(wire_anchors.values()), "ordinary output display branch anchors missing")
    return save(stage / "CACHE_SOURCE_PATH.json", {
        "stock_and_candidate_shared": records, "display_output_only": {"source": pin(display), "lines": wire_anchors},
        "live_audit_fields": ["result_cache_hit", "surface_pair_count", "surface_pair_cache_hit", "engine_invoked"],
        "observability": "No in-process cache mutation counter is available. Cold result insertion and repeat bypass "
                         "of the compute closure are inferred from actual hit/miss plus identical source. Repeat "
                         "retains the original LRU touch. Durable STATE absence is a separate observation.",
    })


def reply_proof(record, plan, edition, display, label, traces, observed):
    e.ok(record)
    result = e.decoded(record)
    body = e.body(record)
    truth = plan["truth"]
    fact = body["facts"]["surface_proximity"]
    value = fact["value"]
    binding = body["binding"]
    trace = traces[record["id"]]
    observation = observed[trace["request_id"]]
    need(body["result_kind"] == "task_query" and body["unit"] == "m" and body["execution_authority"] is False
         and body["pair_order"] == truth["pair_order"] and binding["objects"] == truth["stable_objects"]
         and binding["source"] == "blender" and binding["capture_scope"] == "selected_objects"
         and binding["candidate_count"] == 6 and binding["selected_count"] == 2
         and binding["runtime_source_sha256"] == edition["source_sha256"],
         "wrong pair geometry binding, unit, authority or actual generation")
    need(fact["status"] == "measured" and value["distance_m"] == truth["distance_m"]
         and value["nearest_witness"] == truth["witness"], "actual X1 distance or world witnesses changed")
    need(("distance_mm" in value) is display, "display field absent or present on wrong arm")
    if display:
        need(value["distance_mm"] == truth["distance_mm"], "wrong displayed millimetres")
    need(all(block["type"] == "text" for block in result["content"]), "unexpected rendering output")
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        need(structured["facts"]["surface_proximity"]["value"] == value,
             "model-visible structured and text representations disagree")
    need(body["trace_id"] == trace["trace_id"] == observation["trace_id"]
         and binding["scene_revision"] == observation["scene_revision"]
         and trace["correlation"]["session_id"] == observation["session_id"]
         and trace["annotations"]["delivery"] == "stdio_write_completed",
         "reply or source does not bind actual production delivery")
    spans = trace["spans"]
    captures = [span for span in spans if span["name"] == "host.capture"]
    geometry = [span for span in spans if span["name"] == "observation.task_facts"]
    encodes = [span for span in spans if span["name"] == "mcp.content_encode"]
    need(len(captures) == len(geometry) == len(encodes) == 1
         and trace["annotations"]["include_image"] is False
         and trace["annotations"]["mcp_native_image_block_count"] == 0
         and not trace["image_events"] and trace["annotations"]["service_image_present"] is False,
         "additional capture, geometry, or render path")
    hit = label == "repeat"
    work = observation["task_work"]
    pair_cache_side_count = work.get("surface_pair_count")
    need(work["result_cache_hit"] is hit and observation["engine_invoked"] is (not hit)
         and pair_cache_side_count == int(not hit), "unexpected engine or resident result cache behavior")
    closure_time = record["read_ns"]
    return {"reply_body": body, "trace": trace, "observation": observation,
            "first_reply_ns": closure_time - record["write_ns"],
            "payload_bytes": {"request": record["tx"]["bytes"], "response": record["rx"]["bytes"]},
            "window_ns": [record["write_ns"], closure_time],
            "capture_ns": captures[0]["duration_ns"], "geometry_stage_ns": geometry[0]["duration_ns"],
            "content_encode_ns": encodes[0]["duration_ns"]}




def semantic(record):
    result = e.normalize(record)
    body = result["content"][0]["text"]
    for field in ("scene_revision", "scene_fingerprint"):
        body["binding"].pop(field, None)
    body["facts"]["surface_proximity"]["value"].pop("distance_mm", None)
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        structured.pop("trace_id", None)
        for field in ("scene_revision", "scene_fingerprint", "runtime_source_sha256"):
            structured["binding"].pop(field, None)
        structured["facts"]["surface_proximity"]["value"].pop("distance_mm", None)
    return result


def lane(folder, arm, edition, plan, gui, support):
    folder.mkdir(parents=True, exist_ok=False)
    began = now()
    case = plan["case"]
    outcome = {"status": "fail", "arm": arm, "errors": [], "model_turns": 0, "began_ns": began,
               "install": edition["pin"], "asset": case["asset"], "calls": {}, "proof": {}}
    host = client = before = None
    try:
        token = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        host = gui.Owned(folder / "native", pin(check(case["asset"])), support, token)
        outcome["GUI_ready_ns"] = now()
        before = prior.snapshot(host, "BEFORE", folder, case)
        service_start = now()
        client = e.Client(None, folder / "service", host, edition, False)
        outcome["catalog"], outcome["identity"] = client.open()
        outcome["service_ready_ns"] = now()
        outcome["startup_handshake_ns"] = outcome["service_ready_ns"] - service_start
        launch = read(client.folder / "LAUNCH.json")
        need(launch["no_intermediary_relay"] is True
             and launch["argv"] == [*edition["command_prefix"], "serve", "--config", str(client.folder / "CONFIG.json")],
             "ordinary stock stdio is not directly launched")
        archived_catalog = read(check(plan["stock_ordinary_catalog_receipt"]))["catalog"]
        need(outcome["catalog"] == archived_catalog, "direct catalog differs from the original six tools")
        outcome["state_after_open"] = state_sample(client)
        expected = deepcopy(plan["arguments"])
        for label in ("cold", "repeat"):
            outcome["calls"][label] = client.tool(label, e.OBSERVE, deepcopy(expected))
            outcome["state_after_" + label] = state_sample(client)
        traces, observed = client.traces()
        need(len(traces) == len(observed) == 2, "extra production calls or observation events")
        for label, record in outcome["calls"].items():
            outcome["proof"][label] = reply_proof(record, plan, edition, arm == "B", label, traces, observed)
        cold, repeat = outcome["proof"]["cold"], outcome["proof"]["repeat"]
        a, b = cold["observation"], repeat["observation"]
        need(a["session_id"] == b["session_id"] and a["session_id"].startswith("mcp-")
             and a["scene_revision"] == b["scene_revision"] and a["trace_id"] != b["trace_id"]
             and a["request_id"] != b["request_id"], "default session or trace lineage differs on repeat")
        need(semantic(outcome["calls"]["cold"]) == semantic(outcome["calls"]["repeat"]),
             "ordinary repeat changed original business data")
        audit = e.entries(client.audit)
        need(all(row["event"] in {"request_trace", "observe"} for row in audit),
             "unexpected installed service operation")
        outcome["audit"] = pin(client.audit)
    except Exception:
        outcome["errors"].append({"stage": "setup_or_reads", "error": traceback.format_exc()})
    finally:
        if client is not None:
            try:
                started = now()
                outcome["service_close"] = client.close()
                close = read(check(outcome["service_close"]))
                outcome["service_close_ns"] = now() - started
                need(close["clean"], "service wrapper or interpreter did not exit with code zero")
                outcome["state_after_close"] = state_sample(client)
                need(all(sample["state"] is None and not sample["state_lock_present"] for key, sample in outcome.items()
                         if key.startswith("state_after_")), "read-only path touched durable action state")
            except Exception:
                outcome["errors"].append({"stage": "service_cleanup", "error": traceback.format_exc()})
        if host is not None:
            try:
                after = prior.snapshot(host, "AFTER", folder, case)
                outcome["native_unchanged"] = before is not None and e.prior.geokey(before) == e.prior.geokey(after)
                need(outcome["native_unchanged"], "private native geometry changed")
            except Exception:
                outcome["errors"].append({"stage": "scene_after", "error": traceback.format_exc()})
            try:
                close = host.close()
                outcome["GUI_closed"] = close
                need(close["process_reaped"] and close["forced"] is None and close["exit_code"] == 0
                     and close["released_port"]["any_listener"] is False and close["source_unchanged"]
                     and close["owned_copy_unchanged"] and close["original_addon_unchanged"], "owned Blender cleanup failed")
                outcome["actual_blender_reads"] = prior.native_request_totals(host)
                need(outcome["actual_blender_reads"]["business_native_request_count"] == 2,
                     "actual isolated Blender saw additional or missing business reads")
            except Exception:
                outcome["errors"].append({"stage": "GUI_cleanup_or_read_counts", "error": traceback.format_exc()})
    outcome["ended_ns"] = now()
    outcome["full_window_ns"] = outcome["ended_ns"] - began
    outcome["status"] = "fail" if outcome["errors"] else "pass"
    result = save(folder / "RESULT.json", outcome)
    print(arm, outcome["status"], flush=True)
    return result


def run():
    plan, editions = inputs()
    stage = RAW / "formal_001"
    stage.mkdir(parents=True, exist_ok=False)
    source = stage / "RUNNER.py"
    source.write_bytes(Path(__file__).read_bytes())
    cache_proof = cache_source_scope(stage, editions)
    opened = save(stage / "OPEN.json", {"source": pin(source), "imported": pin(REUSE), "gate": pin(GATE),
                                        "trial": pin(PLAN), "cache_source_scope": cache_proof,
                                        "started_ns": now(), "inputs": {
                                            arm: edition["pin"] for arm, edition in editions.items()}, "model_turns": 0})
    gui, _ = e.prior.api()
    gui.PRIVATE, gui.CYCLE = RAW, CYCLE
    gui.ASSET_SHAS = {plan["case"]["asset"]["sha256"]: "X1_pair"}
    support = {key: pin(check(value)) for key, value in read(e.SUPPORT)["support"].items()}
    lanes = {arm: lane(stage / arm, arm, editions[arm], plan, gui, support) for arm in "AB"}
    a, b = (read(check(ref)) for ref in lanes.values())
    result = {"status": "fail", "opening": opened, "arms": lanes, "model_turns": 0,
              "planned_business_calls": 4}
    try:
        need(a["status"] == b["status"] == "pass", "one or more direct entrance arms failed")
        need(a["catalog"] == b["catalog"], "ordinary tool catalog changed")
        lengths = {}
        for label in ("cold", "repeat"):
            ma, mb = a["proof"][label], b["proof"][label]
            need(semantic(a["calls"][label]) == semantic(b["calls"][label]), "original geometric or business field changed")
            need(ma["payload_bytes"]["request"] == mb["payload_bytes"]["request"]
                 and check(a["calls"][label]["tx"]).read_bytes() == check(b["calls"][label]["tx"]).read_bytes(),
                 "direct request bytes differ across versions")
            lengths[label] = mb["payload_bytes"]["response"] - ma["payload_bytes"]["response"]
            need(lengths[label] > 0 and ma["observation"]["task_work"] == mb["observation"]["task_work"],
                 "display altered exact calculation or cache counters")
        result.update(status="pass", first_repeat_reply_byte_delta=lengths, measured_business_calls=4,
                      added_blender_reads=0, added_engine_solves=0, durable_state_created=False)
    except Exception:
        result["comparison_failure"] = traceback.format_exc()
    result["ended_ns"] = now()
    target = stage / "RESULT.json"
    save(target, result)
    print(target, result["status"], flush=True)
    return result["status"] == "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "check-inputs", "formal"))
    args = parser.parse_args()
    if args.phase == "freeze":
        print(freeze(), flush=True)
        return True
    if args.phase == "check-inputs":
        plan, arms = inputs()
        print("ready", plan["case"]["case_id"], *(edition["source_sha256"] for edition in arms.values()), flush=True)
        return True
    return run()


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

