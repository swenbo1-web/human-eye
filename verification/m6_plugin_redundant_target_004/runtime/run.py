"""Replay the fixed redundant selector cases over private ordinary production stdio."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import re
import secrets
import sys
import traceback
from time import perf_counter_ns as now


HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parents[1] / "m6_plugin_nearest_guidance_003/relay"
sys.path.insert(0, str(PREVIOUS))
try:
    import qualify as previous
finally:
    sys.path.pop(0)

CYCLE = "M6-PLUGIN-REDUNDANT-TARGET-004"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
FIXTURES = ROOT / "fixtures/FREEZE.json"
CONTROLS = ROOT / "CONTROLS.json"
GATE = ROOT / "RUN_GATE.json"
ADAPTER = HERE.parent / "adapter/relay.py"
e = previous.e
check, read, pin, need = e.check, e.read, e.pin, e.need
previous.HERE, previous.ROOT = ADAPTER.parent, ROOT
e.RAW = RAW
save = e.save
OBSERVE = e.OBSERVE
CASES = ("G508_Target", "B02_Obj014", "B02_Obj024", "X3_Asha886", "C2_partial")
SRC_002 = "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8"


def input_data():
    gate = read(GATE)
    need(gate["status"] == "pass" and check(gate["fixtures"]) == FIXTURES.resolve()
         and check(gate["controls"]) == CONTROLS.resolve()
         and check(gate["candidate"]) == previous.PINS.resolve()
         and check(gate["adapter"]) == ADAPTER.resolve()
         and check(gate["runner"]) == Path(__file__).resolve(), "unbound qualification gate")
    edition = e.install(previous.PINS)
    need(edition["source_sha256"] == SRC_002 and edition["version"] == "9.7.2+k049ne002",
         "wrong fixed ordinary installation")
    cases = {row["case_id"]: row for row in read(FIXTURES)["cases"]}
    controls = read(CONTROLS)
    need(set(cases) == set(CASES) and len(controls["historical"]) == 13 and len(controls["minimal"]) == 5,
         "wrong frozen denominator")
    for case in cases.values():
        for key in ("asset", "native"):
            check(case[key])
        legal = deepcopy(case["original_arguments"])
        removed = legal["query"].pop("focal_id")
        need(removed == case["focal"] and legal == case["valid_arguments"],
             "legal control must remove only query.focal_id")
    return edition, cases, controls


def awake_gui(cases):
    gui, _ = e.prior.api()
    gui.PRIVATE, gui.CYCLE = RAW, CYCLE
    gui.ASSET_SHAS = {value["asset"]["sha256"]: key for key, value in cases.items()}
    support = {key: pin(check(value)) for key, value in read(e.SUPPORT)["support"].items()}
    return gui, support


def snapshot(host, label, folder, case):
    observed = e.prior.loadsnap(host, label, folder)
    expected = read(check(case["native"]))
    schema = ("frame", "subframe", "scale")
    need(all(observed[key] == expected[key] for key in schema), "frozen frame or scale differs")
    actual_meshes = {k: v for k, v in observed["geometry"].items() if v["type"] == "MESH"}
    expected_meshes = {k: v for k, v in expected["geometry"].items() if v.get("type", "MESH") == "MESH"}
    keys = ("local_sha256", "world_sha256", "triangles_sha256", "matrix", "visible", "vertices", "triangles")
    need(set(actual_meshes) == set(expected_meshes) and all(
        all(actual_meshes[name][key] == wanted[key] for key in keys if key in wanted)
        and all(key in wanted for key in ("local_sha256", "triangles_sha256", "matrix"))
        for name, wanted in expected_meshes.items()), "native object or geometry digest differs")
    return observed


def aligned_packets(archive):
    rows = e.entries(archive / "CLOCKS.jsonl")
    directions = ("client_tx", "service_tx", "service_rx", "client_rx")
    grouped = {direction: [] for direction in directions}
    for direction in directions:
        payload = (archive / f"{direction.upper()}.bin").read_bytes()
        offset = 0
        for row in rows:
            if row["direction"] != direction:
                continue
            need(row["offset"] == offset and row["sequence"] == len(grouped[direction]) + 1
                 and row["nbytes"] > 0, "incomplete adapter wire clocks")
            end = offset + row["nbytes"]
            grouped[direction].append((row, payload[offset:end]))
            offset = end
        need(offset == len(payload), "unaccounted relay wire bytes")
    return grouped


def wire(client, business, expected_changes):
    archive = client.archive_dir
    grouped = aligned_packets(archive)
    from_client, to_service = grouped["client_tx"], grouped["service_tx"]
    from_service, to_client = grouped["service_rx"], grouped["client_rx"]
    changed = []
    for (entered, original), (forwarded, service) in zip(from_client, to_service, strict=True):
        need(entered["id"] == forwarded["id"] and entered["method"] == forwarded["method"]
             and entered["at_ns"] <= forwarded["at_ns"] and not entered["modified"],
             "adapter request clocks/identity differ")
        if original != service:
            request = json.loads(original)
            request["params"]["arguments"]["query"].pop("focal_id")
            need(json.loads(service) == request and forwarded["modified"] and entered["method"] == "tools/call",
                 "adapter changed an unapproved request field")
            changed.append(entered["id"])
        else:
            need(not forwarded["modified"], "claimed bytes changed when they did not")
    for (received, production), (sent, original) in zip(from_service, to_client, strict=True):
        need(production == original and not received["modified"] and not sent["modified"]
             and received["id"] == sent["id"] and received["at_ns"] <= sent["at_ns"],
             "adapter changed a production response")
    expected_ids = [business[label]["id"] for label in expected_changes]
    need(changed == expected_ids, "missed or surplus runtime conversion")
    path = archive / "ADAPTATIONS.jsonl"
    receipts = e.entries(path) if path.is_file() else []
    need([rec["id"] for rec in receipts] == expected_ids, "wrong count of conversion receipts")
    for label, rec in business.items():
        key = rec["id"]
        incoming, = [raw for row, raw in from_client if row["id"] == key]
        reply, = [raw for row, raw in to_client if row["id"] == key]
        need(incoming == check(rec["tx"]).read_bytes() and reply == check(rec["rx"]).read_bytes(),
             "unbound ordinary client wire")
    launches = pin(archive / "LAUNCH.json")
    closure = pin(archive / "RESULT.json")
    need(read(check(closure))["clean"], "adapter and installed backend did not close normally")
    calls = {}
    for label, rec in business.items():
        clocks = {direction: next(row for row, _ in pairs if row["id"] == rec["id"])
                  for direction, pairs in grouped.items()}
        calls[label] = {"clocks": clocks, "first_reply_ns": rec["read_ns"] - rec["write_ns"],
                        "incoming_bytes": clocks["client_tx"]["nbytes"], "forwarded_bytes": clocks["service_tx"]["nbytes"],
                        "response_bytes": clocks["client_rx"]["nbytes"],
                        "relay_request_processing_ns": clocks["service_tx"]["at_ns"] - clocks["client_tx"]["at_ns"]}
    return {"archive": str(archive), "launch": launches, "close": closure, "changed_ids": changed,
            "adapter_events": pin(path) if path.is_file() else None, "calls": calls,
            "files": [pin(archive / (name.upper() + ".bin")) for name in grouped] + [pin(archive / "CLOCKS.jsonl")]}




def request_evidence(client, business):
    traces, observations = client.traces()
    proof = {}
    for label, rec in business.items():
        trace = traces[rec["id"]]
        spans = trace["spans"]
        need(trace["annotations"]["delivery"] == "stdio_write_completed", "no actual production delivery")
        events = observations.get(trace["request_id"])
        body = e.decoded(rec)
        if not body.get("isError", True):
            body = e.body(rec)
            need(events is not None and body["trace_id"] == trace["trace_id"]
                 and body["binding"]["scene_revision"] == events["scene_revision"],
                 "successful result is not bound to actual production capture")
        operations = {name: sum(span["name"] == name for span in spans)
                      for name in ("service.observe", "host.capture", "observation.surface_nearest")}
        proof[label] = {"span_counts": operations, "trace": trace, "observation": events,
                        "explicit_session": trace["correlation"].get("session_id")}
    return proof


def native_request_totals(owner):
    stdout = owner.workspace / "GUI.stdout.txt"
    log = stdout.read_text(encoding="utf-8", errors="replace")
    plugin_commands = re.findall(r"^Queued command: ([A-Za-z_]+)\s*$", log, re.MULTILINE)
    connections = re.findall(r"^Connected to client:", log, re.MULTILINE)
    qa = [read(path)["request"]["type"] for path in sorted((owner.workspace / "qa_wire").glob("*.json"))]
    need(len(connections) == len(plugin_commands) and all(plugin_commands.count(key) >= qa.count(key) for key in qa),
         "native stdout and trusted QA socket history do not reconcile")
    return {"native_stdout": pin(stdout), "accepted_socket_connections": len(connections),
            "queued_commands": plugin_commands, "verified_QA_commands": qa,
            "business_native_request_count": len(plugin_commands) - len(qa)}


def semantic(rec):
    decoded = e.normalize(rec)
    body = decoded.get("content", [{}])[0].get("text")
    if isinstance(body, dict) and "binding" in body:
        for dynamically_bound in ("scene_revision", "scene_fingerprint", "document_epoch"):
            body["binding"].pop(dynamically_bound, None)
    return decoded


def equal_distance(x, y):
    return x is not None and y is not None and math.isclose(float(x), float(y), rel_tol=1e-12, abs_tol=1e-12)


def correct(reply, case, edition):
    e.ok(reply)
    truth = case["truth"]
    body = e.body(reply)
    coverage = body["coverage"]
    unresolved = sorted(row["name"] for row in body["unresolved"])
    best = sorted(row["name"] for row in body["best_known_objects"])
    need(body["result_kind"] == "surface_nearest" and body["unit"] == "m"
         and body["focal"]["name"] == case["focal"] and body["execution_authority"] is False
         and body["binding"]["runtime_source_sha256"] == edition["source_sha256"],
         "wrong focal, unit, authority or product identity")
    need(coverage["targets_excluding_focal"] == truth["coverage_total"]
         and coverage["targets_excluding_focal"] == sum(coverage[key] for key in
                                                       ("distance_valid", "strictly_excluded", "unresolved"))
         and unresolved == sorted(truth["unknown_names"]) and coverage["unresolved"] == len(unresolved)
         and best == sorted(truth["best_known_all"]), "wrong coverage, unresolved or known best")
    known_distance = truth.get("best_known_distance_m", truth["distance_m"])
    need(equal_distance(body["best_known_distance_m"], known_distance), "wrong measured best-known distance")
    if unresolved:
        need(body["status"] == "partial" and body["distance_m"] is None and body["nearest_objects"] is None,
             "possible closer unknown was treated as a final nearest answer")
    else:
        need(body["status"] == "complete" and equal_distance(body["distance_m"], truth["distance_m"])
             and sorted(row["name"] for row in body["nearest_objects"]) == sorted(truth["nearest_all"]),
             "wrong complete winners or published distance")
    return {"focal": body["focal"], "unit": body["unit"], "distance_m": body["distance_m"],
            "best_known_distance_m": body["best_known_distance_m"], "status": body["status"],
            "coverage": coverage, "nearest": body["nearest_objects"], "unresolved": body["unresolved"]}


def primary_checks(result, case, lane, edition):
    reply = result["business"]["primary"]
    request = result["production"]["primary"]
    observations = request["observation"]
    expected_reads = int(lane != "stock_original")
    counts = request["span_counts"]
    need(counts["service.observe"] == counts["host.capture"] == counts["observation.surface_nearest"]
         == result["native_requests"]["business_native_request_count"] == expected_reads,
         "service call or actual Blender read count differs")
    if expected_reads:
        expected_session = case["original_arguments"]["session_id"]
        need(observations is not None and observations["engine_invoked"] is True
             and observations["task_work"]["result_cache_hit"] is False
             and request["explicit_session"] == observations["session_id"] == expected_session,
             "ordinary load was cached or explicit session changed")
        result["result_geometry"] = correct(reply, case, edition)
    else:
        need(observations is None, "reject entered production observation")
        e.reject(reply, "query accepts only mode")


def lane(folder, arm, edition, case, requests, expected_changes, gui, support):
    folder.mkdir(parents=True, exist_ok=False)
    start = now()
    result = {"status": "fail", "arm": arm, "asset": case["asset"], "before_lane_ns": start,
              "model_turns": 0, "errors": []}
    host = client = before = None
    try:
        access = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        host = gui.Owned(folder / "native", pin(check(case["asset"])), support, access)
        result["GUI_ready_ns"] = now()
        before = snapshot(host, "BEFORE", folder, case)
        client = previous.Client(folder / "service", host, edition, arm)
        result["catalog"], result["identity"] = client.open()
        need(len(result["catalog"]) == 6
             and {row["name"] for row in result["catalog"]} == e.ORDINARY | {e.NEAREST}, "catalog changed")
        result["ready_for_business_ns"] = now()
        result["business"] = {}
        for label, tool, args in requests:
            need(tool in {e.OBSERVE, e.STATUS}, "unexpected tool in frozen protected workload")
            result["business"][label] = client.tool(label, tool, args)
        result["post_error_ping"] = client.rpc("ping", "ping")
        need(result["post_error_ping"]["reply"]["result"] == {}, "ordinary server did not recover after invalid input")
        result["production"] = request_evidence(client, result["business"])
        result["production_audit"] = pin(client.audit)
    except Exception:
        result["errors"].append({"stage": "launch_or_business", "traceback": traceback.format_exc()})
    finally:
        if client is not None:
            try:
                result["service_closed"] = client.close()
                need(result["service_closed"]["clean"], "adapter or production process remained live")
                result["wire"] = wire(client, result["business"], expected_changes)
            except Exception:
                result["errors"].append({"stage": "stdio_close_or_wire", "traceback": traceback.format_exc()})
        if host is not None:
            try:
                after = snapshot(host, "AFTER", folder, case)
                result["geometry_unchanged"] = before is not None and e.prior.geokey(before) == e.prior.geokey(after)
                need(result["geometry_unchanged"], "owned geometry changed across observation")
            except Exception:
                result["errors"].append({"stage": "native_after", "traceback": traceback.format_exc()})
            try:
                close = host.close()
                result["GUI_closed"] = close
                need(close["status"] == "pass" and close["process_reaped"] and close["forced"] is None
                     and close["released_port"]["any_listener"] is False and close["source_unchanged"]
                     and close["owned_copy_unchanged"] and close["original_addon_unchanged"],
                     "owned Blender exit, endpoint or source-preservation qualification failed")
                result["native_requests"] = native_request_totals(host)
            except Exception:
                result["errors"].append({"stage": "native_close", "traceback": traceback.format_exc()})
    result["status"] = "fail" if result["errors"] else "pass"
    result["ended_ns"] = now()
    result["full_window_ns"] = result["ended_ns"] - start
    return result




def finish_lane(folder, result):
    save(folder / "RESULT.json", result)
    print(folder.parent.name, folder.name, result["status"], flush=True)
    return pin(folder / "RESULT.json")


def run_primary(stage, edition, cases, gui, support):
    output = {}
    lanes = (("stock_original", "A", "original_arguments"),
             ("stock_legal", "A", "valid_arguments"),
             ("adapter_original", "B", "original_arguments"))
    for case_id in CASES:
        case = cases[case_id]
        batch = {}
        for name, arm, payload in lanes:
            folder = stage / case_id / name
            changes = ["primary"] if arm == "B" else []
            result = lane(folder, arm, edition, case, [("primary", OBSERVE, case[payload])], changes, gui, support)
            if result["status"] == "pass":
                try:
                    primary_checks(result, case, name, edition)
                except Exception:
                    result["status"] = "fail"
                    result["errors"].append({"stage": "primary_semantics", "traceback": traceback.format_exc()})
            batch[name] = finish_lane(folder, result)
        receipt = {"lanes": batch, "status": "fail"}
        try:
            stock_bad, stock_good, adapter = (read(check(batch[name])) for name, _, _ in lanes)
            need(all(item["status"] == "pass" for item in (stock_bad, stock_good, adapter)),
                 "one or more cold lanes failed")
            need(stock_bad["catalog"] == stock_good["catalog"] == adapter["catalog"], "ordinary catalogs differ")
            need(semantic(stock_good["business"]["primary"]) == semantic(adapter["business"]["primary"]),
                 "adapted answer differs from legal production answer")
            receipt["status"] = "pass"
        except Exception:
            receipt["comparison_error"] = traceback.format_exc()
        outfile = stage / case_id / "RESULT.json"
        output[case_id] = save(outfile, receipt)
    return output


def run_controls(stage, edition, controls, case, gui, support):
    folder = stage / "protected_controls"
    mapping = [(f"{group}_{index:02}", row)
               for group in ("historical", "minimal") for index, row in enumerate(controls[group], 1)]
    requests = [(label, row["tool"], row["arguments"]) for label, row in mapping]
    catalog = {}
    output = {"status": "fail", "cases": {label: row for label, row in mapping}, "lanes": {}}
    for arm in "AB":
        result = lane(folder / arm, arm, edition, case, requests, [], gui, support)
        output["lanes"][arm] = finish_lane(folder / arm, result)
        catalog[arm] = result
    try:
        a, b = catalog["A"], catalog["B"]
        need(a["status"] == b["status"] == "pass" and a["catalog"] == b["catalog"],
             "control service or catalog mismatch")
        need(a["native_requests"]["business_native_request_count"]
             == b["native_requests"]["business_native_request_count"] == 1,
             "controls reached an unanticipated number of native reads")
        checks = {}
        for label, row in mapping:
            left, right = [result["business"][label] for result in (a, b)]
            need(semantic(left) == semantic(right), "control reply changed: " + row["case_id"])
            if row["case_id"] == "already_legal":
                known = correct(left, case, edition)
                correct(right, case, edition)
                checks[label] = {"classification": "unchanged_success", "correct": known}
            else:
                e.reject(left)
                e.reject(right)
                checks[label] = {"classification": "unchanged_rejection"}
        output.update(status="pass", checks=checks)
    except Exception:
        output["comparison_error"] = traceback.format_exc()
    return save(folder / "RESULT.json", output)


def run():
    edition, cases, controls = input_data()
    stage = RAW / "formal_001"
    stage.mkdir(parents=True, exist_ok=False)
    source = stage / "RUNNER.py"
    source.write_bytes(Path(__file__).read_bytes())
    adapter = stage / "ADAPTER.py"
    adapter.write_bytes(ADAPTER.read_bytes())
    opening = save(stage / "OPEN.json", {"gate": pin(GATE), "began_ns": now(), "model_turns": 0,
                                         "runner_copy": pin(source), "adapter_copy": pin(adapter),
                                         "cold_policy": "one fresh service, explicit original session and "
                                                        "independently opened private Blender per primary lane",
                                         "fixture_order": list(CASES)})
    gui, support = awake_gui(cases)
    primary = run_primary(stage, edition, cases, gui, support)
    protected = run_controls(stage, edition, controls, cases["X3_Asha886"], gui, support)
    ok = all(read(check(ref))["status"] == "pass" for ref in [*primary.values(), protected])
    seal = stage / "RESULT.json"
    save(seal, {"status": "pass" if ok else "fail", "opening": opening, "primary": primary,
                "protected": protected, "model_turns": 0, "ended_ns": now()})
    print(seal, "pass" if ok else "fail", flush=True)
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("formal", "check-inputs"))
    selection = parser.parse_args()
    if selection.phase == "check-inputs":
        edition, cases, controls = input_data()
        print(json.dumps({"verified": True, "source": edition["source_sha256"], "fixture_ids": list(cases),
                          "controls": len(controls["historical"]) + len(controls["minimal"]), "model_turns": 0}))
        return True
    return run()


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

