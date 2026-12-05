"""Seal the cleaned 078 original evidence and the matching verification source."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from cleanup078 import ROOT, REPORT, base, path_inside, read


HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("archive_seal",HERE.parent/"m6_plugin_first_call_models_008/seal.py")
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)
inventory.HERE = HERE
inventory.RAW = ROOT
inventory.INDEX = HERE/"EVIDENCE.json"
inventory.INVENTORY = ROOT/"RAW_INVENTORY.json"
inventory.PARENT = "a6e839c8306d819900d24a732d037c71ab5981be"
inventory.CONTRACT = "81ba55fd316cd5dba6b95302a1064d17bb2d6cd3:docs/M6_PLUGIN_BOUND_REFERENCE_TO_PREVIEW_078_TASK.md"
def records(root, exclude):
    files,_ = base.tree(root,(exclude,))
    entries = []
    for path in files:
        relative = path.relative_to(root)
        if (root==ROOT and relative.as_posix()=="coordination/COMPLETION_CALLBACK.json" or
                "__pycache__" in relative.parts or any(part.lower() in
                {"auth.json","credentials.json","auth.json.lock"} for part in relative.parts)):
            continue
        entries.append({"relative":relative.as_posix(),**inventory.pin(path)})
    return entries


inventory.records = records

if __name__=="__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        cleanup = path_inside(ROOT/REPORT/"CLEANUP_RESULT.json",ROOT)
        for name in args.create:
            path_inside(Path(name),ROOT)
        result = read(cleanup)
        count = result["counts"]
        owners = result["final_process_check"]
        if (owners["processes"] or owners["listeners"] or
                count["before"]["files"] - count["after"]["files"] != count["removed_files"] or
                count["before"]["bytes"] - count["after"]["bytes"] != count["removed_bytes"]):
            cli.error("Cleanup did not verify its file totals and final lease closure")
        print(inventory.create([cleanup.relative_to(ROOT).as_posix(),*args.create]))
    inventory.verify()
