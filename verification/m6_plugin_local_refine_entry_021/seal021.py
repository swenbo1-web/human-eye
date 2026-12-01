"""Seal fixed local evidence without including the later coordination receipt."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location

from run021 import HERE, ROOT

PARENT = "90c7ba007a77b3f0950fcdfcfe1b2dcdc00da14d"
CONTRACT = "4aeb528d65e1c6be799d11f46555fed3a1350c4d:docs/M6_LOCAL_REFINE_BRANCH_DECISION.md"
source = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
loader = spec_from_file_location("refine021_seal", source)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE, seal.RAW, seal.PARENT, seal.CONTRACT = HERE, ROOT, PARENT, CONTRACT
seal.INVENTORY, seal.INDEX = ROOT / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"
read_entries = seal.records


def stable_entries(root, excluded):
    return [entry for entry in read_entries(root, excluded)
            if root != ROOT or entry["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = stable_entries

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    args = parser.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
