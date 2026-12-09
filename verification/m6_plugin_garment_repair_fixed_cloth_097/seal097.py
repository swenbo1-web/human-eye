"""Freeze the local 097 evidence against the implemented candidate and contract."""

from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
ledger.HERE = HERE
ledger.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-GARMENT-REPAIR-FIXED-CLOTH-097")
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ledger.RAW / "RAW_INVENTORY.json"
ledger.PARENT = "de5fc5a5b03986006af36b369f26c266feb2471c"
ledger.CONTRACT = "28c5bb3b438ed1f8c35504caedf6a0b00b5c4086:docs/M6_PLUGIN_GARMENT_REPAIR_FIXED_CLOTH_097_TASK.md"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        raw = ledger.RAW.resolve(strict=True)
        for name in options.create:
            proof = (raw / name).resolve(strict=True)
            if not proof.is_relative_to(raw) or not proof.is_file():
                cli.error(f"Not retained 097 evidence: {name}")
        print(ledger.create(options.create))
    ledger.verify()
