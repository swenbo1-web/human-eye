"""Bind the 070 model's only writable tool route to the already-active draft."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_local_shading_repair_069" / "consumer"))
import relay069 as old


TOOL = old.TOOL
inherited, counter, grant = old.inherited, old.counter, old.grant


def command(work, config, python):
    route = old.command(work, config, python)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def allows_formal(params, active):
    if params.get("name") != TOOL:
        return old.inherited.old.read_only(params)
    args = params.get("arguments")
    if not isinstance(args, dict):
        return False
    op = args.get("op")
    if op == "assess_shading":
        return True
    return bool(active and args.get("preview_ref") == active and op in {"review", "view_preview", "revert"})


def entry(config):
    spec = json.loads(config.read_bytes())
    active_trial_expected = bool(spec.pop("formal_preview_allowed"))
    current = config.parent / "FORMAL_ACTIVE_TRIAL.json"

    def admitted(params):
        ref = None
        if active_trial_expected and current.is_file():
            ref = json.loads(current.read_bytes())["preview_ref"]
        return allows_formal(params, ref)

    with patch.object(inherited, "formal_read", admitted):
        inherited.old.ordinary.admit = inherited.request
        inherited.old.ordinary.denials = inherited.denials
        return inherited.old.ordinary.relay(spec)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    raise SystemExit(entry(parser.parse_args().config))
