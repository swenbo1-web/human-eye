"""Seal the original 029 Blender, PNG, protocol, model and custody evidence."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

HERE=Path(__file__).resolve().parent
RAW=Path("D:/HumanEye/runs/M6-PLUGIN-PARTIAL-LIGHT-STROKE-029").resolve()
template=HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec=spec_from_file_location("m6_half_stroke_seal",template)
seal=module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE,seal.RAW=HERE,RAW
seal.PARENT="04db0c967edeb46de95fe7f15bd1ab0739bb8321"
seal.CONTRACT="8ff894aeb8c3c99d313cc03e78cae033053c905f:docs/M6_PLUGIN_PARTIAL_LIGHT_STROKE_029_TASK.md"
seal.INVENTORY,seal.INDEX=RAW/"RAW_INVENTORY.json",HERE/"EVIDENCE.json"
raw_records=seal.records


def entries(root,exclude):
    return [item for item in raw_records(root,exclude)
            if root!=RAW or item["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records=entries
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    args=cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
