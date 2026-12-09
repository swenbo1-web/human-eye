"""Keep the ordinary relay while admitting the dedicated skin-colour operation."""
from argparse import ArgumentParser
from pathlib import Path
import re
import sys
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_local_surface_correspondence_089/consumer"))
import relay089


ASSESS = "assess_skin_appearance"
PREVIEW = "preview_skin_colour"
FOLLOW_UP = {"view_preview", "review", "commit", "revert", "verify_delivery"}
OPS = {ASSESS, PREVIEW} | FOLLOW_UP
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
PREVIEW_REF = re.compile(r"local-refine-colour-preview:[0-9a-f]{32}\Z")
REVIEW_REF = re.compile(r"local-refine-colour-review:[0-9a-f]{32}\Z")


def local_args(args, operations, *, editable):
    if not isinstance(args, dict) or args.get("op") not in OPS & operations:
        return False
    op = args["op"]
    if op == PREVIEW:
        return (editable and type(args.get("assessment_ref")) is str and
                type(args.get("reference_id")) is str)
    if op == "verify_delivery":
        return bool(TOKEN.fullmatch(str(args.get("operation_id", ""))))
    if op == ASSESS:
        return True
    if not PREVIEW_REF.fullmatch(str(args.get("preview_ref", ""))):
        return False
    if op == "commit":
        return (editable and args.get("delivery") == "save_copy_and_reopen" and
                bool(REVIEW_REF.fullmatch(str(args.get("review_ref", "")))) and
                bool(TOKEN.fullmatch(str(args.get("operation_id", "")))))
    return op != "revert" or editable


def entry(config, cap, mode):
    previous = relay089.previous
    allowed = previous.stock.m6.existing.baseline.prior.earlier.permitted

    def permitted(db, packet, operations, current):
        if packet.get("name") != previous.TOOL:
            return allowed(packet, operations)
        return local_args(packet.get("arguments"), operations, editable=current == relay089.EDITABLE)

    with (patch.object(previous.prior, "READ", previous.prior.READ | {ASSESS}),
          patch.object(previous.stock.m6, "WRITE", previous.stock.m6.WRITE | {PREVIEW}),
          patch.object(previous, "permitted", permitted)):
        return previous.entry(config, cap, mode)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--cap", type=int, choices=(18,), required=True)
    parser.add_argument("--mode", choices=(relay089.EDITABLE, relay089.READONLY), required=True)
    args = parser.parse_args()
    raise SystemExit(entry(args.config, args.cap, args.mode))
