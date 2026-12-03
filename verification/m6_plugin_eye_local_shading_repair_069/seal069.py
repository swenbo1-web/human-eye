"""Seal and verify the scoped-shading evidence without archiving credentials."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-LOCAL-SHADING-REPAIR-069")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "1d854f81c7c5d0793b6796351e093e3d4329f2ae"
seal.CONTRACT = "ba6de27b27406bd99d28caeff41c51912a824045:docs/M6_PLUGIN_EYE_LOCAL_SHADING_REPAIR_069_TASK.md"
original_records = seal.records


def records(root, exclude):
    return [row for row in original_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        seal.create(options.create)
    seal.verify()
