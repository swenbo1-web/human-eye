"""Index the 052 visibility proofs, timing receipts and any verified delivery."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("bounded_visibility_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "2c08dbd9af06ac18d00f81ff2ec522751a11eae9"
seal.CONTRACT = "d9afdbb5454cccebba7d25aae5d3f5dbfcfda494:docs/M6_PLUGIN_REFINE_BOUNDED_VISIBILITY_052_TASK.md"

base_records = seal.records


def records(root, exclude):
    return [item for item in base_records(root, exclude)
            if root != seal.RAW or item["relative"] != "coordination/COMPLETION_CALLBACK.json"]


seal.records = records

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        seal.create(options.create)
    seal.verify()
