"""Keep the ordinary capped relay. The held first positive question grants one stroke."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_reviewed_draft_decision_086" / "consumer"))
import relay086 as previous

EDITABLE = "explicit_single_licensed_turn"
READONLY = "wind"


def command(work, config, python, server, mode):
    outgoing = previous.command(work, config, python, server, 18, mode)
    outgoing["args"][4] = str(Path(__file__).resolve())
    return outgoing


def entry(config, cap, mode):
    if mode == READONLY:
        return previous.entry(config, cap, mode)
    allow_again = previous.stock.m6.existing.baseline.prior.earlier.permitted

    def first_explicit_license(db, packet, operations, current):
        previous.counter.require(current == EDITABLE and "preview" in operations,
                                 "Only the explicitly editable 089 lane may use the first question's license")
        # The original relay below still joins to the actual App thread/turn,
        # execution, actor, scene budget and absolute clock before it can forward.
        return allow_again(packet, operations)

    with patch.object(previous, "permitted", first_explicit_license):
        return previous.entry(config, cap, mode)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, required=True)
    cli.add_argument("--cap", type=int, choices=(18,), required=True)
    cli.add_argument("--mode", choices=(EDITABLE, READONLY), required=True)
    args = cli.parse_args()
    raise SystemExit(entry(args.config, args.cap, args.mode))
