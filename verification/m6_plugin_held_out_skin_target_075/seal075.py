"""Inventory the fixed 075 work without committing its private geometry or images."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)
inventory.HERE = HERE
inventory.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075")
inventory.INDEX = HERE / "EVIDENCE.json"
inventory.INVENTORY = inventory.RAW / "RAW_INVENTORY.json"
inventory.PARENT = "695e2d65a726b989a35881204abe7d990b24c507"
inventory.CONTRACT = "30e4af042d178bb262590800eb201377715b9957:docs/M6_PLUGIN_HELD_OUT_SKIN_TARGET_075_TASK.md"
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
        inventory.create(args.create)
    inventory.verify()
