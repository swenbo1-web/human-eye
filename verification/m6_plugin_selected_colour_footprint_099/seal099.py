"""Freeze the 099 implementation and retained experiment evidence."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
ledger.HERE = HERE
ledger.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SELECTED-COLOUR-FOOTPRINT-099")
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ledger.RAW / "RAW_INVENTORY.json"
ledger.PARENT = "9ab3d88c13eae49a204fc5b680f1df652c7285af"
ledger.CONTRACT = "c951de6bfa654179502ea9cf1bb721016d5bf51f:docs/M6_PLUGIN_SELECTED_COLOUR_FOOTPRINT_099_TASK.md"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    opts = cli.parse_args()
    if opts.create:
        raw = ledger.RAW.resolve(strict=True)
        for name in opts.create:
            path = (raw / name).resolve(strict=True)
            if not path.is_relative_to(raw) or not path.is_file():
                cli.error(f"Not retained 099 evidence: {name}")
        print(ledger.create(opts.create))
    ledger.verify()
