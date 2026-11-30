"""Seal the local run while excluding the subsequent coordination acknowledgment."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location

from run019 import CONTRACT,HERE,PARENT,RAW

source=HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec=spec_from_file_location("eye019_seal",source)
seal=module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE,seal.RAW,seal.PARENT,seal.CONTRACT=HERE,RAW,PARENT,CONTRACT
seal.INVENTORY,seal.INDEX=RAW/"RAW_INVENTORY.json",HERE/"EVIDENCE.json"
read_entries=seal.records


def entries(root,excluded):
    return [row for row in read_entries(root,excluded)
            if root!=RAW or row["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records=entries

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--create",nargs="+")
    args=p.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
