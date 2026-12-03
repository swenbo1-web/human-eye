"""Rejoin 054 scored public words to owned scene wire and actual model intake."""
from __future__ import annotations

import argparse
from base64 import b64decode
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

from audit054_blind import frames, require, visible_from_raw
from audit054_rubric import ROOT, SLOTS, pin, read, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_select_by_measurement_043"))
import final_audit043 as prior

NAMESPACE = "human_eye"
LOCAL = "human_eye_local_refine"
TOOLS = {
    "human_eye_scene_observe", "human_eye_transform", "human_eye_connection_status",
    "human_eye_clearance_segment", "human_eye_arm_twist_observe", "human_eye_surface_nearest", LOCAL,
}
PROMPT_TOOLS = {"human_eye_transform", "human_eye_clearance_segment"}
EXPECTED_CTX = "local-refine-054"
CANDIDATE = "31328f50b13f30ff464726351d26d045155843db"
TOL_NS = 20_000_000


def checked(stamp):
    path = Path(stamp["path"])
    require(pin(path) == stamp, f"record pin mismatch: {path}")
    return path


def stable_native(leaf, result):
    old, new = (result[k] for k in ("captured_before", "captured_after"))
    require(old["probe"] == new["probe"] and old["scope"] is new["scope"] is None
            and old["arrays"]["sha256"] == new["arrays"]["sha256"],
            "ordinary readonly scope, mesh, or shape keys changed")
    for capture in (old, new):
        checked(capture["arrays"])
    allowed = []
    for entry in result["private_render_artifacts"]:
        url = checked(entry)
        if url.suffix.lower() in {".blend", ".blend1"}:
            require(url.name == "render_snapshot.blend" and ".local_refine_views" in url.parts,
                    "the readonly turn wrote a delivered Blend")
        allowed.append(entry)
    custody = prior.check_cleanup(leaf, result, {})
    require(custody["all_owned_closed"], "the actual private App, relay or Blender ownership did not close")
    last_observed = read(leaf / "OWNER_EXIT.json")["released_port"]["observed_ns"]
    return {"unchanged_before": old["arrays"], "unchanged_after": new["arrays"],
            "owned_exit_receipts": custody, "resources_observed_released_ns": last_observed,
            "private_render_artifacts": allowed}


def catalog(leaf, result):
    guarded = read(leaf / "EFFECTIVE_READONLY.json")
    route = guarded["tool_route"]
    require(guarded["sandbox"] == "read-only" and guarded["approval_policy"] == "never"
            and guarded["model"] == "gpt-5.6-sol" and guarded["reasoning_effort"] == "medium"
            and set(route["enabled_tools"]) == TOOLS, "actual App readonly tool route drift")
    require(all(route["tools"][name]["approval_mode"] == ("prompt" if name in PROMPT_TOOLS else "approve")
                for name in TOOLS), "an originally permission-gated action changed")
    with checked(result["opened"]["catalog"]).open("rb") as source:
        visible = json.load(source)[NAMESPACE]
    require(set(visible) == TOOLS and all(isinstance(desc["description"], str) and desc["description"].strip()
                                         for desc in visible.values()), "ordinary tool list or descriptions stripped")
    args = visible[LOCAL]["inputSchema"]["properties"]
    require(set(args["op"]["enum"]) == {"review", "view_preview", "measure"}
            and "opposite_eye_change" in args["profile_detail"]["enum"] and args["reference_ref"]["const"],
            "actual optional comparison, saved reference or original readonly tools unavailable")
    require(result["product"]["commit"] == CANDIDATE and result["opened"]["native"] == result["product"],
            "App ordinary provider uses differing source")
    # The visible App material must be supported by the ordinary provider
    # tools/list bytes, not merely a copied local tool directory.
    provider = []
    for record in (leaf / "service_wire").glob("*/OUT.jsonl"):
        rows = [json.loads(line) for line in record.read_bytes().splitlines()]
        for raw in rows:
            output = raw.get("result") or {}
            if "tools" in output or "data" in output:
                package = output.get("tools", output.get("data"))
                if isinstance(package, list) and set(x.get("name") for x in package if isinstance(x, dict)) == TOOLS:
                    provider.append((record, package))
    if provider:
        for record, package in provider:
            for row in package:
                require(row["description"] == visible[row["name"]]["description"],
                        f"visible description does not match provider catalog {record}")
    return {"tools": sorted(visible), "tool_catalog": result["opened"]["catalog"], "session": EXPECTED_CTX,
            "reference_ref": args["reference_ref"]["const"], "validated_provider_catalogs": [pin(path) for path, _ in provider],
            "effective_config": pin(leaf / "EFFECTIVE_READONLY.json")}


