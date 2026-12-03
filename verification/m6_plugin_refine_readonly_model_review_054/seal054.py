"""Index the fixed App preflight, ordinary traffic, and four read-only turns."""
import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
template = HERE.parent / "m6_plugin_first_call_models_008" / "seal.py"
loader = spec_from_file_location("readonly_model_evidence", template)
seal = module_from_spec(loader)
loader.loader.exec_module(seal)
seal.HERE = HERE
seal.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-READONLY-MODEL-REVIEW-054")
seal.INDEX, seal.INVENTORY = HERE / "EVIDENCE.json", seal.RAW / "RAW_INVENTORY.json"
seal.PARENT = "c85c8e46cfb50740780104ed5df165683d26822f"
seal.CONTRACT = "f6d522f50f0e828db79c0b05b65d17c76050c881:docs/M6_PLUGIN_REFINE_READONLY_MODEL_REVIEW_054_TASK.md"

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
