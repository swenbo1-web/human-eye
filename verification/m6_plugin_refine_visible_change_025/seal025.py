"""Seal the 025 verification files and all retained local raw evidence."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

HERE=Path(__file__).resolve().parent
RAW=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-CHANGE-025").resolve()
common=HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec=spec_from_file_location("refine025_seal",common)
seal=module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE,seal.RAW=HERE,RAW
seal.PARENT="b86e3b54a71b0225e6ac861f1a390e3ff02a3fd9"
seal.CONTRACT="069e34cfb26fbac5fdf9d28aab7e2f5f302a91c1:docs/M6_PLUGIN_REFINE_VISIBLE_CHANGE_025_TASK.md"
seal.INVENTORY,seal.INDEX=RAW/"RAW_INVENTORY.json",HERE/"EVIDENCE.json"
files=seal.records


def reviewed_files(root,exclude):
    return [item for item in files(root,exclude)
            if root!=RAW or item["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records=reviewed_files


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--create",nargs="+")
    a=p.parse_args()
    if a.create:
        print(seal.create(a.create))
    seal.verify()
