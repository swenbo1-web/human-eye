"""Seal and verify the private 058 raw evidence and tracked reproduction scripts."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("section_crest_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SECTION-CREST-058")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "6233a2ff5f31704f415775f0962318ae863c262b"
seal.CONTRACT = (
    "041a04e38fa0ac1139f810dcb3e17fb085c0df8d:docs/M6_PLUGIN_REFINE_SECTION_CREST_058_TASK.md"
)
archive_records = seal.records


def records(root, exclude):
    return [row for row in archive_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    opts = cli.parse_args()
    if opts.create:
        for relative in opts.create:
            if not (seal.RAW / relative).resolve(strict=True).is_relative_to(seal.RAW.resolve()):
                raise ValueError(f"Evidence must reside in the private archive: {relative}")
        seal.create(opts.create)
    seal.verify()