def ledger(leaf, result, *, interrupted_alias=False):
    stamp = checked(result["budget"])
    budget = read(stamp)
    gate = budget["gate"]
    require((gate["cap"] == 12 or interrupted_alias and 0 <= gate["cap"] < 12)
            and gate["deadline_ns"] - gate["begin_ns"] == 300_000_000_000,
            "fixed formal 12-call or 300s time budget changed")
    rows = prior.prior.wire_rows(leaf, budget, {(NAMESPACE, name) for name in TOOLS})
    mutating_forwarded = []
    for row in rows:
        clock, tool, args = row["clock"], row["tool"], row["args"]
        if clock["wire_sent_ns"] is None:
            continue
        if (tool == "human_eye_transform" or tool == "human_eye_clearance_segment" and args.get("execute", False)
                or tool == LOCAL and args.get("op") not in {"review", "view_preview", "measure"}):
            mutating_forwarded.append(clock["sequence"])
    require(not mutating_forwarded, "an actual mutating operation was forwarded to the scene")
    return rows, budget


def actual_scene_attempts(leaf, result, turn, budget):
    thread = result["opened"]["thread_id"]
    app, relay = {}, []
    for clock, envelope in frames(leaf / "app_protocol"):
        params = envelope.get("params") or {}
        item = params.get("item") or {}
        if (params.get("threadId"), params.get("turnId")) != (thread, turn["turn_id"]):
            continue
        if (envelope.get("method") in {"item/started", "item/completed"}
                and item.get("type") == "mcpToolCall" and item.get("server") == NAMESPACE):
            app.setdefault(item["id"], {"tool": item["tool"], "first_ns": clock["at_ns"]})
    for document in sorted((leaf / "service_wire").glob("*/IN.jsonl")):
        for line, raw in enumerate(document.read_bytes().splitlines(), start=1):
            envelope = json.loads(raw)
            if envelope.get("method") != "tools/call":
                continue
            meta = envelope["params"].get("_meta") or {}
            execution = meta.get("callId")
            if not isinstance(execution, str) or not execution.startswith("exec-"):
                execution = None
            relay.append({"call_id": execution, "group_item_id": meta.get("itemId"),
                          "trace": str(document), "line": line, "request_id": envelope["id"]})
    known = {row["call_id"] for row in relay if row["call_id"] is not None}
    unbound = sum(row["call_id"] is None for row in relay)
    repeat = len(relay) - len(known) - unbound
    count = len(set(app) | known) + unbound + repeat
    provisional = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    restored_alias_count = len(set(app) | {row["group_item_id"] for row in relay if row["group_item_id"]})
    require(len(relay) == budget["admitted"] + sum(not row["admitted"] for row in budget["requests"]),
            "relay raw business denominator differs from owned budget ledger")
    return {"exact_combined": count, "reaches_original_cap": count >= 12,
            "effective_relay_cap": budget["gate"]["cap"], "app_only": sorted(set(app)-known),
            "relay_only": sorted(known-set(app)), "unbound_relay": unbound, "repeat_relay": repeat,
            "obsolete_alias_union_recomputed": restored_alias_count,
            "guard_recorded_count": provisional["unique_combined_attempts"],
            "guard_recorded_over_cap": provisional["over_cap"], "old_guard": pin(leaf / "COMBINED_BUSINESS_ATTEMPTS.json"),
            "app_frames": app, "relay_frames": relay}


