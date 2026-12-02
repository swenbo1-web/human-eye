"""Inventory fixed 038 receipts and the tracked reproduction code."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import argparse

from run038 import BASELINE, CONTRACT, ROOT

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008/seal.py"
spec = spec_from_file_location("m6_stroke_choice_evidence", template)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE, seal.RAW, seal.PARENT, seal.CONTRACT = HERE, ROOT, BASELINE, CONTRACT
seal.INVENTORY, seal.INDEX = ROOT / "RAW_INVENTORY.json", HERE / "EVIDENCE.json"
records = seal.records


def ordinary_files(directory, exclude):
    return [row for row in records(directory, exclude)
            if directory != ROOT or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = ordinary_files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    options = parser.parse_args()
    if options.create:
        seal.create(options.create)
    seal.verify()
