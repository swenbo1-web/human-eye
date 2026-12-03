"""Freeze the 068 evidence inventory and verify the original bytes."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "b17262326b76125135da074bb383f5469eadb5a6"
seal.CONTRACT = "d964a77e3cced5a69b11da112d210f94601dda30:docs/M6_PLUGIN_EYE_REFERENCE_GUIDED_TRANSITION_068_TASK.md"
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