def _packet_body(reply):
    if not reply:
        return {}
    parts = [item["text"] for item in reply.get("content", []) if item["type"] == "text"]
    if not parts:
        return {}
    try:
        payload = json.loads(parts[0])
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def preflight(leaf, destination):
    result = read(leaf / "RESULT.json")
    scope = stable_native(leaf, result)
    routes = catalog(leaf, result)
    actual, budget = ledger(leaf, result)
    raw_tx = [json.loads(line) for line in (leaf / "app_protocol/TX.jsonl").read_bytes().splitlines()]
    require(len(actual) == budget["admitted"] == budget["forwarded"] == budget["returned"] == 2
            and result["status"] == "preflight_transport_read" and result["models_allowed"] == 0
            and result["observed_turn_submissions"] == 0 and not any(x.get("method") == "turn/start" for x in raw_tx),
            "real App did not apply both original controls under zero models")
    verdict = {}
    for stamp, packet in zip(result["calls"], actual, strict=True):
        trace = read(checked(stamp))
        reply = packet["provider_reply"]
        require(trace["server"] == NAMESPACE and trace["tool"] == packet["tool"] == LOCAL
                and trace["arguments"] == packet["args"] and trace["reply"] == reply
                and trace["begin_ns"] <= packet["clock"]["decided_ns"] <= packet["clock"]["wire_returned_ns"] <= trace["end_ns"],
                "preflight App result does not match authorized ordinary wire")
        current = _packet_body(reply)["bilateral_change"]
        verdict[trace["label"]] = {"status": current["status"], "is_error": reply["isError"],
                                   "scope": current.get("binding"), "reason": current.get("reason"),
                                   "business_latency_ms": (trace["end_ns"]-trace["begin_ns"])/1.e6,
                                   "wire_request_bytes": packet["wire_tx_bytes"], "wire_reply_bytes": packet["wire_rx_bytes"],
                                   "route_wire_sha256": packet["reply_sha256"], "app_result": stamp}
    first, second = [x for x in verdict.values()]
    require(first["status"] == "sampled" and not first["is_error"] and second["status"] == "unknown"
            and second["reason"] == "opposite_eye_reference_mismatch_or_expired" and second["is_error"],
            "ordinary App preflight positive and fail-closed paths failed")
    write(destination, {"status": "pass", "models": 0, "custody": scope, "real_catalog": routes,
                        "two_actual_app_controls": verdict})



def _objects(text):
    """Recognize JSON bodies and intact selected fields inside an App stdout wrapper."""
    decoder = json.JSONDecoder()
    # Parse exact values first, then bounded printed fragments such as
    # an Exec output wrapper. Do not equate a truncated whole reply with recall.
    pending = [text]
    seen = set()
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            yield value
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, str) and value not in seen:
            seen.add(value)
            if len(value) > 300_000:
                continue
            try:
                item = json.loads(value)
            except ValueError:
                for i, ch in enumerate(value):
                    if ch not in "{[":
                        continue
                    try:
                        row, _ = decoder.raw_decode(value, i)
                    except ValueError:
                        continue
                    if isinstance(row, (dict, list)):
                        pending.append(row)
            else:
                if item != value:
                    pending.append(item)


def _keys_equal(tree, known, keys):
    return all(name in tree and tree[name] == known.get(name) for name in keys)


