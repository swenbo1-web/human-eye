"""Reuse 054's original ordinary wire and read-only rules with the R1 counter."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_readonly_model_review_054"))
sys.path.insert(0, str(HERE))
import counter054_r1 as counter
import readonly_relay054 as frozen


def command(work, config, python):
    route = frozen.command(work, config, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def admit(db, namespace, frame, raw):
    return counter.admit(db, namespace, frame, raw, allowed=frozen.read_only(frame["params"]))


def denials(ident, reason):
    if reason not in {"unbound_execution", "duplicate_execution"}:
        return frozen.denials(ident, reason)
    body = {"status": "error", "reason": "r1_" + reason, "execution_authority": False, "writes": 0}
    return {"jsonrpc": "2.0", "id": ident, "result": {"isError": True, "content": [
        {"type": "text", "text": json.dumps(body, separators=(",", ":"))}]}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    frozen.ordinary.admit, frozen.ordinary.denials = admit, denials
    raise SystemExit(frozen.ordinary.relay(json.loads(args.config.read_bytes())))
