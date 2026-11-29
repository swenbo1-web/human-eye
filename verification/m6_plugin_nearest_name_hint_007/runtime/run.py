"""Reproduce the archived 006 error and consume 007's returned correction through real stdio."""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction
import importlib.util
import json
import secrets
from pathlib import Path
from time import perf_counter_ns as now
import traceback


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
REUSE = VERIFY / "m6_plugin_redundant_target_004/runtime/run.py"
spec = importlib.util.spec_from_file_location("hint_live_004_helpers", REUSE)
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
e = previous.e
CYCLE = "M6-PLUGIN-NEAREST-NAME-HINT-007"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
ACTIVATION = ROOT.parent / "M6-PLUGIN-006-DESKTOP-ACTIVATION"
DISPLAY = ROOT.parent / "M6-PLUGIN-PAIR-DISPLAY-ENTRY-006"
PLAN = RAW / "LIVE_PLAN.json"
STOCK = RAW / "STOCK.json"
GATE = ROOT / "RUN_GATE.json"
STOCK_SOURCE = "3227b50f63de0af593184e9426b4afb437b879a13379e27e1e0168caac62ec8d"
STOCK_VERSION = "9.7.2+k049ne002mm006"
FROZEN_NAME = "Jin_421"
MISSING = "M6_007_deliberately_absent_object"
STOCK_ERROR = "BlenderHostError: acquisition_object_coverage"
PROD_INSTALL = ACTIVATION / "control/INSTALL.json"
PROD_LAUNCHER = Path(
    "D:/hefe/.human-eye/releases/9.7.2+k049ne002mm006/admin/target_runtime_entry.py")
EARLIER_CATALOG = DISPLAY / "runtime/formal_001/B/RESULT.json"
check, read, pin, need = e.check, e.read, e.pin, e.need
e.RAW, e.CYCLE = ROOT, CYCLE
save = e.save


def stock_identity():
    accepted = read(DISPLAY / "candidate/PINS.json")
    launch = read(PROD_INSTALL)
    prefix = launch["command_prefix"]
    need(Path(prefix[-1]) == PROD_LAUNCHER and pin(PROD_LAUNCHER)["sha256"] == launch["launcher_sha256"]
         and launch["target_build"] == "sha256:" + STOCK_SOURCE
         and launch["source_files_verified"] == 145 and launch["building_performed"] is False
         and launch["wheel"]["sha256"] == accepted["wheel"]["sha256"], "wrong stock release")
    binding = PROD_LAUNCHER.with_name("RUNTIME_BINDING.json")
    need(pin(binding)["sha256"] == launch["binding_sha256"]
         and read(binding)["source_files"] == accepted["source_manifest"], "stock source differs from sealed 006")
    arm = {"source_sha256": STOCK_SOURCE, "version": STOCK_VERSION,
           "site_packages": read(binding)["site_packages"], "command_prefix": prefix,
           "binding": pin(binding), "source_file_count": 145}
    keep = {"arm": arm, "official_installation": pin(PROD_INSTALL),
            "original_006_private_build": pin(DISPLAY / "candidate/PINS.json")}
    ref = save(STOCK, keep)
    e.install(STOCK)
    return ref


