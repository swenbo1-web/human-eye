"""Pin the retained 092 paper trail and reproducible code."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
raw_records = ledger.records
ledger.HERE = HERE
ledger.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ledger.RAW / "RAW_INVENTORY.json"
ledger.PARENT = "d237926b72c04a693481db915d474cd683f268a5"
ledger.CONTRACT = "4aee0690dec6d4e556e60c3877f4a20f82ab1271:docs/M6_PLUGIN_RESTORATION_REFERENCE_CHOICE_092_TASK.md"


def stable_records(root, excluded):
    return [row for row in raw_records(root, excluded)
            if row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


ledger.records = stable_records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        raw = ledger.RAW.resolve(strict=True)
        for path in args.create:
            proof = (raw / path).resolve(strict=True)
            if not proof.is_relative_to(raw) or not proof.is_file():
                cli.error(f"Not an actual 092 retained input: {path}")
        print(ledger.create(args.create))
    ledger.verify()
