"""Use the ordinary private App ledger with a read-only contact scope."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_local_surface_correspondence_089/consumer"))
import relay089


INSPECT = "inspect_garment_contact"
VIEW = "view_garment_contact"
OPS = {INSPECT, VIEW}


def local_args(arguments, operations):
    return isinstance(arguments, dict) and arguments.get("op") in OPS & operations


def entry(config, cap):
    previous = relay089.previous
    allows_read = previous.stock.m6.existing.baseline.prior.earlier.permitted

    def permitted(db, packet, operations, mode):
        if mode != relay089.READONLY:
            return False
        if packet.get("name") == previous.TOOL:
            return local_args(packet.get("arguments"), operations)
        return allows_read(packet, operations)

    with (patch.object(previous.prior, "READ", previous.prior.READ | OPS),
          patch.object(previous, "permitted", permitted)):
        return previous.entry(config, cap, relay089.READONLY)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--cap", type=int, choices=(18,), required=True)
    parser.add_argument("--mode", choices=(relay089.READONLY,), required=True)
    args = parser.parse_args()
    raise SystemExit(entry(args.config, args.cap))
