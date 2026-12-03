"""Seal both ordinary read-only arms and the independent native comparisons."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("bilateral_change_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BILATERAL-CHANGE-EVIDENCE-053")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "c22a416b743ad8624df2b3c16812ea7ed71aa675"
seal.CONTRACT = "43f68d282aef5c4c8b2a88ca6c95d829c1d640de:docs/M6_PLUGIN_REFINE_BILATERAL_CHANGE_EVIDENCE_053_TASK.md"

base_records = seal.records


def records(root, exclude):
    return [item for item in base_records(root, exclude)
            if root != seal.RAW or item["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        seal.create(options.create)
    seal.verify()
