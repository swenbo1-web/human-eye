"""Seal the ordinary live readbacks and their independent Blender evidence."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent/"m6_plugin_first_call_models_008/seal.py"
module = spec_from_file_location("live_opposite_eye_evidence", template)
seal = module_from_spec(module)
module.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LIVE-OPPOSITE-EYE-050")
seal.INDEX, seal.INVENTORY = HERE/"EVIDENCE.json", seal.RAW/"RAW_INVENTORY.json"
seal.PARENT = "0af7cfa8c250a033374c0ec79dafb2b4e18dd441"
seal.CONTRACT = "8e8964d05f1eda560db40f47b107d90e1c13c39a:docs/M6_PLUGIN_REFINE_LIVE_OPPOSITE_EYE_050_TASK.md"

base_records = seal.records


def records(root, exclude):
    return [row for row in base_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        seal.create(args.create)
    seal.verify()
