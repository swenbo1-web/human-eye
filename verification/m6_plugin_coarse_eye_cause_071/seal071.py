"""Seal the 071 reproduction sources and local originals."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("evidence_inventory", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "9c3b0ddfa68bd2a9d595b1eb1156541b98665c1c"
seal.CONTRACT = "5e85315f0fc2e8dd3e106b892c6e843cd355f9c8:docs/M6_PLUGIN_COARSE_EYE_CAUSE_071_TASK.md"
hash_records = seal.records


def records(root, exclude):
    return [row for row in hash_records(root, exclude)
            if root != seal.RAW or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        seal.create(options.create)
    seal.verify()
