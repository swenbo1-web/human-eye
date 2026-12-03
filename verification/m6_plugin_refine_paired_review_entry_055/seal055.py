"""Seal the paired-entry experiment without publishing private role or image data."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("paired_review_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PAIRED-REVIEW-ENTRY-055")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "bcf2cfe1e4e998f0439139ea9a443abc966302ea"
seal.CONTRACT = (
    "2f8743b33cbd36712f49f6eb7ea681728c0c25e9:"
    "docs/M6_PLUGIN_REFINE_PAIRED_REVIEW_ENTRY_055_TASK.md"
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
