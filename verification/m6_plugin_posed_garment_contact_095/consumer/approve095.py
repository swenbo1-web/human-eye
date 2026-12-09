"""Bind one actual App dispatch to the separately approved engineering evidence."""
from argparse import ArgumentParser
from pathlib import Path

from app095 import CONS, PROMPT, ROOT, SLOTS, need, owned, pin, plans, put, read
from audit_app095 import preflight


def approve(plan, generation, slot, review, expected_review, final_app, expected_final_app):
    lane = plans(plan)["lanes"][slot]
    path = owned(CONS / generation / slot / "RESULT.json")
    dry = preflight(path)
    review = owned(review, ROOT / "fixture")
    verdict = read(review)
    need(pin(review)["sha256"] == expected_review and pin(review) == lane["independent"],
         "Exact independent choice must be sealed before authorization")
    need(verdict["natural_eligible"] is True and verdict["case"] == lane["case_key"]
         and verdict["native_receipt"] == lane["ordinary_result"] and verdict["product"] == lane["product"],
         "This exact ordinary case did not meet its own independent natural eligibility")
    final_app = owned(final_app, ROOT / "fixture")
    direct = read(final_app)
    need(pin(final_app)["sha256"] == expected_final_app and direct["natural_eligible"] is True
         and direct["case"] == lane["case_key"] and direct["basis_independent"] == pin(review)
         and direct["product"] == lane["product"] and direct["app_preflight"] == pin(path)
         and direct["native_receipt"] == lane["ordinary_result"],
         "The actual final App transport lacks exact independent replay approval")
    return put(CONS / f"GO_{slot.upper()}.json",
               {"slot": slot, "formal_questions": 1, "prompt": PROMPT, "plan": pin(plan),
                "app_preflight": pin(path), "independent": pin(review), "independent_final_app": pin(final_app),
                "actual_app_evidence": dry,
                "authorization": "Approved matching current native/independent/ordinary App evidence, one message"})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--plan", type=Path, required=True)
    cli.add_argument("--app-generation", required=True)
    cli.add_argument("--slot", choices=SLOTS, required=True)
    cli.add_argument("--approved-independent-score", type=Path, required=True)
    cli.add_argument("--approved-independent-sha256", required=True)
    cli.add_argument("--approved-final-app-score", type=Path, required=True)
    cli.add_argument("--approved-final-app-sha256", required=True)
    args = cli.parse_args()
    print(approve(args.plan, args.app_generation, args.slot, args.approved_independent_score,
                  args.approved_independent_sha256, args.approved_final_app_score,
                  args.approved_final_app_sha256), flush=True)
