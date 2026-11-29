"""Bind 017 reproduction sources to the stable local evidence and review package."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_SEAL = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
spec = spec_from_file_location("scene_find_local_pull_sealer", BASE_SEAL)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017")
seal.INVENTORY = seal.RAW / "RAW_INVENTORY.json"
seal.INDEX = HERE / "EVIDENCE.json"
seal.CONTRACT = "ca4ba967818766c4f3db5f59fe365e6b19557f5a:docs/M6_PLUGIN_SCENE_FIND_LOCAL_PULL_017_TASK.md"
seal.PARENT = "663892d74032548ab8243c4e95b0dee9ee6f94ca"

base_records = seal.records


def records(root, excluded):
    return [row for row in base_records(root, excluded)
            if root != seal.RAW or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = records

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    args = parser.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
