"""Pin the fixed 091 reproduction, retained files and actual receipts."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("stable_ledger", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
archive = module_from_spec(spec)
spec.loader.exec_module(archive)
original_records = archive.records
archive.HERE = HERE
archive.RAW = Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091")
archive.INDEX = HERE / "EVIDENCE.json"
archive.INVENTORY = archive.RAW / "RAW_INVENTORY.json"
archive.PARENT = "110a9bb389f791da8a42cea369ed27647ef82457"
archive.CONTRACT = "1ebf176fd9230fbefc08a775b90ed6e54b256f53:docs/M6_PLUGIN_CONTINUOUS_STROKE_MIDPOINT_091_TASK.md"


def records(root, excluded):
    return [row for row in original_records(root, excluded)
            if row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


archive.records = records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        for relative in args.create:
            exact = (archive.RAW / relative).resolve(strict=True)
            if not exact.is_relative_to(archive.RAW.resolve(strict=True)) or not exact.is_file():
                cli.error(f"Evidence is outside the 091 archive: {relative}")
        print(archive.create(args.create))
    archive.verify()
