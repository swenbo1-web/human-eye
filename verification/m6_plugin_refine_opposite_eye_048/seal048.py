"""Seal the frozen input, actual reopens and read-only comparison products."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from native048 import PLAN, RAW

HERE = Path(__file__).resolve().parent
helper = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
module = spec_from_file_location("opposite_eye_evidence", helper)
seal = module_from_spec(module)
module.loader.exec_module(seal)
seal.HERE, seal.RAW = HERE, RAW
seal.INDEX, seal.INVENTORY = HERE/"EVIDENCE.json", RAW/"RAW_INVENTORY.json"
seal.PARENT = "4825f7d98c9ba23775fbfe903c5763a3d554edb1"
seal.CONTRACT = PLAN + ":docs/M6_PLUGIN_REFINE_OPPOSITE_EYE_048_TASK.md"

original_records = seal.records


def records(root, exclude):
    return [row for row in original_records(root, exclude)
            if root != RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        seal.create(args.create)
    seal.verify()
