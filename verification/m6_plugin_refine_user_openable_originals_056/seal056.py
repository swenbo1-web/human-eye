"""Seal opened original images with the original App reply and custody receipts."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("saved_review_image_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-USER-OPENABLE-ORIGINALS-056")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "6a3dfc48d020ee274a38663d86c8196894370bf4"
seal.CONTRACT = (
    "613b56ef653a0a6e77b04fa6d588cb2e8a39c2db:"
    "docs/M6_PLUGIN_REFINE_USER_OPENABLE_ORIGINALS_056_TASK.md"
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
