"""Join ordinary App clocks, budget, closure and last visible usage per true turn."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from app079 import ORDER, checked, old, pin, put, read


TOKEN_FIELDS = ("inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens", "totalTokens")


def tally(leaf):
    report = read(leaf / "RESULT.json")
    ports = read(leaf / "OWNER_EXIT.json")
    attempts = read(leaf / "COMBINED_BUSINESS_ATTEMPTS.json") if (leaf / "COMBINED_BUSINESS_ATTEMPTS.json").is_file() else None
    wire = leaf / "app_protocol/RX.jsonl"
    usage, execution_turn = {}, {}
    if wire.is_file():
        times = {row["offset"]: row["at_ns"] for _, row in old.stream(wire.with_name("RX_TIMES.jsonl"))}
        for offset, frame in old.stream(wire):
            p = frame.get("params", {})
            if frame.get("method") == "thread/tokenUsage/updated":
                usage[p["turnId"]] = {"at_ns": times[offset], "tokens": p["tokenUsage"]["total"]}
            if frame.get("method") == "item/started" and p.get("item", {}).get("type") == "mcpToolCall":
                execution_turn[p["item"]["id"]] = p["turnId"]
    turns = []
    previous_usage = {}
    for n in (1, 2):
        record = leaf / f"turn_{n}/TURN.json"
        if not record.is_file():
            continue
        v = read(record)
        native = [row for row in attempts["attempts"] if execution_turn.get(row["execution_id"]) == v["turn_id"]] if attempts else []
        last = usage.get(v["turn_id"])
        delta = None
        if last:
            delta = {key: last["tokens"][key] - previous_usage.get(key, 0)
                     for key in TOKEN_FIELDS if key in last["tokens"]}
            previous_usage = last["tokens"]
        calls = Counter()
        for execution in native:
            provider = execution.get("provider") or {}
            calls[provider.get("reason", "no_provider_receipt")] += 1
            calls["actual_forwarded"] += provider.get("wire_sent_ns") is not None
            calls["actual_returned"] += provider.get("wire_returned_ns") is not None
        turns.append({"number": n, "status": v["status"], "reply": pin(record),
                      "accepted_ns": v.get("ack_ns"), "posted_ns": v.get("posted_ns"), "terminal_ns": v.get("turn_terminal_ns"),
                      "final_ns": v.get("final_ns"), "business_attempts": len(native), "business_disposition": dict(calls),
                      "last_account_usage_cumulative": last, "account_usage_delta": delta})
    return {"native_before_equals_after": report.get("native_before") == report.get("native_after")
            if report.get("native_before") else None,
            "slot_wall_ns": report["wall_ns"], "closed_app": report.get("app_close"),
            "released_port": ports["released_port"], "actual_relay_shutdown": report.get("relay_shutdown"),
            "slot_report": pin(leaf / "RESULT.json"), "raw_rx": pin(wire) if wire.is_file() else None,
            "recorded_actual_turn_count": report["count_actual_turns"], "turns": turns,
            "panel_currency_cost_visible": False}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("formal_directory", type=Path)
    directory = cli.parse_args().formal_directory
    official = read(directory / "SUMMARY.json")
    print(put(directory / "COSTS.json", {
        "plan": official["plan"], "summary": pin(directory / "SUMMARY.json"),
        "slots": {slot: tally(checked(official["slots"][slot]).parent) for slot in ORDER if slot in official["slots"]},
        "unlaunched": official["unlaunched"],
        "account_cost_scope": "existing_subscription_visible_tokens; monetary_rate_not_reported",
    }))