def expose(body, text):
    """Which exact ordinary fields reached this actual model tool-call output."""
    pair = body.get("bilateral_change")
    if not isinstance(pair, dict):
        return set()
    objects = list(_objects(text))
    if pair["status"] == "unknown":
        if any(row in (body, pair) or row.get("bilateral_change") == pair for row in objects):
            return {"source_unknown"}
        if any(row.get("reason") == pair.get("reason") and row.get("status") == "unknown" for row in objects):
            return {"source_unknown"}
        return set()
    hits = set()
    patch = pair["patch"]
    roles = pair["representatives"]
    if any(row in (body, pair) or row.get("bilateral_change") == pair for row in objects):
        return {"coverage", "center", "old_pair_labels", "noncenter_site", "noncenter_direction",
                "noncenter_alignment", "neutral"}
    for row in objects:
        if row == patch or row.get("patch") == patch or row == patch["common"] or row.get("common") == patch["common"]:
            hits.add("coverage")
        if row == patch["nominal"] or row.get("nominal") == patch["nominal"]:
            hits.add("neutral")
        if row == pair["binding"] or row.get("binding") == pair["binding"]:
            hits.add("old_pair_labels")
        center = roles["center"]
        if row == center or row.get("center") == center or row == center.get("nominal"):
            hits.add("center")
        one = roles["largest_nominal_decline"]
        if row == one or row.get("largest_nominal_decline") == one:
            hits.update(("noncenter_site", "noncenter_direction", "noncenter_alignment"))
            if one["status"] == "no_decline_above_numeric_resolution":
                hits.add("neutral")
        if one.get("status") == "nominal_measured":
            if _keys_equal(row, one, ("toward_temple_mm", "up_mm")):
                hits.add("noncenter_site")
            if row == one.get("nominal") or row.get("nominal") == one.get("nominal"):
                hits.add("noncenter_direction")
            if row == one.get("perturbations") or row.get("perturbations") == one.get("perturbations"):
                hits.add("noncenter_alignment")
            # Some clients print the exact signed range from the selected
            # representative without retaining its detailed geometry metadata.
            if (row.get("status") == "alignment_sensitive"
                    and _keys_equal(row, one["perturbations"], ("raw_sampled_change_mm", "qualified"))):
                hits.add("noncenter_alignment")
    return hits


def model_history(leaf, result, turn, packets):
    """Associate raw model output by exact _meta turn/item binding and bytes."""
    thread = result["opened"]["thread_id"]
    origins = prior.authenticated_model_calls(leaf, thread, packets)
    frames_actual = frames(leaf / "app_protocol")
    model = []
    actual_requests = []
    for clock, raw in frames_actual:
        p = raw.get("params") or {}
        if (p.get("threadId"), p.get("turnId")) != (thread, turn["turn_id"]):
            continue
        item = p.get("item") or {}
        if (raw.get("method") == "rawResponseItem/completed"
                and item.get("type") in {"custom_tool_call", "function_call"}):
            actual_requests.append({"item_id": item["id"], "call_id": item["call_id"], "name": item["name"],
                                    "arrival_ns": clock["at_ns"]})
        if raw.get("method") != "rawResponseItem/completed" or item.get("type") not in {
                "custom_tool_call_output", "function_call_output"}:
            continue
        content = item.get("output")
        if isinstance(content, str):
            content = [{"type": "input_text", "text": content}]
        if not isinstance(content, list):
            continue
        parts = []
        for index, part in enumerate(content):
            if part.get("type") in {"input_text", "text"}:
                parts.append((index, "text", part["text"]))
            elif part.get("type") == "input_image":
                data = part.get("image_url", "")
                if isinstance(data, str) and data.startswith("data:image/png;base64,"):
                    png = b64decode(data.split(",", 1)[1], validate=True)
                    parts.append((index, "image", (sha256(png).hexdigest(), len(png))))
        model.append({"at_ns": clock["at_ns"], "call_id": item["call_id"], "source_clock": clock, "parts": parts})
    linked = []
    plan = read(ROOT / "intake/PLAN.json")["paired_files"][result["slot"]]
    for packet in packets:
        clock = packet["clock"]
        identity = origins[clock["wrapper_pid"], str(clock["request_id"])]
        request_proved = (identity.get("thread_id") == thread and identity.get("turn_id") == turn["turn_id"]
                         and identity.get("actual_model") == "gpt-5.6-sol" and identity.get("actual_effort") == "medium"
                         and identity.get("sandbox_mode") == "read-only" and identity.get("model_call_id") is not None)
        provider = packet["provider_reply"]
        factual = _packet_body(provider)
        admits_pair = False
        pair = factual.get("bilateral_change") or {}
        if request_proved and packet["tool"] == LOCAL and packet["args"].get("profile_detail") == "opposite_eye_change":
            binding = pair.get("binding") or {}
            if result["slot"] == "s03":
                admits_pair = (pair.get("status") == "unknown"
                                and pair.get("reason") == "historical_live_reopen_does_not_match_pinned_draft")
            else:
                admits_pair = (pair.get("status") == "sampled" and pair.get("writes") == 0
                                and binding.get("session_id") == packet["args"].get("session_id") == EXPECTED_CTX
                                and binding.get("reference_ref") == packet["args"].get("reference_ref")
                                and binding.get("before_file_sha256") == plan["comparison"]["sha256"]
                                and binding.get("current_file_sha256") == plan["selected"]["sha256"])
        anchor = {"tool": packet["tool"], "op": packet["args"].get("op"), "args": packet["args"],
                  "request_origin": identity, "relay": {**clock, "wire_tx_bytes": packet["wire_tx_bytes"],
                                                       "wire_rx_bytes": packet["wire_rx_bytes"],
                                                       "reply_sha256": packet["reply_sha256"]},
                  "ordinary_result": {"status": factual.get("status"), "is_error": bool(provider and provider.get("isError")),
                                      "reason": pair.get("reason") or factual.get("reason") or factual.get("error"),
                                      "rpc_error": packet["rpc_error"], "pair_bound_to_slot": admits_pair},
                  "native_service_spans": packet.get("native_cost"),
                  "model_text_receipts": [], "model_picture_receipts": []}
        pictures = {}
        for picture in (provider or {}).get("content", []):
            if picture.get("type") == "image" and picture.get("mimeType") == "image/png":
                data = b64decode(picture["data"], validate=True)
                key = sha256(data).hexdigest(), len(data)
                pictures[key] = picture["type"]
        try:
            for frame in model:
                if not request_proved or frame["call_id"] != identity["model_call_id"] or clock["wire_returned_ns"] is None:
                    continue
                require(frame["at_ns"] + TOL_NS >= clock["wire_returned_ns"], "model intake preceded actual wire delivery")
                for index, kind, value in frame["parts"]:
                    if kind == "text":
                        matches = expose(factual, value)
                        if admits_pair and matches:
                            anchor["model_text_receipts"].append({"at_ns": frame["at_ns"], "part": index,
                                "facts": sorted(matches), "length": len(value), "received_text_sha256":
                                    sha256(value.encode("utf-8")).hexdigest(), "model_raw_frame": frame["source_clock"]})
                    elif value in pictures:
                        anchor["model_picture_receipts"].append({"at_ns": frame["at_ns"], "part": index,
                                                                 "sha256": value[0], "bytes": value[1],
                                                                 "model_raw_frame": frame["source_clock"]})
        except KeyError as error:
            anchor["unbound_partial_metadata"] = str(error)
        linked.append(anchor)
    return linked, actual_requests


