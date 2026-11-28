"""Run the fixed four-pair Pro batch with a display-only millimetres relay."""

from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import re
import traceback


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "m6_plugin_nearest_guidance_003/runtime/run.py"
spec = importlib.util.spec_from_file_location("pair_display_prior_runner", SOURCE)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)

entry, r1, previous = prior.entry, prior.r1, prior.previous
check, need, pin, read, save, NOW = prior.check, prior.need, prior.pin, prior.read, prior.save, prior.NOW
CYCLE = "M6-PLUGIN-PAIR-DISPLAY-005"
ROOT = Path("D:/HumanEye/runs") / CYCLE
RAW = ROOT / "runtime"
TRIAL = ROOT / "TRIAL_PLAN.json"
GATE = ROOT / "FORMAL_RUN_GATE.json"
RELAY = HERE.parent / "relay/relay.py"
prior.CYCLE, prior.ROOT, prior.RAW = CYCLE, ROOT, RAW
prior.TRIAL, prior.GATE, prior.RELAY = TRIAL, GATE, RELAY
prior.CASE_ORDER = ("X1_pair", "B02_pair", "G508_pair", "X3_pair")
prior.ARM_ORDER = ("AB", "BA", "BA", "AB")
prior_archive_turn = prior.archive_turn


def qualification(folder, edition):
    folder.mkdir(parents=True, exist_ok=False)
    mine, transport = folder / "RUNNER.py", folder / "RELAY.py"
    mine.write_bytes(Path(__file__).read_bytes())
    transport.write_bytes(RELAY.read_bytes())
    aggregate = {"status": "fail", "science_invocations": 0, "blender_started": 0,
                 "source": pin(Path(__file__)), "reused_runner": pin(SOURCE),
                 "relay_source": pin(RELAY), "cli": pin(r1.old_app.CLI), "candidate": pin(entry.CANDIDATE),
                 "sides": {}, "archived_sources": [pin(mine), pin(transport)]}
    catalog = {}
    for arm in "AB":
        side = folder / arm
        work = side / "work"
        work.mkdir(parents=True)
        data = {"status": "fail", "arm": arm, "science_invocations": 0, "blender_started": 0}
        app = None
        try:
            link = prior.make_link(side, arm, edition, ("127.0.0.1", 9))
            app = r1.App(side, work, link)
            catalog[arm] = prior.app_session(app, side, work, link, data, edition)
            data["status"] = "pass"
        except Exception:
            data["failure"] = traceback.format_exc()
        finally:
            if app is not None:
                try:
                    prior.finish_app(side, app, edition, data)
                except Exception:
                    data["status"] = "fail"
                    data["closure_error"] = traceback.format_exc()
            save(side / "RESULT.json", data)
            aggregate["sides"][arm] = pin(side / "RESULT.json")
    try:
        need(all(read(check(side))["status"] == "pass" for side in aggregate["sides"].values()),
             "actual app-server qualification failed")
        reference = read(prior.DIRECT_002)
        need(reference["status"] == "pass" and check(reference["installed"]) == entry.CANDIDATE.resolve(),
             "wrong fixed original catalog")
        base = read(check(reference["catalog"]))
        need(catalog["A"] == catalog["B"] == base, "actual catalog differs from original six full definitions")
        file = folder / "CATALOGS.json"
        save(file, catalog)
        aggregate.update(status="pass", catalogs=pin(file), direct_catalog=reference["catalog"])
    except Exception:
        aggregate["failure"] = traceback.format_exc()
    save(folder / "RESULT.json", aggregate)
    print(folder / "RESULT.json", aggregate["status"], flush=True)
    return aggregate["status"] == "pass"


def packet_stream(folder, clocks, direction):
    path = folder / f"{direction.upper()}.bin"
    payload = path.read_bytes()
    offset = 0
    records = []
    for row in clocks:
        if row["direction"] != direction:
            continue
        size = row["nbytes"]
        need(size > 0 and row["offset"] == offset and row["sequence"] == len(records) + 1,
             "relay clock has gap or duplicate")
        records.append((row, payload[offset:offset + size]))
        offset += size
    need(offset == len(payload), "relay clock does not cover captured packet bytes")
    return records


def body_paths(result):
    if not isinstance(result, dict):
        return {}
    bodies = {}
    for i, content in enumerate(result.get("content", [])):
        if content.get("type") != "text":
            continue
        try:
            data = json.loads(content["text"])
        except (TypeError, ValueError):
            continue
        if isinstance(data, dict):
            bodies[f"content.{i}.text"] = data
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        bodies["structuredContent"] = structured
    return bodies


def measurement(body):
    value = body.get("facts", {}).get("surface_proximity", {}).get("value")
    return value if isinstance(value, dict) and "distance_m" in value else None


