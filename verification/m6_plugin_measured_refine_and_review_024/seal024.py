"""Seal fixed 024 verification code and local evidence."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024").resolve()
module = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
loader = spec_from_file_location("refine024_seal_reuse", module)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE, seal.RAW = HERE, RAW
seal.PARENT = "89a3039ac8b3eb1c799a4912c270fb06ecdc1b85"
seal.CONTRACT = "300e5a22b832fec89b457a278f476848b5e89264:docs/M6_PLUGIN_MEASURED_REFINE_AND_REVIEW_024_TASK.md"
seal.INVENTORY, seal.INDEX = RAW / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"
records = seal.records


def checked_entries(root, except_path):
    return [row for row in records(root, except_path)
            if root != RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = checked_entries


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
