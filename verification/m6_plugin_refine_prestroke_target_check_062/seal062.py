"""Freeze and verify the local 062 evidence inventory."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "f2d3b1d1f8df04da42fe5c871ec255c76ac7f092"
seal.CONTRACT = "188119675996c1e5d71d4256e38aedb4fd8d5260:docs/M6_PLUGIN_REFINE_PRESTROKE_TARGET_CHECK_062_TASK.md"

original_records = seal.records


def records(root, exclude):
    return [row for row in original_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        seal.create(args.create)
    seal.verify()
