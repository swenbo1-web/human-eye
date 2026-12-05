"""Separate one-call bound for a read-only auxiliary visual qualification."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import relay080 as shared

CAP = 1
counter, inherited, grant = shared.counter, shared.inherited, shared.grant


def command(work, cfg, python):
    route = shared.command(work, cfg, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", required=True, type=Path)
    with patch.object(shared.baseline, "CAP", CAP):
        raise SystemExit(shared.entry(cli.parse_args().config))
