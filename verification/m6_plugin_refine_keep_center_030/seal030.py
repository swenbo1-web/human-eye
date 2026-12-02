"""Pin this cycle's stable artifacts and tracked reproduction code."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import argparse

from run030 import CONTRACT, PRIOR, ROOT

HERE = Path(__file__).resolve().parent
template = HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec = spec_from_file_location("m6_keep_center_seal", template)
seal = module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE, seal.RAW = HERE, ROOT
seal.PARENT, seal.CONTRACT = PRIOR, CONTRACT
seal.INVENTORY, seal.INDEX = ROOT/"RAW_INVENTORY.json", HERE/"EVIDENCE.json"
records = seal.records


def entries(root, exclude):
    return [item for item in records(root, exclude)
            if root!=ROOT or item["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records = entries
if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
