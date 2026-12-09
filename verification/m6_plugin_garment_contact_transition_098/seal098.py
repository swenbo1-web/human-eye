"""Freeze the 098 source and retained experiment evidence."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
ledger.HERE = HERE
ledger.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-GARMENT-CONTACT-TRANSITION-098")
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ledger.RAW / "RAW_INVENTORY.json"
ledger.PARENT = "ada41aa08719d223df2e487afceebe0e258a8146"
ledger.CONTRACT = "2bd394e28f63f33c901c4beafbee1d5a116d0682:docs/M6_PLUGIN_GARMENT_CONTACT_TRANSITION_098_TASK.md"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        raw = ledger.RAW.resolve(strict=True)
        for name in options.create:
            path = (raw / name).resolve(strict=True)
            if not path.is_relative_to(raw) or not path.is_file():
                cli.error(f"Not retained 098 evidence: {name}")
        print(ledger.create(options.create))
    ledger.verify()
