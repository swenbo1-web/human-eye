"""Seal the fixed 072 evidence and reproduction tree."""
import argparse
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory",HERE.parent/"m6_plugin_first_call_models_008"/"seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072")
seal.INDEX,seal.INVENTORY = HERE/"EVIDENCE.json",seal.RAW/"RAW_INVENTORY.json"
seal.PARENT = "22d449c99038ac5fe43086e6498b44b5c50971ea"
seal.CONTRACT = "d1d762a807aac64799240fc98c78edb89efcb064:docs/M6_PLUGIN_VISIBLE_SEAM_REFERENCE_072_TASK.md"
hash_records = seal.records


def records(root,exclude):
    return [row for row in hash_records(root,exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    options = cli.parse_args()
    if options.create:
        for name in options.create:
            if not (seal.RAW/name).is_file():
                cli.error(f"missing primary evidence: {name}")
        seal.create(options.create)
    seal.verify()
