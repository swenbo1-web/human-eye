"""Seal the stable 031 evidence without exporting private model or scene assets."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import argparse

from run031 import CONTRACT, PRIOR, ROOT

HERE=Path(__file__).resolve().parent
template=HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec=spec_from_file_location("m6_last_stroke_seal",template)
seal=module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE,seal.RAW=HERE,ROOT
seal.PARENT,seal.CONTRACT=PRIOR,CONTRACT
seal.INVENTORY,seal.INDEX=ROOT/"RAW_INVENTORY.json",HERE/"EVIDENCE.json"
scan=seal.records


def entries(root, exclude):
    return [item for item in scan(root,exclude)
            if root!=ROOT or item["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records=entries
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create",nargs="+")
    args=parser.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
