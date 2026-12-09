"""Freeze the reproducible 094 code and local evidence."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
ledger.HERE = HERE
ledger.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SKIN-APPEARANCE-LAYER-094")
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ledger.RAW / "RAW_INVENTORY.json"
ledger.PARENT = "9e2616e77070bf925b160e4e65bb8177e85a6276"
ledger.CONTRACT = "247395b9ed82630d16722b14e15f08478b1b3f06:docs/M6_PLUGIN_SKIN_APPEARANCE_LAYER_094_TASK.md"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        raw = ledger.RAW.resolve(strict=True)
        for name in options.create:
            proof = (raw / name).resolve(strict=True)
            if not proof.is_relative_to(raw) or not proof.is_file():
                cli.error(f"Not a retained 094 input: {name}")
        print(ledger.create(options.create))
    ledger.verify()
