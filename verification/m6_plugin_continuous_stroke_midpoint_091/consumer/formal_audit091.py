"""Record what the sole 091 model actually received and selected."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from unittest.mock import patch

from app091 import ACTIVE_LANE, HERE, ROOT, checked, need, pin, read

sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_subdivided_skin_visibility_090" / "scoring"))
import natural090 as audit
from natural_evidence090 import blocks, exact_request
from rays090 import save


def actual_candidate_receipts(leaf, calls):
    asks = [row for row in calls if row["op"] == "prepare_reference_trial" and row["wire_sent_ns"]]
    actions = [(exact_request(row), row) for row in asks]
    candidates, measured = [], []
    for body, receipt in blocks(leaf):
        if body.get("status") in {"regional_reference_compared", "reference_compared"}:
            offer = body.get("observation_to_trial") or {}
            for row in offer.get("candidates", []):
                data = row.get("selection") or {}
                action = row.get("next_request", {}).get("arguments") or {}
                candidate_at = receipt["model_received_ns_from_actual_user_question"]
                if not action or row.get("transfer") != "supported":
                    continue
                matched = []
                for sent, clock in actions:
                    if not candidate_at <= clock["sent_since_model_ns"]:
                        continue
                    same_request = action == {key: value for key, value in sent.items() if key != "strength"}
                    explicit_pair = ("observation_ref" not in sent and "target" in data and
                                     data["target"] == sent.get("target") and
                                     all(data.get(key) == sent.get(key) for key in ("reference", "feature", "preserve")))
                    if same_request or explicit_pair:
                        matched.append(clock["sequence"])
                candidates.append({"actual_raw": receipt, "real_ordinary_candidate": row,
                                   "used_in_actual_preparation_sequences": matched})
        elif body.get("status") == "preview_view":
            reviewed = body.get("reviewed_draft") or {}
            if effect := reviewed.get("measured_effect"):
                measured.append({"actual_model_received": receipt, "preview_ref": body.get("preview_ref"),
                                 "measured_effect": effect})
    return {"model_received_sufficient_candidate_count": len(candidates),
            "first_sufficient_candidate_ns": min((row["actual_raw"]["model_received_ns_from_actual_user_question"]
                                                 for row in candidates), default=None),
            "actual_model_used_candidate_receipts": [row for row in candidates if row["used_in_actual_preparation_sequences"]],
            "actual_model_received_draft_measurements": measured}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--formal", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    scope = (ROOT / "consumer").resolve()
    need(all(p.resolve().is_relative_to(scope) for p in (args.out, args.formal)),
         "Natural evidence must remain in owned 091 scope")
    summary = read(args.formal / "SUMMARY.json")
    lane = read(checked(summary["plan"]))["cases"][ACTIVE_LANE]
    leaf = checked(summary["slots"][ACTIVE_LANE]).parent
    with patch.object(audit, "ROOT", ROOT):
        body = audit.inspect(leaf, lane)
    detail = {}
    clock_path = args.formal / "FORMAL_STOCK_AND_CLOCKS.json"
    if body["model_questions"] and clock_path.is_file():
        clock = read(clock_path)["slots"][ACTIVE_LANE]
        detail = actual_candidate_receipts(leaf, clock["formal_requests"])
    print(save(args.out, {"scope": "checksum-bound actual App, model receipts and terminal only",
                         "submitted_questions": summary["actual_turns"], "physical_sources": summary["slots"],
                         "actual_cost_and_exit": pin(args.formal / "COSTS.json") if (args.formal / "COSTS.json").is_file() else None,
                         "slots": {ACTIVE_LANE: body}, "actual_semantic_receipts": detail}), flush=True)


if __name__ == "__main__":
    main()
