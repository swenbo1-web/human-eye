"""Seal fixed sources, receipts, images, and native files for 073."""
import argparse
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory",HERE.parent/"m6_plugin_first_call_models_008"/"seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073")
seal.INDEX,seal.INVENTORY = HERE/"EVIDENCE.json",seal.RAW/"RAW_INVENTORY.json"
seal.PARENT = "a409703906a35e1235c3a6d7949dbdb6a0b200e9"
seal.CONTRACT = "2c5843c415eaac6be51d94374fab4e6a6734abfc:docs/M6_PLUGIN_EXPRESSION_GUIDED_SKIN_REPAIR_073_TASK.md"
hash_records = seal.records


def records(root,exclude):
    return [row for row in hash_records(root,exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        for name in args.create:
            if not (seal.RAW/name).is_file():
                cli.error(f"missing primary evidence: {name}")
        seal.create(args.create)
    seal.verify()
