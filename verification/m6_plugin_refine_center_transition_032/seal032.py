"""Pin the private 032 evidence and the reproducible tracked scripts."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from run032 import CONTRACT, PRIOR, ROOT

HERE=Path(__file__).resolve().parent
template=HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec=spec_from_file_location("m6_center_transition_evidence",template)
seal=module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE,seal.RAW=HERE,ROOT
seal.PARENT,seal.CONTRACT=PRIOR,CONTRACT
seal.INVENTORY,seal.INDEX=ROOT/"RAW_INVENTORY.json",HERE/"EVIDENCE.json"
files=seal.records


def entries(directory, exclude):
    return [row for row in files(directory,exclude)
            if directory!=ROOT or row["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records=entries
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create",nargs="+")
    args=parser.parse_args()
    if args.create:
        print(seal.create(args.create))
    seal.verify()