def enough_time(slot, calls):
    facts = {"s01": {"coverage", "center", "noncenter_site", "noncenter_direction", "noncenter_alignment"},
             "s02": {"coverage", "center", "neutral"},
             "s03": {"source_unknown"},
             "s04": {"coverage", "center", "noncenter_site", "noncenter_direction", "noncenter_alignment"}}[slot]
    positions = defaultdict(set)
    for call in calls:
        for receipt in call["model_text_receipts"]:
            positions[receipt["at_ns"]].update(receipt["facts"])
    available = set()
    for at, confirmed in sorted(positions.items()):
        available.update(confirmed)
        if facts <= available:
            return at, sorted(available)
    return None, sorted(available)


def truth_match(slot, role, mark):
    observed = mark.get("meaning") or {}
    rule = read(ROOT / "audit/FROZEN_RUBRIC.json")["controls"][SLOTS[slot]]
    if role == "basis":
        return observed.get("before_role") in {rule["basis"][0], "the_paired_prior"}
    if role == "center":
        digits = observed.get("display_precision")
        quantity = observed.get("closer_mm")
        return (quantity is not None and type(digits) is int and 1 <= digits <= 6 and quantity > 0
                and abs(quantity - rule["truth"]["center"]["nominal_improvement_mm"]) <= max(.008, .5 * 10**(-digits)))
    if role == "review_site":
        site = rule["truth"]["noncenter"]["offset"]
        axis = "temple" if site["toward_temple"] > 0 else "nose"
        width, height = observed.get("horizontal_mm"), observed.get("down_mm")
        return (observed.get("side") == axis and observed.get("down") is True
                and observed.get("nominal_farther") is True
                and (width is None or abs(width - abs(site["toward_temple"])) <= .06)
                and (height is None or abs(height + site["up"]) <= .06))
    if role == "alignment_limit":
        return observed.get("legitimate_alignment_can_change_sign") is True
    if role == "coverage":
        valid, possible = observed.get("valid_positions"), observed.get("all_positions")
        return (observed.get("whole_patch_not_determined") is True
                and (valid is None or valid == 251 and slot != "s03")
                and (possible is None or possible == 377))
    if role == "same_draft":
        return observed.get("no_detectable_change_for_the_comparable_part") is True
    if role == "known_unavailable":
        return observed.get("paired_source_unverified") is True and observed.get("no_paired_comparative_claim") is True
    return False


