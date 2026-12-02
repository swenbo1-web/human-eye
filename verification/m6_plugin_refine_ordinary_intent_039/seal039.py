"""Bind and verify the 039 source receipts and local original materials."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from run039 import START, CONTRACT, ROOT

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = spec_from_file_location("m6_ordinary_intent_manifest", template)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE, seal.RAW, seal.PARENT, seal.CONTRACT = HERE, ROOT, START, CONTRACT
seal.INVENTORY, seal.INDEX = ROOT / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"
base_records = seal.records


def stable_records(directory, exclude):
    return [row for row in base_records(directory, exclude)
            if directory != ROOT or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = stable_records

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    options = parser.parse_args()
    if options.create:
        seal.create(options.create)
    seal.verify()
