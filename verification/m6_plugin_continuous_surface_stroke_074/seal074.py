"""Inventory the fixed local 074 evidence without copying private assets."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)
inventory.HERE = HERE
inventory.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074")
inventory.INDEX, inventory.INVENTORY = HERE / "EVIDENCE.json", inventory.RAW / "RAW_INVENTORY.json"
inventory.PARENT = "95fd6dd63ee2eddeea090422aa2778a0c7d7e8d4"
inventory.CONTRACT = "41b6fb74ee0bc06d53675e895168f5e7ac0c8d8a:docs/M6_PLUGIN_CONTINUOUS_SURFACE_STROKE_074_TASK.md"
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
