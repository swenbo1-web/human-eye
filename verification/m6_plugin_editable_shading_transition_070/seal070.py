"""Seal 070 originals and controlled reproduction code."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EDITABLE-SHADING-TRANSITION-070")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "9737c446ba61287b8e735348b02f2ed152bc3b39"
seal.CONTRACT = "3558039327e702fd016c559f51b91c19aadf9572:docs/M6_PLUGIN_EDITABLE_SHADING_TRANSITION_070_TASK.md"
source_records = seal.records


def records(root, exclude):
    return [row for row in source_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    options = parser.parse_args()
    if options.create:
        seal.create(options.create)
    seal.verify()