def stripped(result):
    copy = deepcopy(result)
    values = {}
    for path, body in body_paths(copy).items():
        value = measurement(body)
        if value is None or "distance_mm" not in value:
            continue
        values[path] = {"distance_m": value["distance_m"], "distance_mm": value.pop("distance_mm"),
                        "trace_id": body.get("trace_id")}
        if path == "structuredContent":
            copy["structuredContent"] = body
        else:
            copy["content"][int(path.split(".")[1])]["text"] = body
    for key, body in body_paths(result).items():
        if key.startswith("content.") and key not in values:
            copy["content"][int(key.split(".")[1])]["text"] = body
    return copy, values


def forward_record(endpoint, start_ns, client_tools, arm):
    clock_path = endpoint / "CLOCKS.jsonl"
    clock = [json.loads(line) for line in clock_path.read_bytes().splitlines()]
    incoming, outgoing, upstream, downstream = (packet_stream(endpoint, clock, direction)
                                                for direction in ("client_tx", "service_tx", "service_rx", "client_rx"))
    request = {}
    for (received, original), (forwarded, real) in zip(incoming, outgoing, strict=True):
        need(original == real and received["id"] == forwarded["id"] and not received["modified"]
             and not forwarded["modified"] and received["at_ns"] <= forwarded["at_ns"],
             "request changed between app and ordinary service")
        if received["method"] == "tools/call" and received["at_ns"] >= start_ns:
            request[received["id"]] = (received, forwarded, json.loads(original))
    changes, reads = [], []
    for (received, original), (sent, real) in zip(upstream, downstream, strict=True):
        key = received["id"]
        need(key == sent["id"] and received["at_ns"] <= sent["at_ns"] and not received["modified"],
             "production response and actual forwarding do not pair")
        need((original != real) == sent["modified"], "invalid packet change mark")
        if key not in request:
            need(original == real, "reply outside formal request changed")
            continue
        entered, forwarded, args = request[key]
        stock, visible = json.loads(original), json.loads(real)
        delivery = {"request": args, "relay_id": key, "client_request_ns": entered["at_ns"],
                    "production_request_ns": forwarded["at_ns"],
                    "production_reply_ns": received["at_ns"], "to_client_ns": sent["at_ns"],
                    "request_bytes": entered["nbytes"],
                    "original_bytes": len(original), "client_bytes": len(real),
                    "eligible_display_forwarded": False, "model_received_new_field": False}
        if original != real:
            query = args["params"]["arguments"].get("query", {})
            roles = query.get("objects", [])
            need(arm == "B" and args["params"]["name"] == "human_eye_scene_observe"
                 and query.get("mode") == "task" and len(roles) == 2
                 and all(isinstance(role, dict) and isinstance(role.get("name"), str) for role in roles),
                 "display change outside named two-object observation")
            raw_copy, originally_added = stripped(stock["result"])
            visible_copy, display = stripped(visible["result"])
            need(raw_copy == visible_copy and display and not originally_added,
                 "display differs in content outside distance_mm")
            need(len({(row["distance_m"], row["distance_mm"]) for row in display.values()}) == 1,
                 "model-facing measurements disagree")
            raw_trace_ids = {row["trace_id"] for row in display.values() if row["trace_id"]}
            matched = []
            for candidate in client_tools:
                candidate_result = candidate["item"].get("result")
                if candidate_result is None:
                    continue
                _, candidate_display = stripped(candidate_result)
                if not candidate_display:
                    continue
                if {row["trace_id"] for row in candidate_display.values() if row["trace_id"]} != raw_trace_ids:
                    continue
                if all(path in candidate_display and candidate_display[path] == value for path, value in display.items()):
                    matched.append({"id": candidate["item"]["id"], "closed_ns": candidate["closed_ns"],
                                    "display": candidate_display})
            need(len(matched) <= 1, "app item identities ambiguous")
            delivery.update(eligible_display_forwarded=True, model_received_new_field=bool(matched),
                            actual_app_items=matched, displayed=display, source_trace_ids=sorted(raw_trace_ids))
            changes.append(key)
        reads.append(delivery)
    change_path = endpoint / "DISPLAY_CHANGES.jsonl"
    evidence = [json.loads(line) for line in change_path.read_bytes().splitlines()] if change_path.is_file() else []
    need([row["id"] for row in evidence] == changes, "display receipt IDs differ from actual wire")
    return {"relay": endpoint.name, "clocks": pin(clock_path), "display_ids": changes,
            "display_change_evidence": pin(change_path) if change_path.is_file() else None, "reads": reads}




def archive_turn(folder, receipt, edition):
    prior_archive_turn(folder, receipt, edition)
    turn, = receipt["turns"]
    endpoints = sorted((folder / "relay").glob("relay_*"))
    files = []
    if turn["posted_ns"] is not None:
        for endpoint in endpoints:
            files.append(forward_record(endpoint, turn["posted_ns"], turn["tools"], receipt["arm"]))
    report = folder / "turn_1/DISPLAY_EVIDENCE.json"
    reads = [item for file in files for item in file["reads"]]
    save(report, {"arm": receipt["arm"], "relays": files, "actual_relay_calls": len(reads),
                  "actual_display_forwarded": sum(row["eligible_display_forwarded"] for row in reads),
                  "actual_app_received_display": sum(row["model_received_new_field"] for row in reads),
                  "added_client_wire_bytes": sum(row["client_bytes"] - row["original_bytes"] for row in reads)})
    receipt["display_evidence"] = pin(report)


