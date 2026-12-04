"""Seal the 076 reproduction files and private experiment inventory."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)
inventory.HERE = HERE
inventory.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076")
inventory.INDEX = HERE / "EVIDENCE.json"
inventory.INVENTORY = inventory.RAW / "RAW_INVENTORY.json"
inventory.PARENT = "c8b98c56830eb575c4f0ea1d9c5488bf71e1dda7"
inventory.CONTRACT = "6c1e8fc9df9e7fa014f7ed76d2a20fd4db6ade8c:docs/M6_PLUGIN_SAME_SIDE_SURFACE_TRANSFER_076_TASK.md"
read_records = inventory.records


def records(root, exclude):
    return [row for row in read_records(root, exclude)
            if root != inventory.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


inventory.records = records


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        for name in args.create:
            if not (inventory.RAW / name).is_file():
                cli.error(f"missing primary evidence: {name}")
        print(inventory.create(args.create))
    inventory.verify()
