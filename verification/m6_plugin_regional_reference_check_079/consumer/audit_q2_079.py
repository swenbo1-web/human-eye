"""Correlate the actual 079 qualification Q2 service response and App receipt."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path

from app079 import checked, meter_pins, need, old, pin, put, read, cleaned


def attested_meter(initial, directory):
    current = meter_pins()
    if initial == current:
        return True
    normalization = directory.parent / "executed_harness_source/SOURCE_EQUIVALENCE.json"
    archive = read(normalization)
    old_source = checked(archive["old_exact_source"])
    cleaned_source = checked(archive["normalized_repository_source"])
    first, body = old_source.read_bytes().replace(b"\r\n", b"\n").rstrip(b"\n").split(b"\n", 1)
    return (initial["app079.py"]["sha256"] == archive["old_exact_source"]["sha256"] and
            current["app079.py"] == archive["normalized_repository_source"] and
            {k: v for k, v in initial.items() if k != "app079.py"} ==
            {k: v for k, v in current.items() if k != "app079.py"} and
            first.rstrip(b" ") + b"\n" + body + b"\n" == cleaned_source.read_bytes())

def attest(directory):
    initial = read(directory / "QUALIFIED.json")
    leaf = directory / "ordinary_wind"
    result = read(checked(initial["result"]))
    q1, q2 = [read(leaf / f"turn_{n}/TURN.json") for n in (1, 2)]
    entered = read(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json")
    submitted = read(leaf / "SECOND_QUESTION_WRITE_WINDOW.json")
    ledger = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json")
    need(attested_meter(initial["meter"], directory) and result["status"] == "turns_completed" and
         result["count_actual_turns"] == 2 and cleaned(leaf, result) and
         entered["thread_id"] == ledger["thread_id"] == result["opened"]["thread_id"] and
         entered["second_turn_id"] == ledger["turn_id"] == q2["turn_id"] and
         entered["previous_turn_id"] == q1["turn_id"] and entered["first_budget_consumed_preserved"] and
         q1["turn_terminal_ns"] < submitted["posted_ns"] == q2["posted_ns"] <= q2["ack_ns"] < q2["turn_terminal_ns"] and
         entered["actual_transport_ack"]["frame"]["id"] == q2["request_id"] == submitted["turn_start_transport_id"],
         "Actual same-thread submission, acknowledgement, terminal receipt or resource identity changed")
    track = leaf / "app_protocol"
    offsets = {row["offset"]: row["at_ns"] for _, row in old.stream(track / "RX_TIMES.jsonl")}
    frames = list(old.stream(track / "RX.jsonl"))
    eligible = {row["execution_id"]: row for row in ledger["attempts"] if row["started_app_ns"] is not None and
                (row.get("provider") or {}).get("admitted") == 1 and q2["ack_ns"] <= row["started_app_ns"]}
    matches = []
    for source in (leaf / "service_wire").glob("*/IN.jsonl"):
        outbound = {r.get("id"): (offset, r) for offset, r in old.stream(source.with_name("OUT.jsonl"))}
        for si, request in old.stream(source):
            params = request.get("params") or {}
            meta = params.get("_meta") or {}
            identity = meta.get("callId")
            if (request.get("method") != "tools/call" or params.get("arguments", {}).get("op") != "reference_gallery"
                    or identity not in eligible):
                continue
            row = eligible[identity]
            route = row["provider"]
            ri, response = outbound[request["id"]]
            wire = response["result"]
            facts = old.decode(wire)
            need(meta.get("threadId") == entered["thread_id"] and
                 meta["x-codex-turn-metadata"]["turn_id"] == q2["turn_id"] and
                 facts["status"] == "gallery_ready" and facts["writes"] == 0 and facts["image_bytes"] == 0,
                 "Second turn wire business identity or observed gallery invalid")
            received = [(offset, frame["params"]["item"]) for offset, frame in frames
                        if frame.get("method") == "item/completed" and
                        (frame.get("params") or {}).get("turnId") == q2["turn_id"] and
                        (frame["params"].get("item") or {}).get("id") == identity]
            (offset, item), = received
            received_ns = offsets[offset]
            need(item["status"] == "completed" and item["tool"] == params["name"] and item["arguments"] == params["arguments"]
                 and item["result"]["content"] == wire["content"] and
                 row["started_app_ns"] <= route["wire_sent_ns"] <= route["wire_returned_ns"] <= received_ns <= q2["turn_terminal_ns"],
                 "The ordinary client did not receive the identical native response on the same execution")
            native_text = wire["content"][0]["text"]
            matches.append({"execution_id": identity, "ordinal": row["ordinal"], "provider": route,
                            "raw_service_in": {"path": str(source), "offset": si},
                            "raw_service_out": {"path": str(source.with_name("OUT.jsonl")), "offset": ri},
                            "raw_app_receipt": {"path": str(track / "RX.jsonl"), "offset": offset},
                            "client_received_ns": received_ns, "thread_id": entered["thread_id"], "turn_id": q2["turn_id"],
                            "reply_text_bytes": len(native_text.encode("utf8")),
                            "reply_text_sha256": sha256(native_text.encode("utf8")).hexdigest(),
                            "source_roles": sorted({view["source"] for view in facts["images"]}),
                            "model_visible_projection_is_separate_from_full_app_receipt": True})
    need(matches, "No true Q2 request, wire return and exact client application receipt joined")
    return {"status": "passed", "initial_matcher_failure": pin(directory / "QUALIFIED.json"),
            "same_frozen_raw_without_reissue": True, "result": initial["result"], "replay": initial["replay"],
            "meter": initial["meter"], "baseline": initial["baseline"], "model": initial["model"],
            "first_terminal": pin(leaf / "turn_1/TURN.json"), "second_terminal": pin(leaf / "turn_2/TURN.json"),
            "submit_ack": pin(leaf / "METER_ADVANCE_AFTER_FIRST_TURN.json"),
            "model_window": pin(leaf / "MODEL_WINDOW.json"),
            "app_raw": pin(track / "RX.jsonl"), "second_turn_exact_receipts": matches,
            "separate_qualification_usage": [row["token_usage"] for row in (q1, q2)],
            "subscription_only": True, "formal_turns": 0}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("qualification", type=Path)
    root = cli.parse_args().qualification
    print(put(root / "QUALIFIED_RECOVERED.json", attest(root)))