prior.archive_turn = archive_turn


def native_audit(folder, slot_result):
    lane = read(check(slot_result))
    base = folder / "native"
    file = base / "GUI.stdout.txt"
    history = sorted((base / "qa_wire").glob("*.json"))
    audit = folder / "AUDIT.jsonl"
    safe = lane.get("GUI_closed", {})
    complete = file.is_file() and audit.is_file() and bool(history) and safe.get("status") == "pass"
    proof = {"status": "not_measured", "released_port": safe.get("released_port"),
             "source_unchanged": safe.get("source_unchanged")}
    if complete:
        log = file.read_text("utf-8", errors="replace")
        queued = re.findall(r"^Queued command: ([A-Za-z_]+)\s*$", log, re.MULTILINE)
        connections = len(re.findall(r"^Connected to client:", log, re.MULTILINE))
        trusted = [read(path)["request"]["type"] for path in history]
        business = len(queued) - len(trusted)
        exact = connections == len(queued) and all(queued.count(key) >= trusted.count(key) for key in trusted)
        captures = sum(span["name"] == "host.capture" for row in entry.audit_rows(folder)
                       if row.get("event") == "request_trace" and
                       row["trace"]["annotations"].get("mcp_request_id") is not None for span in row["trace"]["spans"])
        proof.update(status="pass" if exact and captures == business else "fail", source=pin(file),
                     accepted_connections=connections, addon_commands=queued, original_QA_commands=trusted,
                     actual_business_blender_reads=business, production_capture_spans=captures,
                     production_audit=pin(audit))
    target = folder / "NATIVE_AUDIT.json"
    save(target, proof)
    return pin(target)


def authorize(qualified):
    gate = read(GATE)
    need(gate["status"] == "pass" and check(gate["trial"]) == TRIAL.resolve()
         and check(gate["qualification"]) == qualified.resolve(), "unbound formal gate")
    engineering = check(gate["relay_check"])
    need(engineering.is_relative_to(ROOT.resolve()) and read(engineering)["status"] == "pass",
         "independent live protocol qualification missing")
    result = read(qualified)
    bindings = {"source": Path(__file__), "reused_runner": SOURCE, "relay_source": RELAY,
                "candidate": entry.CANDIDATE, "cli": r1.old_app.CLI}
    need(result["status"] == "pass" and result["science_invocations"] == 0 and result["blender_started"] == 0
         and all(check(result[name]) == expected.resolve() for name, expected in bindings.items()),
         "actual qualification drifted")
    return read(check(result["catalogs"]))


def formal(stage, qualified, edition):
    catalogs = authorize(qualified)
    plan, cases = prior.verify_trial()
    stage.mkdir(exist_ok=False)
    readback, gui, service, _, support = previous.geometry_settings()
    gui.PRIVATE = RAW
    gui.CYCLE = service.CYCLE = CYCLE
    gui.ASSET_SHAS = {case["asset"]["sha256"]: "display" for case in cases.values()}
    opening = stage / "OPEN.json"
    save(opening, {"source": pin(Path(__file__)), "reused_runner": pin(SOURCE), "relay": pin(RELAY),
                   "trial": pin(TRIAL), "gate": pin(GATE), "qualification": pin(qualified), "at_ns": NOW(),
                   "slot_order": [row["slot"] for row in plan["slots"]]})
    results, native = [], []
    for slot in plan["slots"]:
        evidence = prior.actual_slot(slot, cases[slot["case_id"]], stage, edition, catalogs,
                                     (readback, gui, support))
        results.append(evidence)
        slot_folder = stage / slot["slot"]
        try:
            count_evidence = native_audit(slot_folder, evidence)
        except Exception:
            failure_path = slot_folder / "NATIVE_AUDIT_FAILURE.json"
            save(failure_path, {"status": "fail", "error": traceback.format_exc()})
            count_evidence = pin(failure_path)
        native.append(count_evidence)
    counts = [read(check(evidence))["science_invocations"] for evidence in results]
    seal = stage / "SEALED_ANSWERS.json"
    save(seal, {"status": "complete", "planned_slots": len(plan["slots"]), "science_invocations": sum(counts),
                "slots": results, "native_audits": native, "open": pin(opening), "sealed_ns": NOW()})
    print(seal, flush=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("qualify", "formal"))
    parser.add_argument("--qualification-dir", choices=("qualification_001", "qualification_002"),
                        default="qualification_001")
    args = parser.parse_args()
    edition = previous.installed(entry.CANDIDATE)
    need(edition["version"] == "9.7.2+k049ne002"
         and edition["source_sha256"] == "656130e8a19803ca6b56f376bd45e3a19f90cc3381929e277653a8be948424f8",
         "unexpected qualified 002 installation")
    target = RAW / args.qualification_dir
    if args.phase == "qualify":
        return qualification(target, edition)
    return formal(RAW / "formal_001", target / "RESULT.json", edition)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)

