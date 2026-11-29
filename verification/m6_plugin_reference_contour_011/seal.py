"""Freeze the 011 geometry study and verify its local raw evidence."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = importlib.util.spec_from_file_location("reference_contour_011_sealer", PRIOR)
seal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFERENCE-CONTOUR-011")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "9365bd43fa5989dc17056c2274290f76fbe6f2a6:docs/M6_PLUGIN_REFERENCE_CONTOUR_011_TASK.md"
seal.PARENT = "55724c17de98fd779bdf440a84d4f1c099b2a08b"

all_records = seal.records


def study_records(root, exclude):
    # The planning chat reply is delivered after the study has been frozen.
    return [row for row in all_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = study_records


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
