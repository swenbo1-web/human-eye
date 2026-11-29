"""Seal the stable 009 evidence with the project’s established inventory format."""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path


HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = importlib.util.spec_from_file_location("recovery_009_sealer", PRIOR)
seal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-NEAREST-ARGUMENT-RECOVERY-009")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "ef758ad5dcd3b6e47822bd1c784b3fa3b580bb69:docs/M6_PLUGIN_NEAREST_ARGUMENT_RECOVERY_009_TASK.md"
seal.PARENT = "3743b8aa1bec257e74eb5a97e2da6c1b95bdc2c5"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
