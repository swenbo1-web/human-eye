"""Seal stable 047 source and evidence after the owned UI is closed."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from run047 import CONTRACT, ROOT

HERE = Path(__file__).resolve().parent
shared = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = spec_from_file_location("direction_readback_manifest", shared)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE, seal.RAW, seal.CONTRACT = HERE, ROOT, CONTRACT
seal.PARENT = "d4feaf988b92b6427614dc9b98fdc28a9b8ace81"
seal.INVENTORY, seal.INDEX = ROOT / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"

stable_records = seal.records


def records(directory, exclude):
    return [row for row in stable_records(directory, exclude)
            if directory != ROOT or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    args = parser.parse_args()
    if args.create:
        seal.create(args.create)
    seal.verify()
