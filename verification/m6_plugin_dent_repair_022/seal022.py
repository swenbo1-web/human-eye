"""Seal the fixed stress and workflow receipts without the later thread acknowledgement."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-DENT-REPAIR-022").resolve()
PARENT = "7f3bbea09a65bd38e5934def51d50e09e0706664"
PRODUCT = "875485e5e18f7acb5e070df63ef08e195da14fed"
CONTRACT = "b99cd7c5b78226a099b6ac55cc75cbd8b05d8e42:docs/M6_PLUGIN_DENT_REPAIR_022_TASK.md"
source = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
loader = spec_from_file_location("dent022_seal", source)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE, seal.RAW, seal.PARENT, seal.CONTRACT = HERE, ROOT, PARENT, CONTRACT
seal.INVENTORY, seal.INDEX = ROOT / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"
records = seal.records


def stable(root, excluded):
    return [row for row in records(root, excluded)
            if root != ROOT or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = stable


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    args=cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
