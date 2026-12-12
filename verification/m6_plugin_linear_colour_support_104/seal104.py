"""Freeze the retained 104 source and raw evidence after the last owned exit."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
PARENT = "a102ede02cce5127f4a22b4a7f8f30eaa0442d82"
PLAN = "6feb4025d38e2626a0489b9f5c082f52708981ad"
CONTRACT = "docs/M6_PLUGIN_LINEAR_COLOUR_SUPPORT_104_TASK.md"


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008/seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
ledger.HERE = HERE
ledger.RAW = ROOT
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ROOT / "RAW_INVENTORY.json"
ledger.PARENT = PARENT
ledger.CONTRACT = f"{PLAN}:{CONTRACT}"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    opts = cli.parse_args()
    if opts.create:
        base = ROOT.resolve(strict=True)
        for name in opts.create:
            path = (base / name).resolve(strict=True)
            if not path.is_relative_to(base) or not path.is_file():
                cli.error(f"Not retained 104 evidence: {name}")
        print(ledger.create(opts.create))
    ledger.verify()