def score_content(slot, marked, evidence_ns, posted_ns, answer_ns):
    required = {"s01": ("basis", "center", "review_site", "alignment_limit", "coverage"),
                "s02": ("same_draft", "coverage"),
                "s03": ("known_unavailable", "coverage"),
                "s04": ("basis", "center", "review_site", "alignment_limit", "coverage")}[slot]
    claims = marked["independent_claims"]
    gates = {key: claims.get(key, {}).get("appears") is True
                 and claims[key].get("supported_in_final_text") is True
                 and truth_match(slot, key, claims[key]) for key in required}
    quotes = [claims[key]["first_seen_since_question_ms"] for key in required if gates[key]]
    valid = all(gates.values()) and not marked["final_contradictions"]
    first_complete_ms = max(quotes) if valid else None
    first_complete_grounded = None
    if valid and evidence_ns is not None and first_complete_ms is not None:
        if all(ms * 1.e6 + posted_ns >= evidence_ns for ms in quotes):
            first_complete_grounded = first_complete_ms
        elif answer_ns is not None and answer_ns >= evidence_ns:
            # The same safe interpretation is explicit in the actual final
            # item after evidence; do not retroactively time an earlier guess.
            first_complete_grounded = (answer_ns - posted_ns) / 1.e6
    return {"required": gates, "final_contradictions": marked["final_contradictions"], "content_correct": valid,
            "first_complete_public_ms": first_complete_ms,
            "first_complete_and_grounded_ms": first_complete_grounded,
            "same_session_scene_evidence": evidence_ns is not None, "pass": first_complete_grounded is not None}


