"""Pin post-cleanup 077 originals and sources without placing assets in Git."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from cleanup077 import ROOT, REPORT, path_inside, read


HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("inventory077", HERE.parent / "m6_plugin_first_call_models_008" / "seal.py")
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)
inventory.HERE = HERE
inventory.RAW = ROOT
inventory.INDEX = HERE / "EVIDENCE.json"
inventory.INVENTORY = ROOT / "RAW_INVENTORY.json"
inventory.PARENT = "5077af01d9360225939382ea73b10bb6cc8302f0"
inventory.CONTRACT = "b23ca4061bba40a3e70a557b9a106f06a2558fd5:docs/M6_PLUGIN_MODEL_GUIDED_REFERENCE_077_TASK.md"
read_records = inventory.records


def records(root, exclude):
    return [row for row in read_records(root, exclude)
            if root != ROOT or row["relative"] != "coordination/COMPLETION_CALLBACK.json"]


inventory.records = records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    args = cli.parse_args()
    if args.create:
        cleanup = ROOT / REPORT / "CLEANUP_RESULT.json"
        path_inside(cleanup, ROOT)
        for name in args.create:
            path_inside(Path(name), ROOT)
        counts = read(cleanup)["counts"]
        if counts["before"]["files"] - counts["after"]["files"] != counts["removed_files"]:
            cli.error("cleanup actual file totals are inconsistent")
        if counts["before"]["bytes"] - counts["after"]["bytes"] != counts["removed_bytes"]:
            cli.error("cleanup actual byte totals are inconsistent")
        print(inventory.create([cleanup.relative_to(ROOT).as_posix(), *args.create]))
    inventory.verify()
