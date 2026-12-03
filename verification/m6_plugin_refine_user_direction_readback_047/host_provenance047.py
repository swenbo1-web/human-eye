"""Offline audit of real archived Codex elicitation capability and older controls."""
from __future__ import annotations

import argparse
from hashlib import file_digest, sha256
import json
from pathlib import Path
from time import perf_counter_ns

ARCHIVE = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-EXPLICIT-STRENGTH-044")
OLDER = Path("D:/hefe/verification/fixes")
INVENTORY_SHA256 = "bdcc443a44c52655f39f21bf7326dbdbfd8e0fbce7544aada5d341b2a03bcc63"
ACTUAL_LOGS = ("app_001/A", "app_001/B", "formal_001/s02", "formal_001/s05")


def load(path):
    return json.loads(path.read_bytes())


def pin(path):
    with path.open("rb") as fh:
        digest = file_digest(fh, "sha256").hexdigest()
    return {"path": str(path.resolve()), "bytes": path.stat().st_size, "sha256": digest}


def check(predicate, message):
    if not predicate:
        raise ValueError(message)


def wire(path):
    with path.open("rb") as stream:
        for data in stream:
            yield {"sha256": sha256(data).hexdigest(), "bytes": len(data)}, json.loads(data)


def proof(lines, identifier):
    found = [(stamp, row) for stamp, row in lines if row.get("id") == identifier]
    check(len(found) == 1, "The actual RPC response is missing or ambiguous")
    return found[0]


def ordinary_connections(inventory):
    receipts = []

    def tracked(path):
        claim = inventory[path.relative_to(ARCHIVE).as_posix()]
        observed = pin(path)
        check(all(observed[key] == claim[key] for key in observed), "Archived real source changed")
        return observed

    for relative in ACTUAL_LOGS:
        leaf = ARCHIVE / "runtime" / relative
        thread = leaf / "THREAD_START.json"
        result = leaf / "RESULT.json"
        app = load(result)["opened"]["hello"]["userAgent"].split(" (", 1)[0]
        check(app == "Codex Desktop/0.152.1" and load(thread)["approvalPolicy"] == "never",
              "Active archived Codex host identity or policy changed")
        for tx in sorted((leaf / "service_wire").glob("*/IN.jsonl")):
            rx = tx.with_name("OUT.jsonl")
            outbound, inbound = list(wire(tx)), list(wire(rx))
            starts = [(mark, req) for mark, req in outbound if req.get("method") == "initialize"]
            check(len(starts) == 1, "One physical relay supports one initialize")
            (start_mark, start), = starts
            reply_mark, ack = proof(inbound, start["id"])
            params = start["params"]
            offered = params["capabilities"].get("elicitation")
            supported = isinstance(offered, dict) and isinstance(offered.get("form"), dict)
            sent_init = any(req.get("method") == "notifications/initialized" for _, req in outbound)
            actual_tools = sum(req.get("method") == "tools/list" for _, req in outbound)
            elicited = sum(row.get("method") == "elicitation/create" for _, row in inbound)
            check(supported and params["protocolVersion"] == "2025-06-18"
                  and params["clientInfo"]["version"] == "0.152.1"
                  and ack["result"]["protocolVersion"] == "2025-03-26"
                  and actual_tools > 0 and elicited == 0, "Frozen evidence no longer meets the recorded observations")
            receipts.append({"archive_slot": relative, "relay": tx.parent.name, "actual_app": app,
                             "retained_host_policy": "never",
                             "host_offer_protocol": params["protocolVersion"],
                             "host_offer_elicitation": offered,
                             "ordinary_service_response_protocol": ack["result"]["protocolVersion"],
                             "ordinary_service_advertised_capability_keys": list(ack["result"]["capabilities"]),
                             "observed_initialized_notification": sent_init, "subsequent_tools_list_calls": actual_tools,
                             "ordinary_service_frames_elicitation_create": elicited,
                             "exact_initial_request_line": start_mark, "exact_initial_response_line": reply_mark,
                             "original_receipts": {"tx": tracked(tx), "rx": tracked(rx),
                                                   "result": tracked(result), "thread_start": tracked(thread)}})
    check(len(receipts) == 8, "Historical connection denominator differs")
    return receipts


def earlier():
    actual = OLDER / "20261102_m3_actual_host"
    summary_path = actual / "RESULT.json"
    ordinary_path = actual / "ACTUAL_GOAL_REPLY.json"
    policy_path = actual / "TURN_POLICY.json"
    earlier_result = load(summary_path)
    outcome = load(ordinary_path)
    body = json.loads(outcome["content"][0]["text"])
    policy = load(policy_path)
    check(body == earlier_result["received_reply"] and outcome["isError"] and not body["executed"]
          and body["new_setter_count"] == earlier_result["authorization_records"] == 0
          and policy["approval_policy"] == earlier_result["current_turn_approval_policy"] == "never"
          and earlier_result["raw_client_approval_action_not_observed"], "Historical denial evidence changed")
    simulated = OLDER / "20261102_m3_codex_admission_rc2/owned/RESULT.json"
    scripts = load(simulated)
    check(scripts["scripted_client_only"] and not scripts["actual_Codex_UI_approval"]
          and len(scripts["rows"]) == 26, "The earlier scripted protocol denominator changed")
    reference = OLDER / "20261102_m3_interactive_activation/actual-codex-first/VERDICT.json"
    reference_result = load(reference)
    check(reference_result["runtime_approval_policy"] == "never"
          and reference_result["user_reports_no_form"] and reference_result["actual_form_response_not_archived"],
          "Historical runtime no-form evidence changed")
    return {"actual_owned_goal": {"outcome": body, "effective_policy": policy["approval_policy"],
                                  "direct_human_action_archive": None,
                                  "original_receipts": [pin(p) for p in (summary_path, ordinary_path, policy_path)]},
            "scripted_form_controls": {"cases": len(scripts["rows"]), "actual_ui": False, "source": pin(simulated)},
            "actual_reference_attempt": {"disposition": reference_result["status"], "raw_form_reply": None,
                                         "user_reported_no_form": True, "source": pin(reference)}}


def audit(output):
    start = perf_counter_ns()
    inv_path = ARCHIVE / "RAW_INVENTORY.json"
    inventory_pin = pin(inv_path)
    check(inventory_pin["sha256"] == INVENTORY_SHA256, "044 sealed inventory changed")
    index = {item["relative"]: item for item in load(inv_path)["files"]}
    connections = ordinary_connections(index)
    history = earlier()
    report = {"status": "archive_check_pass", "044_inventory": inventory_pin,
              "real_codex_connections": connections, "historical_reference": history,
              "disposition": {"actual_client_form_offers": len(connections), "actual_ordinary_form_requests": 0,
                              "actual_human_form_actions_proved": 0,
                              "ordinary_2025_03_26_path_qualifies_for_personal_selection": False},
              "new_host_starts": 0, "new_model_turns": 0, "new_ui_events": 0,
              "wall_ns": perf_counter_ns() - start}
    with output.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("output", type=Path)
    audit(args.parse_args().output)
