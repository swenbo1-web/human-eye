"""Seal 018 source and local evidence after the owned hosts and reviewers close."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from setup018 import CONTRACT, HERE, PARENT, RAW, VERIFY

path = VERIFY / "m6_plugin_first_call_models_008/seal.py"
spec = spec_from_file_location("eye_cause_018_sealer",path)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = RAW
seal.INVENTORY = RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = CONTRACT
seal.PARENT = PARENT
records = seal.records


def batch_records(root,excluded):
    return [row for row in records(root,excluded)
            if root != RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = batch_records

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--create",nargs="+")
    args=p.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
