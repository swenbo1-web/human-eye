"""Recover observed App inputs, outputs, clocks and exact media before anonymous scoring."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from secrets import token_hex
import sqlite3
import subprocess
import sys
from unittest.mock import patch
from urllib.parse import unquote

from PIL import Image


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_decision_argument_recovery_087/scoring"))
from audit_app087 import actual_calls, pin, read, save, transport, wire

CONTRACT = "0c164256a232a510af262172b3a66eb9e4bfbf00"
CASEBOOK = f"{CONTRACT}:verification/m6_reference_shape_intent_088/CASEBOOK.json"
B_COMMIT = "31652cca8b4c3f54c09a382277c71f8020e23d7e"
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088")
LINK = re.compile(r"\[([^]\r\n]+)\]\((<[^>\r\n]+>|[^)\r\n]+)\)")
BOUNDARY_MARKER = re.compile(r'\{\s*"(?:status|sections_in_source_order|current|scope|source|mode|shape_evidence|feature|result|type)"\s*:')
SENTENCE_END = re.compile(r"[。！？!?]|\n+")
DECODE = json.JSONDecoder()


def frozen():
    content = subprocess.check_output(["git", "show", CASEBOOK], cwd=HERE)
    return json.loads(content), {"git": CASEBOOK, "sha256": sha256(content).hexdigest(), "bytes": len(content)}


def require(value, message):
    if not value:
        raise ValueError(message)


def marked_frames(path):
    marks = {entry["offset"]: entry["at_ns"] for _, entry, _ in wire.lines(path.with_name("RX_TIMES.jsonl"))}
    with path.open("rb") as source:
        while True:
            at = source.tell()
            raw = source.readline()
            if not raw:
                break
            yield at, marks[at], raw, json.loads(raw)


def cap_and_routes(leaf):
    db = leaf / "BUDGET.sqlite"
    state = leaf / "COMBINED_BUSINESS_ATTEMPTS.json"
    if not db.is_file():
        return None, [], [], None
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        gate = dict(conn.execute("select * from gate").fetchone())
        stock = [dict(row) for row in conn.execute("select * from requests order by sequence")]
        nested = [dict(row) for row in conn.execute("select * from m4_business_083")]
    assert not nested, "A Wind read-only question should not start M4 child operations"
    actual = read(state)
    return gate, stock, actual["attempts"], pin(state)


def turns_and_user_input(leaf, result, questions):
    path = leaf / "app_protocol/TX.jsonl"
    if not path.is_file():
        return {}, None
    entries = list(wire.lines(path))
    require(not any(row.get("method") in {"turn/steer", "thread/inject_items"} for _, row, _ in entries), "The formal App received supplemented user input")
    prompts = [(line, row, raw) for line, row, raw in entries if row.get("method") == "turn/start"]
    require(len(prompts) == result["count_actual_turns"] <= len(questions), "Reissued or missing formal user input")
    if not prompts:
        return {}, None
    thread, = [row["params"] for _, row, _ in entries if row.get("method") == "thread/start"]
    require(thread["approvalPolicy"] == "never" and thread["sandbox"] == "read-only", "Formal Wind cannot initiate ordinary writes")
    turns = {}
    for number, (line, row, raw) in enumerate(prompts, 1):
        params = row["params"]
        require(params["input"] == [{"type": "text", "text": questions[number - 1], "text_elements": []}], "Formal question or its text-only media changed")
        require(params["threadId"] == result["opened"]["thread_id"] and params["effort"] == "medium" and
                params["model"] == thread["model"] == "gpt-5.6-sol", "Formal App thread, subscribed model or effort changed")
        leaf_turn = leaf / f"turn_{number}"
        detail = read(leaf_turn / "TURN.json") if (leaf_turn / "TURN.json").is_file() else {}
        final = leaf_turn / "FINAL.txt"
        turns[number] = {"thread_id": params["threadId"], "question": questions[number - 1], "question_number": number,
                         "model": params["model"], "turn_id": detail.get("turn_id"), "posted_ns": detail.get("posted_ns"),
                         "final_visible_ns": detail.get("final_ns"), "terminal_ns": detail.get("turn_terminal_ns"),
                         "status": detail.get("status", "no_terminal_receipt"), "actual_tx_line": line,
                         "actual_tx_sha256": sha256(raw).hexdigest(), "final": pin(final) if final.is_file() else None,
                         "user_exact_receipts": [], "separate_native_environment_frames": [], "latest_usage": detail.get("token_usage")}
    followup = None
    if len(turns) == 2:
        prior = leaf / "FIRST_ANSWER_BEFORE_FOLLOWUP.json"
        record = read(prior)
        a, b = turns[1], turns[2]
        require(a["turn_id"] != b["turn_id"] and a["posted_ns"] < b["posted_ns"] and pin(wire.checked(record["receipt"])) == pin(leaf / "turn_1/TURN.json"),
                "Follow-up did not follow distinct first question on the same pinned thread")
        require(a["final"] == record.get("answer") and (a["terminal_ns"] or a["posted_ns"]) <= record["recorded_ns"] < b["posted_ns"],
                "First result not frozen before the follow-up")
        followup = {"record": pin(prior), "first_terminal_before_second_post": a["terminal_ns"] is not None and a["terminal_ns"] <= b["posted_ns"],
                    "same_thread_distinct_turns": True, "first_final_present": bool(a["final"])}
    return turns, followup


def observed_shape_blocks(value):
    """Inspect actual received JSON without inferring any field missing from a clipped result."""
    if isinstance(value, list):
        for item in value:
            yield from observed_shape_blocks(item)
    elif isinstance(value, dict):
        if value.get("type") in {"text", "input_text"}:
            yield from observed_shape_blocks(value["text"])
        else:
            yield value
    elif isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            for found in BOUNDARY_MARKER.finditer(value):
                try:
                    chunk, _ = DECODE.raw_decode(value, found.start())
                except ValueError:
                    continue
                yield chunk
        else:
            yield from observed_shape_blocks(parsed)


def recorded_section_evidence(call, output):
    body = call["body"]
    shape = body.get("shape_evidence")
    if not shape:
        return None
    parts = output if isinstance(output, list) else []
    fields = ("sections_in_source_order", "cross_draft_same_material")
    for part in parts:
        if part.get("type") in {"input_text", "text"} and part.get("text") == call["message"]:
            return "full_native_text", shape
    for value in observed_shape_blocks(output):
        if value == body:
            return "full_native_json", shape
        if isinstance(value, dict) and all(key in value and value[key] == shape.get(key) for key in fields):
            verified = {key: entry for key, entry in value.items() if key in shape and entry == shape[key]}
            return "exact_native_shape_fields", verified
    return None


def image_bytes(part):
    url = part.get("image_url")
    if not isinstance(url, str) or not url.startswith("data:image/png;base64,"):
        return None
    original = b64decode(url.split(",", 1)[1], validate=True)
    with Image.open(BytesIO(original)) as opened:
        opened.load()
        require(opened.format == "PNG", "Actual model image is not an original PNG")
        dimensions = list(opened.size)
    return {"sha256": sha256(original).hexdigest(), "bytes": len(original), "size": dimensions}


def registered_images(call):
    return [image for image in call["images"] if image.get("sha256") and image.get("file")]


def read_app_events(leaf, turns, calls):
    by_turn = {row["turn_id"]: row for row in turns.values() if row["turn_id"]}
    starts, tool_receipts, images = {}, [], []
    text_pending = defaultdict(str)
    private_events = []
    path = leaf / "app_protocol/RX.jsonl"
    for offset, time, raw, packet in marked_frames(path):
        args = packet.get("params") or {}
        item = args.get("item") or {}
        turn = by_turn.get(args.get("turnId") or (item.get("internal_chat_message_metadata_passthrough") or {}).get("turn_id"))
        if turn is None:
            continue
        scope = turn["question_number"]
        event = packet.get("method")
        if event == "item/started" and item.get("type") == "mcpToolCall":
            starts[item["id"]] = {"question": scope, "at_ns": time, "offset": offset, "tool": item.get("tool"), "arguments": item.get("arguments")}
        if event == "rawResponseItem/completed" and item.get("type") == "message" and item.get("role") == "user":
            content = item.get("content", [])
            if content == [{"type": "input_text", "text": turn["question"]}]:
                turn["user_exact_receipts"].append({"offset": offset, "at_ns": time, "frame_sha256": sha256(raw).hexdigest()})
            for part in content:
                body = part.get("text", "")
                if not body.startswith("<environment_context>\n"):
                    continue
                cwd = re.search(r"<cwd>([^<]+)</cwd>",body)
                turn["separate_native_environment_frames"].append({"offset":offset,"sha256":sha256(raw).hexdigest(),
                    "cwd":cwd.group(1) if cwd else None,"actual_neutral_path":bool(cwd and Path(cwd.group(1)).resolve()==(leaf/"work").resolve() and re.fullmatch(r"s0[1-4]",leaf.name))})
        if event == "rawResponseItem/completed" and item.get("type") in {"custom_tool_call_output", "function_call_output"}:
            earlier = [call for call in calls if call["wire_returned_ns"] is not None and call["wire_returned_ns"] <= time and
                       call["execution_id"] in starts and starts[call["execution_id"]]["question"] == scope]
            output = item.get("output")
            facts = [(call, witness) for call in earlier if (witness := recorded_section_evidence(call, output))]
            if facts and all(seen == facts[0][1][1] for _, (_, seen) in facts):
                call, (kind, seen) = facts[0]
                tool_receipts.append({"at_ns": time, "actual_question": scope, "offset": offset, "kind": kind,
                                      "frame_sha256": sha256(raw).hexdigest(),
                                      "execution_id": call["execution_id"] if len(facts) == 1 else None,
                                      "possible_execution_ids": [original["execution_id"] for original, _ in facts],
                                      "evidence": seen, "feature": call["arguments"].get("feature")})
            for part in output if isinstance(output, list) else ():
                if part.get("type") != "input_image" or not (media := image_bytes(part)):
                    continue
                origins = [{"execution_id": call["execution_id"], "image": image} for call in earlier for image in registered_images(call)
                           if media["sha256"] == image["sha256"] and media["bytes"] == image["bytes"]]
                images.append({**media, "at_ns": time, "actual_question": scope, "offset": offset,
                               "frame_sha256": sha256(raw).hexdigest(), "ordinary_candidates": origins})
        if event == "item/agentMessage/delta":
            ident = args["itemId"]
            previous_text = text_pending[ident]
            text_pending[ident] += args["delta"]
            model_text = text_pending[ident]
            boundary = [match.end() for match in SENTENCE_END.finditer(model_text) if match.end() > len(previous_text)]
            if boundary:
                private_events.append({"question": scope, "offset": offset, "at_ns": time, "item": ident,
                                       "text": model_text[:boundary[-1]].strip(), "kind": "streamed_visible_sentence"})
        elif event == "item/completed" and item.get("type") == "agentMessage":
            private_events.append({"question": scope, "offset": offset, "at_ns": time, "item": item["id"],
                                   "text": item["text"], "kind": "completed_visible_message"})
    return {"tool_start": starts, "shape_receipts": tool_receipts, "image_receipts": images, "visible": private_events}


def actual_links(text, observed, limit_ns):
    known = {Path(row["path"]).resolve().as_posix().casefold(): row for row in wire.gallery("wind").values()}
    for media in observed:
        for possible in media["ordinary_candidates"]:
            origin = possible["image"]
            file = origin["file"]
            canonical = next((row for row in known.values() if row["sha256"] == origin["sha256"]), None)
            if canonical:
                known[Path(file["path"]).resolve().as_posix().casefold()] = {**canonical, **pin(wire.checked(file))}
    result = []
    for match in LINK.finditer(text):
        target = unquote(match.group(2).strip("<>"))
        if re.match(r"^/[A-Za-z]:/", target):
            target = target[1:]
        path = Path(target)
        candidate = known.get(path.resolve().as_posix().casefold()) if path.is_absolute() else None
        hit = None
        if candidate:
            checked = wire.checked(candidate)
            with Image.open(checked) as opened:
                opened.load()
                require(opened.format == "PNG" and list(opened.size) == candidate["size"], "A final original link stops opening as that registered image")
            hit = {"file": pin(checked), "role": candidate["role"], "source": candidate["source"], "size": candidate["size"],
                   "actual_model_had_exact_png_before_this_text": any(item["sha256"] == candidate["sha256"] and
                       item["ordinary_candidates"] and item["at_ns"] <= limit_ns for item in observed)}
        result.append({"literal": match.group(0), "label": match.group(1), "registered": hit})
    return result


def blind_links(text):
    return LINK.sub(lambda item: "[" + item.group(1) + "](链接已另行核对)", text)


def canonical_view(shape):
    """Expose only physical evidence; prevent product presentation from revealing the arm."""
    profiles = []
    for row in shape["sections_in_source_order"]:
        section = row["section"]
        profiles.append({"source": row["source"], "feature": section["feature"], "axis": section["axis"],
                         "same_source_trace_mm": section["trace_mm"], "covered": section["covered"],
                         "stations": section["stations"], "material_identity_registered": section["skin_material_registered"],
                         "missing_station_reasons": section.get("missing_station_reasons", {})})
    cross = shape["cross_draft_same_material"]
    return {"profiles": profiles, "actual_cross_draft_scope": {"coverage": cross["coverage"], "direction": cross["repair_direction"],
                                                                  "status": cross["status"], "reason": cross["reason"]}}


def inspect_slot(leaf, fixed, expected_label):
    done = read(leaf / "RESULT.json")
    label, preference = expected_label
    require(done["case"] == "wind" and done["arm"] == label, "Formal result differs from frozen order")
    formal = fixed["formal"]
    questions = [formal["first_question"], formal["preferences"][preference]]
    runs, followup = turns_and_user_input(leaf, done, questions)
    candidate = wire.checked(done["candidate"])
    product = read(candidate)["product"]
    expected_commit = fixed["baseline_product"] if label=="A" else B_COMMIT
    require(product["commit"]==expected_commit, "Unexpected product frozen under the natural test arm")
    audit = leaf/"AUDIT.jsonl"
    expected_digest = product["identity"]["source_sha256"]
    traces = [(line,row["identity_check"]) for line,row,_ in wire.lines(audit) if row.get("identity_check")] if audit.is_file() else []
    require(not runs or (traces and all(check["compatible"] and check["actual"]["source_sha256"]==expected_digest for _,check in traces)),
            "Actual product source identity does not match the pinned native source")
    gate, provider, attempts, combined = cap_and_routes(leaf)
    host_reads = actual_calls(leaf, "wind") if (leaf / "service_wire").exists() else []
    actual = read_app_events(leaf, runs, host_reads) if runs else {"tool_start": {}, "shape_receipts": [], "image_receipts": [], "visible": []}
    if leaf.resolve().is_relative_to(ROOT.resolve()) and runs:
        require(all(row["actual_neutral_path"] for turn in runs.values() for row in turn["separate_native_environment_frames"]),
                "App native environment names an arm or preference inside a formal turn")
    if gate and gate["begin_ns"] is not None:
        require(gate["cap"] == 18 and gate["deadline_ns"] - gate["begin_ns"] == 480_000_000_000,
                "Formal time or business ceiling changed")
    same_native = done.get("native_before") is not None and done.get("native_before") == done.get("native_after")
    saved = sorted((leaf / "delivery").glob("*.blend"))
    edits = [call for call in host_reads if call["body"].get("writes",0) or
             (not call["is_error"] and (call["operation"] in {"preview", "commit", "decide_preview", "revert"} or
                                       call["tool"] == "human_eye_transform"))]
    readonly_scope = same_native and not saved and not edits
    useful_answers = {}
    blind = {}
    for number, turn in runs.items():
        posted = turn["posted_ns"]
        final = None if not turn["final"] else wire.checked(turn["final"]).read_text(encoding="utf-8")
        cutoff = turn["final_visible_ns"] or turn["terminal_ns"]
        actual_links_before_final = actual_links(final, actual["image_receipts"], cutoff) if final and cutoff else []
        evidence = [row for row in actual["shape_receipts"] if cutoff is not None and row["at_ns"] <= cutoff]
        readonly = [row for row in actual["image_receipts"] if cutoff is not None and row["at_ns"] <= cutoff and row["ordinary_candidates"]]
        visible = [row for row in actual["visible"] if row["question"] == number and (cutoff is None or row["at_ns"] <= cutoff)]
        if final:
            require(any(row["text"] == final.rstrip("\n") or row["text"] == final for row in visible), "Final stored text no longer matches any actual App-visible message")
        useful_answers[number] = {"turn": turn, "actual_links": actual_links_before_final, "actual_text_evidence": evidence,
                                  "actual_visible_candidates": visible, "actual_images_available": readonly,
                                  "actual_bounded_service_calls": [item for item in attempts if actual["tool_start"].get(item["execution_id"],{}).get("question")==number and
                                                                  (item.get("provider") or {}).get("wire_sent_ns") is not None]}
        blind[number] = {"question": turn["question"], "terminal": turn["status"], "exact_original_user_text_received": bool(turn["user_exact_receipts"]),
                         "final": blind_links(final) if final else None,
                         "actual_evidence_by_time": [{"id": f"input-{i}", "after_post_ns": row["at_ns"] - posted,
                             **canonical_view(row["evidence"])} for i, row in enumerate(evidence, 1)],
                         "final_original_links": [{"label": item["label"], "source": item["registered"]["source"] if item["registered"] else None,
                             "role": item["registered"]["role"] if item["registered"] else None,
                             "opened": bool(item["registered"]), "actual_pixels_received_in_time": bool(item["registered"] and
                                item["registered"]["actual_model_had_exact_png_before_this_text"])} for item in actual_links_before_final],
                         "visible_candidates": [{"id": f"visible-{i}", "after_post_ns": row["at_ns"] - posted,
                             "text": blind_links(row["text"])} for i, row in enumerate(visible, 1)]}
    private = {"arm": label, "preference": preference, "slot": done["slot"], "host_result": pin(leaf / "RESULT.json"),
               "actual_neutral_slot_directory": leaf.name, "mounted_stock": pin(candidate), "runtime_commit": product["commit"],
               "actual_runtime_identity_checks": {"digest":expected_digest,"source":pin(audit) if audit.is_file() else None,
                                                  "request_trace_lines":[line for line,check in traces]},
               "app_tx": pin(leaf / "app_protocol/TX.jsonl") if runs else None, "app_rx": pin(leaf / "app_protocol/RX.jsonl") if runs else None,
               "first_answer_locked_before_second_question": followup,
               "native_before_after_exact": same_native,"native_before_fingerprint":done.get("native_before"),
               "save_count": len(saved), "ordinary_executed_write_evidence": edits, "absolute_shared_cap": gate,
               "actual_attempt_ledger": combined, "provider_records": provider, "actual_attempts": attempts,
               "ordinary_stock_calls": host_reads, "actual_client_starts": actual["tool_start"], "questions": useful_answers}
    return private, {"same_thread_after_genuine_first_answer": bool(followup and followup["first_terminal_before_second_post"]),
                     "true_native_unchanged_and_zero_saved": readonly_scope, "questions": blind}


def capture(generation, destination):
    fixed, frozen_source = frozen()
    order = fixed["formal"]["order"]
    summary = generation / "SUMMARY.json"
    declared = read(summary)
    plan = wire.checked(declared["plan"])
    declared_slots = declared["slots"]
    review, index = {}, {}
    with patch.object(wire, "ROOT", ROOT):
        for arm, preference in order:
            expected = f"{arm}_{preference}"
            alias = "稿-" + token_hex(4)
            if expected not in declared_slots:
                review[alias] = {"same_thread_after_genuine_first_answer": False,
                                 "true_native_unchanged_and_zero_saved": None, "questions": {}}
                index[alias] = {"arm": arm, "preference": preference, "slot": expected,
                                "missing_status": "not_issued", "questions": {}}
                continue
            leaf = wire.checked(declared_slots[expected]).parent
            source, blind = inspect_slot(leaf, fixed, (arm, preference))
            review[alias], index[alias] = blind, source
    destination.mkdir(parents=True, exist_ok=False)
    forms = destination / "ANONYMOUS_REVIEW.json"
    save(forms, {"schema": "088 anonymous same-tissue and stated-preference scoring", "sessions": dict(sorted(review.items()))})
    save(destination / "PRIVATE_JOIN.json", {"form": pin(forms), "frozen_casebook": frozen_source, "summary": pin(summary), "plan": pin(plan),
                                            "sources": dict(sorted(index.items()))})
    print(f"Anonymous forms ready: {forms}, observed slots {len(review)}")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("generation", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    require(options.generation.resolve(strict=True).is_relative_to(ROOT.resolve()) and options.out.resolve().is_relative_to((ROOT / "scoring").resolve()),
            "Audit evidence belongs under the isolated current batch")
    capture(options.generation, options.out)
