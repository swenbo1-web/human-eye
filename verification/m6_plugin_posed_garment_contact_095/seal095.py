"""Freeze the local 095 implementation evidence and reproducer."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
ledger.HERE = HERE
ledger.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095")
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ledger.RAW / "RAW_INVENTORY.json"
ledger.PARENT = "d0530fb903e36b5568096699a075e54d1be17d54"
ledger.CONTRACT = "8d3f4fc0554e3e8fa0e089066b4023aedd7250d0:docs/M6_PLUGIN_POSED_GARMENT_CONTACT_095_TASK.md"


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        raw = ledger.RAW.resolve(strict=True)
        for name in options.create:
            proof = (raw / name).resolve(strict=True)
            if not proof.is_relative_to(raw) or not proof.is_file():
                cli.error(f"Not a retained 095 input: {name}")
        print(ledger.create(options.create))
    ledger.verify()
