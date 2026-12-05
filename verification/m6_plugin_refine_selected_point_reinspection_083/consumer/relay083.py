"""Use the common actual App ledger for the two direct tool namespaces."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_m4_guided_refine_082" / "consumer"))
import relay082 as prior
import budget083

REINSPECT = "reinspect_reference_point"
CAP, counter, inherited = prior.CAP, prior.counter, prior.inherited
NATIVE, COMPANION, M4_TOOL = prior.NATIVE, prior.COMPANION, prior.M4_TOOL
READ = prior.m6.READ | {REINSPECT}
BASE_AUDIT = inherited.audit_ledger


def initialize(ledger):
    prior.initialize(ledger)
    budget083.initialize(ledger)


def command(work, configuration, python, server):
    route = prior.command(work, configuration, python, server)
    route["args"][4] = str(Path(__file__).resolve())
    return route


def audit(ledger):
    return prior.audit(ledger, BASE_AUDIT)


def state(db, route):
    result, deadline, found = prior.provider_state(db, route)
    if result == "admitted" and budget083.formal_outer_count(db) + budget083.nested_formal_count(db) >= CAP:
        result = "budget"
    return result, deadline, found


def entry(configuration):
    spec = json.loads(configuration.read_bytes())
    with (patch.object(counter, "_state", state),
          patch.object(prior.m6.existing.baseline, "READ", READ)):
        if spec["server"] == NATIVE:
            return prior.m6.entry(configuration)
        if spec["server"] == COMPANION:
            return prior.run_m4(spec)
        raise ValueError("Unexpected private server")


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--config", required=True, type=Path)
    raise SystemExit(entry(cli.parse_args().config))
