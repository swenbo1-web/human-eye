"""Use the existing meter and change only the denial's displayed real cap."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_bound_reference_to_preview_078" / "consumer"))
import relay078 as baseline

CAP = baseline.CAP
TOOL, WRITE, READ = baseline.TOOL, baseline.WRITE, baseline.READ
inherited, counter, grant = baseline.inherited, baseline.counter, baseline.grant
prepare_questions = baseline.prepare_questions
allow_second_question = baseline.allow_second_question
ORIGINAL_DENIAL = inherited.denials


def command(work, config, python):
    route = baseline.command(work, config, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def denial(ledger, ident, reason):
    packet = ORIGINAL_DENIAL(ident, reason)
    if reason == "budget":
        with counter.connect(ledger) as db:
            cap, = db.execute("SELECT cap FROM gate").fetchone()
        packet["result"]["content"][0]["text"] = (
            f"The {cap}-call review budget has been used. No downstream tool was called."
        )
    return packet


def entry(config):
    ledger = Path(json.loads(config.read_bytes())["ledger"])
    with patch.object(inherited, "denials", lambda ident, reason: denial(ledger, ident, reason)):
        return baseline.entry(config)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, required=True)
    raise SystemExit(entry(cli.parse_args().config))
