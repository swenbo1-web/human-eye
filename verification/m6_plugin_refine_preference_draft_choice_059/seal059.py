"""Seal the saved-draft preference evidence and verify it from the local archive."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("draft_choice_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PREFERENCE-DRAFT-CHOICE-059")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "a84c5812a8ac22ccc1f1fdf6c11010820f2a9602"
seal.CONTRACT = (
    "ae81e3d0d3bc0ca1629ce57e28a379fda43d5720:"
    "docs/M6_PLUGIN_REFINE_PREFERENCE_DRAFT_CHOICE_059_TASK.md"
)
archive_records = seal.records


def records(root, exclude):
    return [row for row in archive_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        for relative in args.create:
            if not (seal.RAW / relative).resolve(strict=True).is_relative_to(seal.RAW.resolve()):
                raise ValueError(f"Evidence must reside in the private archive: {relative}")
        seal.create(args.create)
    seal.verify()
