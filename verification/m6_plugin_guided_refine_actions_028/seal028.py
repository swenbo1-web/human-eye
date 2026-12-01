"""Seal the local 028 wire, Blender and model evidence."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

HERE=Path(__file__).resolve().parent
RAW=Path("D:/HumanEye/runs/M6-PLUGIN-GUIDED-REFINE-ACTIONS-028").resolve()
template=HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec=spec_from_file_location("m6_guided_refine_seal",template)
seal=module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE,seal.RAW=HERE,RAW
seal.PARENT="cab27dad33909b24127739fe3fbff6e84ae4c691"
seal.CONTRACT="379d6473b89084a4e3c373ff1722610f9bdece80:docs/M6_PLUGIN_GUIDED_REFINE_ACTIONS_028_TASK.md"
seal.INVENTORY,seal.INDEX=RAW/"RAW_INVENTORY.json",HERE/"EVIDENCE.json"
raw_entries=seal.records


def entries(root,exclude):
    return [item for item in raw_entries(root,exclude)
            if root!=RAW or item["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records=entries
if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    args=cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
