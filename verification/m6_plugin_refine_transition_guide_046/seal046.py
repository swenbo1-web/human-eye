"""Verify and seal fixed 046 local evidence and reproducible source."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from run046 import CONTRACT, ROOT

PARENT = "4d9d094c984267a8f07a60905ad887100851a7dc"

HERE=Path(__file__).resolve().parent
template=HERE.parent/"m6_plugin_first_call_models_008/seal.py"
spec=spec_from_file_location("m6_transition_guide_manifest",template)
seal=module_from_spec(spec)
spec.loader.exec_module(seal)
seal.HERE,seal.RAW,seal.PARENT,seal.CONTRACT=HERE,ROOT,PARENT,CONTRACT
seal.INVENTORY,seal.INDEX=ROOT/"RAW_INVENTORY.json",HERE/"EVIDENCE.json"
base_records=seal.records


def records(directory,exclude):
    return [record for record in base_records(directory,exclude) if directory!=ROOT or
            record["relative"]!="coordination/CALLBACK_RECEIPT.json"]


seal.records=records

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create",nargs="+")
    options=parser.parse_args()
    if options.create:
        seal.create(options.create)
    seal.verify()
