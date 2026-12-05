"""Report per-turn meter, genuine model preparation, usage and process closure."""
from argparse import ArgumentParser
from pathlib import Path

from app081 import ORDER, TOOL, checked, old, pin, put, read
from cost079 import tally


def model_preparations(leaf):
    path = leaf / "COMBINED_BUSINESS_ATTEMPTS.json"
    if not path.is_file():
        return []
    ledger = read(path)
    attempts = {row["execution_id"]: row for row in ledger["attempts"]}
    found = []
    for request, body, raw in old.old.native_calls(leaf):
        op = request["arguments"].get("op")
        ident = (request.get("_meta") or {}).get("callId")
        if request["name"] != TOOL or op != "prepare_reference_trial" or not ident:
            continue
        provider = attempts[ident]["provider"]
        content = next((part["text"] for part in raw["content"] if part["type"] == "text"), "")
        found.append({"execution_id": ident, "arguments": request["arguments"], "native_body": body,
                      "provider": provider, "ordinary_text_bytes": len(content.encode("utf8")),
                      "wire_round_trip_ns": provider["wire_returned_ns"] - provider["wire_sent_ns"]})
    return found


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("formal_directory", type=Path)
    directory = cli.parse_args().formal_directory
    summary = read(directory / "SUMMARY.json")
    claim = read(directory.parent / "FORMAL_CLAIM.json")
    pilot = checked(claim["phase_qualification"]).parent
    slots = {}
    for slot in ORDER:
        if slot in summary["slots"]:
            path = checked(summary["slots"][slot]).parent
            slots[slot] = {**tally(path), "model_native_preparations": model_preparations(path)}
    print(put(directory / "COSTS.json", {"plan": summary["plan"], "summary": pin(directory / "SUMMARY.json"),
               "auxiliary_phase_qualification": {**tally(pilot), "model_native_preparations": model_preparations(pilot)},
               "slots": slots, "unlaunched": summary["unlaunched"],
               "account_cost_scope": "existing_subscription_visible_tokens; monetary_rate_not_reported"}))
