"""Bind the cleaned private 079 artifacts to the fixed task and checked-in code."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from cleanup079 import REPORT, ROOT, base


HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("archive_seal", HERE.parent / "m6_plugin_first_call_models_008/seal.py")
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)
inventory.HERE = HERE
inventory.RAW = ROOT
inventory.INDEX = HERE / "EVIDENCE.json"
inventory.INVENTORY = ROOT / "RAW_INVENTORY.json"
inventory.PARENT = "cd5bc98c03539c8b1096ae27766f1e42e4162840"
inventory.CONTRACT = "8bd738b7aed458e597208523192f4b028a58af72:docs/M6_PLUGIN_REGIONAL_REFERENCE_CHECK_079_TASK.md"


def records(root, exclude):
    files, _skipped = base.tree(root, (exclude,))
    entries = []
    for path in files:
        relative = path.relative_to(root)
        if root == ROOT and relative.as_posix() == "coordination/COMPLETION_CALLBACK.json":
            continue
        if "__pycache__" in relative.parts or any(piece.lower() in {"auth.json", "auth.json.lock", "credentials.json"}
                                                 for piece in relative.parts):
            continue
        entries.append({"relative": relative.as_posix(), **inventory.pin(path)})
    return entries


inventory.records = records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        receipt = base.path_inside(ROOT / REPORT / "CLEANUP_RESULT.json", ROOT)
        result = base.read(receipt)
        count = result["counts"]
        owners = result["final_process_check"]
        base.need(not owners["processes"] and not owners["listeners"], "Owned resources still registered")
        base.need(count["before"]["files"] - count["after"]["files"] == count["removed_files"] and
                  count["before"]["bytes"] - count["after"]["bytes"] == count["removed_bytes"],
                  "Cleanup totals do not reconcile")
        for name in args.create:
            base.path_inside(Path(name), ROOT)
        print(inventory.create([receipt.relative_to(ROOT).as_posix(), *args.create]))
    inventory.verify()
