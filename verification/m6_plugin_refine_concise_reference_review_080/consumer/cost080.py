"""Produce the contiguous per-turn App cost and lifecycle records for 080."""
from argparse import ArgumentParser
from pathlib import Path

from app080 import ORDER, checked, pin, put, read
from cost079 import tally


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("formal_directory", type=Path)
    directory = cli.parse_args().formal_directory
    summary = read(directory / "SUMMARY.json")
    claim = read(directory.parent / "FORMAL_CLAIM.json")
    visual = checked(claim["auxiliary_visual_failure"]).parent
    print(put(directory / "COSTS.json", {
        "plan": summary["plan"], "summary": pin(directory / "SUMMARY.json"),
        "auxiliary_visual_qualification": tally(visual),
        "slots": {slot: tally(checked(summary["slots"][slot]).parent) for slot in ORDER if slot in summary["slots"]},
        "unlaunched": summary["unlaunched"],
        "account_cost_scope": "existing_subscription_visible_tokens; monetary_rate_not_reported",
    }))
