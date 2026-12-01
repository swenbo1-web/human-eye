"""Freeze and verify the local 027 engineering and consumer evidence."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

HERE=Path(__file__).resolve().parent
RAW=Path("D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027").resolve()
template=HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec=spec_from_file_location("m6_joint_refine_seal",template)
seal=module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE,seal.RAW=HERE,RAW
seal.PARENT="eb4214a9d0434a644e68dabd4d00a1f974cb4912"
seal.CONTRACT="1ec58be4e58c77ac650e4b058950f26e6bc610ad:docs/M6_PLUGIN_JOINT_REFINE_TARGET_027_TASK.md"
seal.INVENTORY,seal.INDEX=RAW/"RAW_INVENTORY.json",HERE/"EVIDENCE.json"
source_records=seal.records


def entries(root,exclude):
    return [item for item in source_records(root,exclude)
            if root!=RAW or item["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records=entries

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create",nargs="+")
    opts=parser.parse_args()
    if opts.create:
        print(seal.create(opts.create))
    seal.verify()
