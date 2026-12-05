"""Seal the 082 experiment without recording account data or transient receipts."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from cleanup082 import ROOT, REPORT, base


HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("archive_seal", HERE.parent / "m6_plugin_first_call_models_008/seal.py")
index = module_from_spec(spec)
spec.loader.exec_module(index)
index.HERE = HERE
index.RAW = ROOT
index.INDEX = HERE / "EVIDENCE.json"
index.INVENTORY = ROOT / "RAW_INVENTORY.json"
index.PARENT = "4d0bb88205f8058361b9154cb960b9d022d7bc54"
index.CONTRACT = "85a03217aa10f2d0de050d77439d0456b7dd1de6:docs/M6_PLUGIN_M4_GUIDED_REFINE_082_TASK.md"


def records(root, excluded):
    files, _ = base.tree(root,(excluded,))
    return [{"relative":relative.as_posix(), **index.pin(path)} for path in files
            if (relative:=path.relative_to(root)).as_posix() != "coordination/COMPLETION_CALLBACK.json"
            and "__pycache__" not in relative.parts and not any(part.lower() in {"auth.json","auth.json.lock","credentials.json"}
                                                                for part in relative.parts)]


index.records = records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        cleanup = base.path_inside(ROOT / REPORT / "CLEANUP_RESULT.json", ROOT)
        value = base.read(cleanup)
        owners, counts = value["final_process_check"], value["counts"]
        base.need(not owners["processes"] and not owners["listeners"],"Owned resources still registered")
        base.need(counts["before"]["files"] - counts["after"]["files"] == counts["removed_files"] and
                  counts["before"]["bytes"] - counts["after"]["bytes"] == counts["removed_bytes"],"Logical cleanup counts disagree")
        entries = [base.path_inside(ROOT / name, ROOT).relative_to(ROOT).as_posix() for name in args.create]
        print(index.create([cleanup.relative_to(ROOT).as_posix(), *entries]))
    index.verify()
