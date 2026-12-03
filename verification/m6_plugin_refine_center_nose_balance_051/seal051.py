"""Index the isolated 051 source, native receipts and images."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("center_nose_balance_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-NOSE-BALANCE-051")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "f2e9b56ecf491d998a241dae3aa768fc9c57bf25"
seal.CONTRACT = "2b128b2e075976341de38e8d42b90ba0f4ade516:docs/M6_PLUGIN_REFINE_CENTER_NOSE_BALANCE_051_TASK.md"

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
