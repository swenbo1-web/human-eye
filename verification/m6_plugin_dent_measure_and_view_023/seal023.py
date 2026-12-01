"""Seal 023 local evidence and the verification scripts at delivery."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
raw_root = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-MEASURE-AND-VIEW-023").resolve()
src = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
loader = spec_from_file_location("draft023_seal_reuse", src)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE, seal.RAW = HERE, raw_root
seal.PARENT = "cee2ce9bbf1b7542c483eb560099a7187caf8bc0"
seal.CONTRACT = "60622654a3c5ead4e2fd0a5eb4822d787b6bd506:docs/M6_PLUGIN_DENT_MEASURE_AND_VIEW_023_TASK.md"
seal.INVENTORY, seal.INDEX = raw_root / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"
records = seal.records


def stable(root, excluded):
    return [row for row in records(root, excluded)
            if root != raw_root or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = stable


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
