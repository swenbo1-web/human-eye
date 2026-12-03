"""Freeze the two control sessions, their gates, and original local evidence."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("readonly_r1_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054-R1")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "e0b747e566f6eb9ce26f8460403f92ced5d4da35"
seal.CONTRACT = (
    "600314f396772572ca11a2e531c27d0e708b21e0:"
    "docs/M6_PLUGIN_REFINE_READONLY_MODEL_REVIEW_054_R1_TASK.md"
)

archived_records = seal.records


def records(root, exclude):
    return [row for row in archived_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    args = parser.parse_args()
    if args.create:
        for relative in args.create:
            path = (seal.RAW / relative).resolve(strict=True)
            if not path.is_relative_to(seal.RAW.resolve()) or not path.is_file():
                raise ValueError(f"Primary evidence outside the private artifact archive: {relative}")
        seal.create(args.create)
    seal.verify()
