"""Freeze the 067 local evidence and verify reproduction sources."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "8c8ce78ca505ee427b5f1865a22bbf4e7a9517dd"
seal.CONTRACT = "a2717b1d4d189651c252465e073768999d8ac560:docs/M6_PLUGIN_EYE_SURFACE_DAMAGE_DISCRIMINATION_067_TASK.md"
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
