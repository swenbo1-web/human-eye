"""Verify the sealed local run and exclude only its later coordination receipt."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location

from run020 import CONTRACT, HERE, PARENT, RAW

source = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = spec_from_file_location("eye020_seal", source)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE, seal.RAW, seal.PARENT, seal.CONTRACT = HERE, RAW, PARENT, CONTRACT
seal.INVENTORY, seal.INDEX = RAW / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"
read_entries = seal.records


def stable_entries(root, excluded):
    return [row for row in read_entries(root, excluded)
            if root != RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = stable_entries

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
