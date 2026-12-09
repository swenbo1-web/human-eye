"""Pin the retained 093 results and reproduction code."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
ledger = module_from_spec(spec)
spec.loader.exec_module(ledger)
raw_records = ledger.records
ledger.HERE = HERE
ledger.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-TRANSITION-DOSE-093")
ledger.INDEX = HERE / "EVIDENCE.json"
ledger.INVENTORY = ledger.RAW / "RAW_INVENTORY.json"
ledger.PARENT = "08d05e1091cd58535fff7b90552c27cfb056e85f"
ledger.CONTRACT = "880bbc8b509a79acc96073d57a003f06699e49f7:docs/M6_PLUGIN_SAME_SIDE_TRANSITION_DOSE_093_TASK.md"


def stable_records(root, excluded):
    return [row for row in raw_records(root, excluded)
            if row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


ledger.records = stable_records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        raw = ledger.RAW.resolve(strict=True)
        for name in options.create:
            proof = (raw / name).resolve(strict=True)
            if not proof.is_relative_to(raw) or not proof.is_file():
                cli.error(f"Not a retained 093 input: {name}")
        print(ledger.create(options.create))
    ledger.verify()
