"""Pin the private 033 receipts and the tracked reproduction scripts."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from run033 import CONTRACT, ROOT

HERE = Path(__file__).resolve().parent
template = HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec = spec_from_file_location("m6_point_visibility_evidence", template)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE, seal.RAW = HERE, ROOT
seal.PARENT, seal.CONTRACT = "3643bc199d58d80a03ead0fd67eda35814adb422", CONTRACT
seal.INVENTORY, seal.INDEX = ROOT/"RAW_INVENTORY.json", HERE/"EVIDENCE.json"
files = seal.records


def entries(directory, exclude):
    return [row for row in files(directory, exclude)
            if directory != ROOT or row["relative"] != "coordination/CALLBACK_RECEIPT.json"]


seal.records = entries
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", nargs="+")
    args = parser.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
