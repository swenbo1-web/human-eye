"""Freeze the retained 103 source and raw evidence after the last owned exit."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-COLOUR-FILE-DELIVERY-103")
PARENT = "1cf4811c69daee5e78b5b779f8bee816ba5b8e23"
PLAN = "2168fa7b7ac9cef983a89b9b80b70b6af652a730"
CONTRACT = "docs/M6_PLUGIN_COLOUR_FILE_DELIVERY_103_TASK.md"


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
                cli.error(f"Not retained 103 evidence: {name}")
        print(ledger.create(opts.create))
    ledger.verify()
