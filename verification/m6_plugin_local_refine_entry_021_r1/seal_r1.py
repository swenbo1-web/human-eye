"""Seal all actual R1 evidence and exclude the later completion acknowledgement."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1").resolve()
PARENT = "d59f8178eac250aa550e3fd2ca78bef2991e0d0b"
CONTRACT = "3696dcf63606c71ec86a8714de9b61580b00a259:docs/M6_PLUGIN_LOCAL_REFINE_ENTRY_021_REVIEW.md"
source = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
loader = spec_from_file_location("refine021_r1_seal", source)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE, seal.RAW, seal.PARENT, seal.CONTRACT = HERE, ROOT, PARENT, CONTRACT
seal.INVENTORY, seal.INDEX = ROOT / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"
records = seal.records


def stable(root, excluded):
    return [row for row in records(root, excluded)
            if root != ROOT or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = stable


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
