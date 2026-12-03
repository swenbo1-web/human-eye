"""Seal and verify the local 064 evidence and reproduction inputs."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-ACTIVE-DRAFT-REVIEW-064")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "0a098acab1e7d6d53cbd2fae3d51be33d7ddf069"
seal.CONTRACT = "5207ac127673182219cf97dcac2976199f032fc8:docs/M6_PLUGIN_REFINE_ACTIVE_DRAFT_REVIEW_064_TASK.md"

original_records = seal.records


def records(root, exclude):
    return [row for row in original_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        seal.create(args.create)
    seal.verify()
