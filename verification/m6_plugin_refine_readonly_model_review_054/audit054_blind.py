"""Extract and seal only user-visible text before observing any tool routing."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from secrets import token_hex

from audit054_rubric import PROMPT, pin, read, write


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def frames(directory):
    """Read the byte-count/monotonic journal, preserving exact arrival order."""
    result = []
    at_previous, offset = None, 0
    with ((directory / "RX.jsonl").open("rb") as stream,
          (directory / "RX_TIMES.jsonl").open("rb") as clocks):
        for raw_clock in clocks:
            clock = json.loads(raw_clock)
            require(clock["offset"] == offset and clock["bytes"] > 0
                    and (at_previous is None or clock["at_ns"] >= at_previous), "broken app event clock chain")
            frame = stream.read(clock["bytes"])
            require(len(frame) == clock["bytes"] and frame.endswith(b"\n"), "incomplete App frame bytes")
            result.append(({**clock, "wire_sha256": sha256(frame).hexdigest()}, json.loads(frame)))
            at_previous, offset = clock["at_ns"], offset + len(frame)
        require(stream.read(1) == b"", "unpaired App frames in closed receipt")
    return result


def visible_from_raw(leaf):
    work = leaf / "turn_1"
    turn, prompt = read(work / "TURN.json"), read(work / "PROMPT.json")
    posted = turn["posted_ns"]
    thread = prompt["threadId"]
    require(prompt["input"] == [{"type": "text", "text": PROMPT, "text_elements": []}]
            and prompt["model"] == "gpt-5.6-sol" and prompt["effort"] == "medium", "formal prompt or engine drift")
    actual = [json.loads(line) for line in (leaf / "app_protocol/TX.jsonl").read_bytes().splitlines()]
    questions = [packet for packet in actual if packet.get("method") == "turn/start"]
    require(len(questions) == 1 and questions[0]["id"] == turn["request_id"] and questions[0]["params"] == prompt,
            "the slot did not contain exactly the declared real question")
    public = []
    for stamp, packet in frames(leaf / "app_protocol"):
        p = packet.get("params") or {}
        if p.get("threadId") != thread or p.get("turnId") != turn["turn_id"]:
            continue
        at = stamp["at_ns"]
        if turn["turn_terminal_ns"] is not None and at > turn["turn_terminal_ns"]:
            continue
        method = packet.get("method")
        item = p.get("item") or {}
        if method == "item/agentMessage/delta":
            public.append({"at_ns": at, "event": method, "item_id": p["itemId"], "text": p["delta"]})
        elif method == "item/completed" and item.get("type") == "agentMessage":
            public.append({"at_ns": at, "event": method, "item_id": item["id"],
                           "phase": item.get("phase"), "text": item["text"]})
    visible = read(Path(turn["visible"]["path"]))
    require(pin(Path(turn["visible"]["path"])) == turn["visible"] and public == visible,
            "user-visible text differs from original actual App events")
    final = None
    if turn.get("final"):
        artifact = Path(turn["final"]["artifact"]["path"])
        require(pin(artifact) == turn["final"]["artifact"], "closed final text changed")
        final = artifact.read_text(encoding="utf-8")
        require(any(item["event"] == "item/completed" and item["item_id"] == turn["final"]["item_id"]
                    and item["at_ns"] == turn["final_ns"] and item["text"] == final for item in public),
                "final not the same actual answer frame/bytes")
    return posted, public, final


def anonymize(leaf, destination):
    posted, public, final = visible_from_raw(leaf)
    identifier = token_hex(5)
    payload = {
        "id": identifier,
        "final_text": final,
        "events": [{"ms": (event["at_ns"]-posted)/1.e6,
                    "item": event["item_id"],
                    "kind": "append" if event["event"] == "item/agentMessage/delta" else "complete",
                    "text": event["text"], **({"phase": event["phase"]} if "phase" in event else {})}
                   for event in public],
    }
    private = destination / "mapping"
    blind = destination / "blind"
    private.mkdir(parents=True, exist_ok=True)
    blind.mkdir(parents=True, exist_ok=True)
    public_path = blind / (identifier + ".json")
    write(public_path, payload)
    write(private / (identifier + ".json"), {"sealed_anonymous_public": pin(public_path),
                                             "same_slot": str(leaf.resolve()), "started_at_ns": posted,
                                             "exact_app_bytes": pin(leaf / "app_protocol/RX.jsonl"),
                                             "turn_receipt": pin(leaf / "turn_1/TURN.json")})
    return public_path


def first_seen(blind, phrase):
    """A complete quote may span stream deltas, never combine different items."""
    histories = defaultdict(str)
    for event in blind["events"]:
        key = event["item"]
        incoming = event["text"]
        if event["kind"] == "append":
            histories[key] += incoming
        else:
            histories[key] = incoming
        if phrase in histories[key]:
            return {"first_seen_since_question_ms": event["ms"], "item": key, "whole_phrase_first_seen": phrase,
                    "event_kind": event["kind"]}
    return None


def seal(blind_path, review_path, destination):
    blind, review = read(blind_path), read(review_path)
    require(review["id"] == blind["id"], "reviewed another anonymous answer")
    output = {}
    for name, detail in review["claims"].items():
        if detail is None:
            output[name] = {"appears": False}
            continue
        quote = detail["quote"]
        require(isinstance(quote, str) and quote, f"missing quote for {name}")
        observed = first_seen(blind, quote)
        require(observed is not None, f"quoted user-visible words not found: {quote!r}")
        final_quote = detail.get("final_quote", quote)
        output[name] = {**detail, **observed, "appears": True, "final_quote": final_quote,
                        "supported_in_final_text": final_quote in (blind["final_text"] or "")}
    write(destination, {"id": blind["id"], "blinded_text": pin(blind_path), "independent_marks": pin(review_path),
                        "independent_claims": output, "final_contradictions": review.get("final_contradictions", []),
                        "scope_of_annotation": "user-visible answer only; prior to ordinary wire association"})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=("extract", "seal"))
    p.add_argument("--leaf", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--blind", type=Path)
    p.add_argument("--review", type=Path)
    args = p.parse_args()
    if args.kind == "extract":
        print(anonymize(args.leaf, args.out))
    else:
        seal(args.blind, args.review, args.out)

