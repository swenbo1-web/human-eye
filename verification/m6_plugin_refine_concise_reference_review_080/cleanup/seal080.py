"""Seal the cleaned 080 evidence along with its fixed task and verification source."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from cleanup080 import REPORT, ROOT, base


HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("archive_seal",HERE.parent/"m6_plugin_first_call_models_008/seal.py")
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)
inventory.HERE = HERE
inventory.RAW = ROOT
inventory.INDEX = HERE/"EVIDENCE.json"
inventory.INVENTORY = ROOT/"RAW_INVENTORY.json"
inventory.PARENT = "b75b5dc8f2eb9813d74c6e1c0230145dd9a41ef3"
inventory.CONTRACT = (
    "b171b172a52a8d3099fb9224b757cd86acc0cae0:docs/M6_PLUGIN_REFINE_CONCISE_REFERENCE_REVIEW_080_TASK.md"
)


def records(root, exclude):
    files, _skipped = base.tree(root,(exclude,))
    rows = []
    for path in files:
        name = path.relative_to(root)
        if root == ROOT and name.as_posix() == "coordination/COMPLETION_CALLBACK.json":
            continue
        if "__pycache__" in name.parts or any(part.lower() in {"auth.json","auth.json.lock","credentials.json"}
                                              for part in name.parts):
            continue
        rows.append({"relative":name.as_posix(),**inventory.pin(path)})
    return rows


inventory.records = records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    args = cli.parse_args()
    if args.create:
        receipt = base.path_inside(ROOT/REPORT/"CLEANUP_RESULT.json",ROOT)
        value = base.read(receipt)
        count, state = value["counts"],value["final_process_check"]
        base.need(not state["processes"] and not state["listeners"],"Owned resources still registered")
        base.need(count["before"]["files"]-count["after"]["files"] == count["removed_files"]
                  and count["before"]["bytes"]-count["after"]["bytes"] == count["removed_bytes"],
                  "Logical file and byte counts disagree")
        for path in args.create:
            base.path_inside(Path(path),ROOT)
        print(inventory.create([receipt.relative_to(ROOT).as_posix(),*args.create]))
    inventory.verify()