def freeze():
    old_plan = DISPLAY / "LIVE_PLAN.json"
    old = read(old_plan)
    native_ref = old["sources"]["native_vertices"]
    native = read(check(native_ref))
    shapes = {key: row["vertices_world"] for key, row in native["objects"].items()}
    xy = {tuple(tuple(vertex[:2]) for vertex in rows) for rows in shapes.values()}
    z = {key: {Fraction(vertex[2]) for vertex in rows} for key, rows in shapes.items()}
    need(len(xy) == 1 and all(len(unique) == 1 for unique in z.values()) and len(z) == 6
         and MISSING not in z, "X1 fixture has nonparallel or unexpected world triangles")
    heights = {name: next(iter(value)) for name, value in z.items()}
    distances = {name: abs(height - heights[FROZEN_NAME])
                 for name, height in heights.items() if name != FROZEN_NAME}
    minimum = min(distances.values())
    winners = sorted(name for name, value in distances.items() if value == minimum)
    need(minimum == Fraction(23, 1024) and winners == ["Palu_276"], "invalid independent X1 minimum")
    prior_bad = ACTIVATION / "desktop/OBSERVE_FOCAL_NAME_ATTEMPT.json"
    report = read(prior_bad)
    rejected = json.loads(report["resp"]["content"][0]["text"])
    request = report["req"]
    need(report["resp"]["isError"] is True and rejected["error"] == STOCK_ERROR
         and request["query"] == {"mode": "surface_nearest"} and request["focal_id"] == FROZEN_NAME
         and request["session_id"] and request["include_image"] is False, "not the original activation failure")
    legal = deepcopy(request)
    del legal["focal_id"]
    legal["query"]["objects"] = [{"name": FROZEN_NAME}]
    focal_id, = [row["object_id"] for row in old["truth"]["stable_objects"] if row["name"] == FROZEN_NAME]
    check(old["case"]["asset"])
    check(old["case"]["native"])
    official = stock_identity()
    return save(PLAN, {
        "case": old["case"], "archive": {"bad_reply": pin(prior_bad), "native_vertices": native_ref,
                                        "display_plan": pin(old_plan), "catalog": pin(EARLIER_CATALOG)},
        "stock": official, "request": request, "old_error_body": rejected,
        "legal_named_request": legal, "known_legitimate_focal_id": focal_id, "absent": MISSING,
        "truth": {"name": FROZEN_NAME, "winners": winners, "distance_m": float(minimum),
                  "exact_m": str(minimum), "each_exact_m": {key: str(value) for key, value in distances.items()},
                  "coverage_total": len(distances)},
        "planned_tool_calls_per_arm": ["display_name_as_id", "corrected_name", "short_name",
                                       "valid_focal_id", "missing_focal_id", "missing_name_selector"],
        "note": "Ordinary baseline uses analyst-known equivalent name selector. Candidate must consume the returned parameters.",
        "model_turns": 0,
    })


def inputs():
    gate = read(GATE)
    need(gate["status"] == "pass" and check(gate["runner"]) == Path(__file__).resolve()
         and check(gate["trial"]) == PLAN.resolve(), "live gate is not bound to eventual trial/runner bytes")
    candidate = check(gate["candidate"])
    offline = check(gate["offline"])
    need(candidate.is_relative_to(ROOT.resolve()) and offline.is_relative_to(ROOT.resolve())
         and read(offline)["status"] == "pass", "candidate or prior evidence is absent")
    plan = read(PLAN)
    a, b = e.install(check(plan["stock"])), e.install(candidate)
    need(a["version"] == STOCK_VERSION and a["source_sha256"] == STOCK_SOURCE
         and b["source_sha256"] != STOCK_SOURCE and b["version"] != STOCK_VERSION
         and all(edition["source_file_count"] == 145 for edition in (a, b)), "wrong A or B source")
    for reference in plan["archive"].values():
        check(reference)
    for field in ("asset", "native"):
        check(plan["case"][field])
    return plan, {"A": a, "B": b}


def read_winner(record, plan, edition):
    e.ok(record)
    body = e.body(record)
    truth = plan["truth"]
    host_source = Path(edition["site_packages"]) / "human_eye_plugin/blender_host.py"
    need(body["binding"]["host_source_sha256"] == pin(host_source)["sha256"]
         and body["binding"]["runtime_source_sha256"] == edition["source_sha256"]
         and body["execution_authority"] is False and body["unit"] == "m" and body["status"] == "complete"
         and body["focal"] == {"name": truth["name"], "id": plan["known_legitimate_focal_id"]}
         and body["distance_m"] == body["best_known_distance_m"] == truth["distance_m"]
         and [obj["name"] for obj in body["nearest_objects"]] == truth["winners"]
         and [obj["name"] for obj in body["best_known_objects"]] == truth["winners"]
         and body["coverage"] == {"targets_excluding_focal": truth["coverage_total"],
                                  "distance_valid": 1, "strictly_excluded": 4, "unresolved": 0}
         and body["unresolved"] == [] and "correction" not in body,
         "successful nearest reply lost original winner/distance/coverage or identity")
    return body


