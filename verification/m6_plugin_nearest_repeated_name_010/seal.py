"""Seal and verify 010 private artifacts with the established evidence index."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = importlib.util.spec_from_file_location("nearest_name_010_sealer", PRIOR)
seal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-REPEATED-NAME-010")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "65c074ec89727bf68525e1a0a82b943178a7c9f3:docs/M6_PLUGIN_NEAREST_REPEATED_NAME_010_TASK.md"
seal.PARENT = "91f71edc939357a5b31b97dfb63e655a3a8609f6"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()

