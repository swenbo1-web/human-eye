"""Seal 081's verified local originals and fixed experiment source."""
from argparse import ArgumentParser
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

from cleanup081 import ROOT,REPORT,base


HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("archive_seal",HERE.parent/"m6_plugin_first_call_models_008/seal.py")
index = module_from_spec(spec)
spec.loader.exec_module(index)
index.HERE = HERE
index.RAW = ROOT
index.INDEX = HERE/"EVIDENCE.json"
index.INVENTORY = ROOT/"RAW_INVENTORY.json"
index.PARENT = "d631c82076beb196736aa693b99de63f49193b27"
index.CONTRACT = "17fd0ed06af5d8197e91d79be29e372028d08ed4:docs/M6_PLUGIN_REFINE_PREPARE_SELECTED_REFERENCE_081_TASK.md"


def records(root,exclude):
    files,_skipped = base.tree(root,(exclude,))
    rows = []
    for path in files:
        relative = path.relative_to(root)
        if root == ROOT and relative.as_posix() == "coordination/COMPLETION_CALLBACK.json":
            continue
        if "__pycache__" in relative.parts or any(part.lower() in {"auth.json","auth.json.lock","credentials.json"}
                                                  for part in relative.parts):
            continue
        rows.append({"relative":relative.as_posix(),**index.pin(path)})
    return rows


index.records = records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    args = cli.parse_args()
    if args.create:
        cleanup = base.path_inside(ROOT/REPORT/"CLEANUP_RESULT.json",ROOT)
        value = base.read(cleanup)
        owners,counts = value["final_process_check"],value["counts"]
        base.need(not owners["processes"] and not owners["listeners"],"Owned resources still registered")
        base.need(counts["before"]["files"]-counts["after"]["files"] == counts["removed_files"] and
                  counts["before"]["bytes"]-counts["after"]["bytes"] == counts["removed_bytes"],"Logical cleanup counts disagree")
        for path in args.create:
            base.path_inside(Path(path),ROOT)
        print(index.create([cleanup.relative_to(ROOT).as_posix(),*args.create]))
    index.verify()
