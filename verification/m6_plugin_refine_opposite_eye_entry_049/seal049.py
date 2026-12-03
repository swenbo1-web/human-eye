"""Seal the fixed 049 branch, ordinary wire and independent comparisons."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
helper = HERE.parent/"m6_plugin_first_call_models_008/seal.py"
module = spec_from_file_location("opposite_eye_entry_evidence", helper)
seal = module_from_spec(module)
module.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-ENTRY-049")
seal.INDEX, seal.INVENTORY = HERE/"EVIDENCE.json", seal.RAW/"RAW_INVENTORY.json"
seal.PARENT = "bac8e9e88e91b179b5b32244908bfd4a958aacf3"
seal.CONTRACT = "732aab0f1a7c7c695bbeefa0a6cd5febb317d860:docs/M6_PLUGIN_REFINE_OPPOSITE_EYE_ENTRY_049_TASK.md"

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
