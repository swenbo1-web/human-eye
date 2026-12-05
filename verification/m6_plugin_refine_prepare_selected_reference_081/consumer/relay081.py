"""Grant the new preparation operation only in the existing editable Q2 scope."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_concise_reference_review_080" / "consumer"))
import relay080 as existing

PREPARE = "prepare_reference_trial"
CAP, TOOL, READ = existing.CAP, existing.TOOL, existing.READ
WRITE = existing.WRITE | {PREPARE}
SECOND_QUESTION_OPERATIONS = existing.baseline.SECOND_QUESTION_OPERATIONS | {PREPARE}
inherited, counter, grant = existing.inherited, existing.counter, existing.grant
prepare_questions, allow_second_question = existing.prepare_questions, existing.allow_second_question
denial = existing.denial


def command(work, configuration, python):
    route = existing.command(work, configuration, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def entry(configuration):
    with patch.multiple(existing.baseline, WRITE=WRITE, SECOND_QUESTION_OPERATIONS=SECOND_QUESTION_OPERATIONS):
        return existing.entry(configuration)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", required=True, type=Path)
    raise SystemExit(entry(cli.parse_args().config))