def call_business(client, arm, plan, calls):
    def take(label, name, args):
        calls[label] = client.tool(label, name, deepcopy(args))
        return calls[label]

    bad = take("display_name_as_id", e.OBSERVE, plan["request"])
    e.reject(bad, STOCK_ERROR)
    original = e.body(bad)
    named, short = (
        {"name": e.OBSERVE, "arguments": plan["legal_named_request"]},
        {"name": e.NEAREST, "arguments": {"target": {"name": FROZEN_NAME}}},
    )
    if arm == "A":
        need(original == plan["old_error_body"] and "correction" not in original,
             "006 failed wire changed relative to the original user-facing rejection")
        correction = None
    else:
        corrected_body = dict(original)
        correction = corrected_body.pop("correction")
        need(corrected_body == plan["old_error_body"] and correction["name"] == FROZEN_NAME
             and isinstance(correction["message"], str) and correction["message"]
             and correction["same_session"] == named and correction["default_session"] == short,
             "candidate guidance did not preserve every existing error field or supply exact legal arguments")
        named = correction["same_session"]
        short = correction["default_session"]
    # On B the very next request uses the returned name and arguments as-is.
    take("corrected_name", named["name"], named["arguments"])
    take("short_name", short["name"], short["arguments"])
    take("valid_focal_id", e.OBSERVE, {**plan["request"], "focal_id": plan["known_legitimate_focal_id"]})
    take("missing_focal_id", e.OBSERVE, {**plan["request"], "focal_id": plan["absent"]})
    missing = deepcopy(plan["legal_named_request"])
    missing["query"]["objects"] = [{"name": plan["absent"]}]
    take("missing_name_selector", e.OBSERVE, missing)
    for label, err in (("missing_focal_id", STOCK_ERROR),
                       ("missing_name_selector", "acquisition_selector_not_found")):
        e.reject(calls[label], err)
        need("correction" not in e.body(calls[label]), "a missing target incorrectly received a correction")
    return correction


def take_proof(client, plan, edition, calls):
    rows = {}
    traces, observed = client.traces()
    need(len(traces) == len(calls) and len(observed) == 3,
         "missing or surplus request traces or successful observation events")
    request_ids = set()
    for label, rec in calls.items():
        trace = traces[rec["id"]]
        body = e.body(rec)
        spans = trace["spans"]
        captures = [span for span in spans if span["name"] == "host.capture"]
        solves = [span for span in spans if span["name"] == "observation.surface_nearest"]
        success = not e.decoded(rec)["isError"]
        observation = observed.get(trace["request_id"])
        need(len(captures) == 1 and len(solves) == int(success)
             and trace["annotations"]["delivery"] == "stdio_write_completed"
             and trace["request_id"] not in request_ids, "extra capture, solve, or missing actual stdio delivery")
        request_ids.add(trace["request_id"])
        if success:
            read_winner(rec, plan, edition)
            need(observation and body["trace_id"] == trace["trace_id"]
                 and body["binding"]["scene_revision"] == observation["scene_revision"],
                 "actual Blender observation is not bound to the successful response")
            session = observation["session_id"]
            if label == "short_name":
                need(session.startswith("mcp-") and session != plan["request"]["session_id"],
                     "short tool did not run in service's default session")
            else:
                need(session == plan["request"]["session_id"], "explicit original session lost in follow-up")
            need(trace["correlation"]["session_id"] == session, "request and observation session disagree")
        else:
            need(observation is None and body["automatic_retry"] is False and body["retry_authorized"] is False
                 and body["connector_state_write_attempted"] is False, "failed read retried or changed ledger")
        rows[label] = {"host_captures": len(captures), "nearest_solve_stages": len(solves),
                       "trace": trace, "observation": observation, "body": body,
                       "client_ns": rec["read_ns"] - rec["write_ns"],
                       "request_bytes": rec["tx"]["bytes"], "response_bytes": rec["rx"]["bytes"]}
    return rows


