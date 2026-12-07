"""The fixed capped App relay plus the existing read-only surface target operation."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_local_surface_correspondence_089" / "consumer"))
import relay089


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", type=Path, required=True)
    cli.add_argument("--cap", type=int, choices=(18,), required=True)
    cli.add_argument("--mode", choices=(relay089.EDITABLE, relay089.READONLY), required=True)
    args = cli.parse_args()
    ordinary = relay089.previous.prior
    with patch.object(ordinary, "READ", ordinary.READ | {"assess_surface_target"}):
        raise SystemExit(relay089.entry(args.config, args.cap, args.mode))