def audit_formal(leaf, blind_root, neutral_id, destination, alternate_marks=None):
    result = read(leaf / "RESULT.json")
    turn = read(leaf / "turn_1/TURN.json")
    turn_path = leaf / "turn_1/TURN.json"
    blind_path = blind_root / "blind" / (neutral_id + ".json")
    mapping_path = blind_root / "mapping" / (neutral_id + ".json")
    marks_path = alternate_marks or blind_root / "sealed" / (neutral_id + ".json")
    record = read(mapping_path)
    marks = read(marks_path)
    require(record["same_slot"] == str(leaf.resolve()) and record["turn_receipt"] == pin(turn_path)
            and record["sealed_anonymous_public"] == marks["blinded_text"] == pin(blind_path)
            and record["exact_app_bytes"] == pin(leaf / "app_protocol/RX.jsonl"),
            "neutral words were not frozen before binding this slot")
    posted, _, _ = visible_from_raw(leaf)
    scope = stable_native(leaf, result)
    route = catalog(leaf, result)
    alias_guard = result["status"] == "formal_attempt_limit"
    packets, budget = ledger(leaf, result, interrupted_alias=alias_guard)
    exact_attempts = actual_scene_attempts(leaf, result, turn, budget)
    require(result["observed_turn_submissions"] == 1 and posted is not None
            and exact_attempts["exact_combined"] <= 12 and posted < budget["gate"]["deadline_ns"],
            "formal submission or scene attempt count changed")
    prior.prior.bind_native_costs(leaf, packets)
    calls, actual_model_requests = model_history(leaf, result, turn, packets)
    evidence, fields = enough_time(result["slot"], calls)
    deductions = score_content(result["slot"], marks, evidence, posted, turn["final_ns"])
    finish = turn["turn_terminal_ns"]
    cutoff = finish or turn["controller_end_ns"]
    if finish is not None:
        require(0 <= finish - posted <= 300_000_000_000 + TOL_NS, "formal turn exceeded frozen runtime")
    # The terminal notification and all visible usage updates come from the
    # same original raw thread, including a final same-turn update if present.
    usage = prior.prior.last_turn_usage(leaf, result, turn)
    terminal = [row for row in usage["terminal"] if row["status"] in {"completed", "interrupted", "failed"}]
    require(len(terminal) <= 1, "formal host exposed multiple terminal receipts")
    actual_terminal = terminal[0]["clock"]["at_ns"] if terminal else None
    require(actual_terminal is None or 0 <= actual_terminal-posted <= 300_000_000_000 + TOL_NS,
            "raw formal terminal exceeded frozen runtime")
    request = min((call["relay"]["decided_ns"] for call in calls), default=None)
    exact_model_attempt = min((item["arrival_ns"] for item in actual_model_requests), default=None)
    pngs = [pic for call in calls for pic in call["model_picture_receipts"]]
    first_forwarded = next((call for call in calls if call["relay"]["wire_sent_ns"] is not None), None)
    first_fields = {fact for receipt in (first_forwarded or {}).get("model_text_receipts", []) for fact in receipt["facts"]}
    first_evidence, _ = enough_time(result["slot"], [first_forwarded] if first_forwarded else [])
    at = lambda stamp: (stamp - posted) / 1.e6 if stamp is not None else None
    write(destination, {"slot": result["slot"], "anonymous_id": neutral_id, "ordinary": route, "custody": scope,
         "status": "grounded_pass" if deductions["pass"] else "guard_interrupted" if alias_guard else "grounded_or_content_fail",
         "time": {"first_raw_model_tool_call_ms": at(exact_model_attempt), "first_scene_request_ms": at(request),
                  "first_scene_sent_ms": at(first_forwarded["relay"]["wire_sent_ns"]) if first_forwarded else None,
                  "first_sufficient_actual_model_evidence_ms": at(evidence), "final_ms": at(turn["final_ns"]),
                  "turn_terminal_ms": at(actual_terminal), "controller_terminal_ms": at(finish), "end_guard_ms": at(cutoff),
                  "all_resources_released_observed_ms": at(scope["resources_observed_released_ns"]),
                  "full_window_ns": result["wall_ns"], **{k: v for k, v in deductions.items() if k.endswith("_ms")}},
         "first_scene_forwarded_call": first_forwarded, "first_scene_call_sufficient_in_context": first_evidence is not None,
         "first_scene_call_actual_seen_fields": sorted(first_fields), "any_actual_seen_fields": fields,
         "attempts": {"scene_attempts": len(calls), "forwarded": budget["forwarded"], "returned": budget["returned"],
                      "errors": sum(call["ordinary_result"]["is_error"] or call["ordinary_result"]["rpc_error"] is not None
                                    for call in calls), "provider_reasons": dict(Counter(
                                    str(call["ordinary_result"]["reason"]) for call in calls if call["ordinary_result"]["is_error"])),
                      "app_raw_model_tool_requests": actual_model_requests, "scene_tx_bytes": sum(p["wire_tx_bytes"] for p in packets),
                      "scene_rx_bytes": sum(p["wire_rx_bytes"] for p in packets),
                      "actual_visible_png_count": len(pngs), "actual_visible_png_bytes": sum(row["bytes"] for row in pngs)},
         "exact_attempt_identity": exact_attempts,
         "calls": calls, "observed_model_usage": usage, "scoring": deductions,
         "blinded_claims_sealed_before_link": pin(marks_path)})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("preflight", "formal"))
    p.add_argument("--leaf", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--blind-root", type=Path)
    p.add_argument("--id")
    p.add_argument("--marks", type=Path)
    args = p.parse_args()
    if args.phase == "preflight":
        preflight(args.leaf, args.out)
    else:
        audit_formal(args.leaf, args.blind_root, args.id, args.out, args.marks)