def lane(folder, arm, edition, plan, gui, support):
    folder.mkdir(exist_ok=False, parents=True)
    out = {"status": "fail", "arm": arm, "install": edition["pin"], "errors": [], "calls": {}, "model_turns": 0}
    started = now()
    host = client = before = None
    try:
        window = {"cycle_id": CYCLE, "status": "available", "token": secrets.token_hex(16)}
        host = gui.Owned(folder / "native", plan["case"]["asset"], support, window)
        before = previous.snapshot(host, "BEFORE", folder, plan["case"])
        out["host_ready_ns"] = now()
        client = e.Client(None, folder / "service", host, edition, False)
        out["catalog"], out["identity"] = client.open()
        out["stdio_ready_ns"] = now()
        archived = read(check(plan["archive"]["catalog"]))["catalog"]
        need(out["catalog"] == archived and len(archived) == 6, "ordinary six-tool catalog changed")
        out["returned_correction"] = call_business(client, arm, plan, out["calls"])
        out["proof"] = take_proof(client, plan, edition, out["calls"])
        out["audit"] = pin(client.audit)
        need(not (client.folder / "STATE.json").exists(), "read-only task created action state")
    except Exception:
        out["errors"].append({"phase": "ordinary_direct", "traceback": traceback.format_exc()})
    finally:
        if client is not None:
            try:
                out["service_close"] = client.close()
                need(read(check(out["service_close"]))["clean"], "stdio wrapper or worker did not exit normally")
            except Exception:
                out["errors"].append({"phase": "service_close", "traceback": traceback.format_exc()})
        if host is not None:
            try:
                after = previous.snapshot(host, "AFTER", folder, plan["case"])
                need(before and e.prior.geokey(before) == e.prior.geokey(after), "private X1 geometry changed")
                out["native_geometry_unchanged"] = True
            except Exception:
                out["errors"].append({"phase": "geometry_readback", "traceback": traceback.format_exc()})
            try:
                closed = host.close()
                out["native_close"] = closed
                out["actual_native_reads"] = previous.native_request_totals(host)
                need(closed["process_reaped"] and closed["forced"] is None and closed["exit_code"] == 0
                     and not closed["released_port"]["any_listener"] and closed["source_unchanged"]
                     and closed["owned_copy_unchanged"] and closed["original_addon_unchanged"],
                     "Blender not reaped normally or its source changed")
                need(out["actual_native_reads"]["business_native_request_count"] == len(out["calls"]),
                     "native business reads did not match client request count")
            except Exception:
                out["errors"].append({"phase": "owned_blender_close", "traceback": traceback.format_exc()})
    out["full_window_ns"] = now() - started
    out["status"] = "fail" if out["errors"] else "pass"
    result = save(folder / "RESULT.json", out)
    print(arm, out["status"], flush=True)
    return result


def public_fields(record):
    value = previous.semantic(record)
    body = value["content"][0]["text"]
    # read_winner already binds the actual loaded host hash to each edition.
    if "binding" in body:
        body["binding"].pop("host_source_sha256")
    return value


def run():
    plan, editions = inputs()
    stage = RAW / "formal_001"
    stage.mkdir(parents=True, exist_ok=False)
    gui, support = previous.awake_gui({"X1": plan["case"]})
    gui.PRIVATE, gui.CYCLE = RAW, CYCLE
    order = plan["planned_tool_calls_per_arm"]
    opened = save(stage / "OPEN.json", {"runner": pin(Path(__file__)), "helper": pin(REUSE),
                                         "gate": pin(GATE), "trial": pin(PLAN), "started_ns": now(),
                                         "planned_calls_per_arm": order, "metadata": {
                                             arm: entry["pin"] for arm, entry in editions.items()}})
    lanes = {arm: lane(stage / arm, arm, edition, plan, gui, support) for arm, edition in editions.items()}
    result = {"status": "fail", "arms": lanes, "opening": opened, "model_turns": 0,
              "requested_read_calls": 2 * len(order)}
    try:
        a, b = (read(check(ref)) for ref in lanes.values())
        need(a["status"] == b["status"] == "pass" and list(a["calls"]) == list(b["calls"]) == order,
             "one or more actual lanes or frozen calls failed")
        for label in order:
            ac, bc = a["calls"][label], b["calls"][label]
            need(check(ac["tx"]).read_bytes() == check(bc["tx"]).read_bytes(),
                 "B's direct follow-up differs from the A legal control")
            if label != "display_name_as_id":
                need(public_fields(ac) == public_fields(bc), "existing public field changed: " + label)
        correction_req = read(check(b["calls"]["corrected_name"]["tx"]))
        need(correction_req["params"] == b["returned_correction"]["same_session"]
             and int(b["calls"]["display_name_as_id"]["id"]) + 1 == int(b["calls"]["corrected_name"]["id"]),
             "candidate did not consume actual corrective request immediately")
        result.update(status="pass", first_error_source_read_count=1, correction_source_read_count=1,
                      intervening_reads=0, intervening_directory_reads=0, directory_reads_in_both_lanes=0,
                      completed_business_calls=2 * len(order), six_tool_catalog_unchanged=True, combined_read_ns={
                          arm: sum(item["client_ns"] for item in lane_doc["proof"].values())
                          for arm, lane_doc in (("A", a), ("B", b))})
    except Exception:
        result["comparison_failure"] = traceback.format_exc()
    result["ended_ns"] = now()
    path = stage / "RESULT.json"
    save(path, result)
    print(path, result["status"], flush=True)
    return result["status"] == "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "check-inputs", "formal"))
    phase = parser.parse_args().phase
    if phase == "freeze":
        print(freeze(), flush=True)
        return True
    if phase == "check-inputs":
        _, editions = inputs()
        print([edition["source_sha256"] for edition in editions.values()], flush=True)
        return True
    return run()


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)