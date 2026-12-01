"""Freeze and verify the local 026 engineering evidence."""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026").resolve()
base = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = spec_from_file_location("m6_sparse_refine_seal", base)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE, seal.RAW = HERE, RAW
seal.PARENT = "857aa2b9de859980562ee4392a5a876e6b44e9ef"
seal.CONTRACT = "24d3591726119d31c8b4d7983d37d38f5df8f0ac:docs/M6_PLUGIN_SPARSE_REFINE_TARGET_026_TASK.md"
seal.INVENTORY, seal.INDEX = RAW/"RAW_INVENTORY.json", HERE/"EVIDENCE.json"
records = seal.records


def entries(root, exclude):
    return [r for r in records(root, exclude)
            if root != RAW or r["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = entries

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        print(seal.create(options.create))
    seal.verify()
