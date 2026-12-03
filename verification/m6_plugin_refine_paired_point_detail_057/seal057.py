"""Seal real paired-point runs, native array truth, and their audit receipts."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("paired_point_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PAIRED-POINT-DETAIL-057")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "37dce0a9bdd0f9fd602353f7258cf8ad8e906175"
seal.CONTRACT = (
    "8b0c11afc1dfc07cc8b348ef1cee8ae19628488e:"
    "docs/M6_PLUGIN_REFINE_PAIRED_POINT_DETAIL_057_TASK.md"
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
