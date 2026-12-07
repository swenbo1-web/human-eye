"""Seal 088 after its observed reclamation and verified artifacts."""
from argparse import ArgumentParser
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from cleanup088 import ROOT, REPORT, base


HERE = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("archive_seal", HERE.parent / "m6_plugin_first_call_models_008/seal.py")
index = module_from_spec(spec)
spec.loader.exec_module(index)
index.HERE = HERE
index.RAW = ROOT
index.INDEX = HERE / "EVIDENCE.json"
index.INVENTORY = ROOT / "RAW_INVENTORY.json"
index.PARENT = "f178edd8ea14c894ee32cbef1f9112b96fd08251"
index.CONTRACT = "0c164256a232a510af262172b3a66eb9e4bfbf00:docs/M6_PLUGIN_REFINE_REFERENCE_SHAPE_INTENT_088_TASK.md"


def records(root, excluded):
    files, _ = base.tree(root, (excluded,))
    return [{"relative": relative.as_posix(), **index.pin(path)} for path in files
            if (relative := path.relative_to(root)).as_posix() != "coordination/COMPLETION_CALLBACK.json"
            and "__pycache__" not in relative.parts
            and not any(name.lower() in {"auth.json", "auth.json.lock", "credentials.json"} for name in relative.parts)]


index.records = records


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--create", nargs="+")
    options = cli.parse_args()
    if options.create:
        receipt = base.path_inside(ROOT / REPORT / "CLEANUP_RESULT.json", ROOT)
        result = base.read(receipt)
        counts = result["counts"]
        closure = result["final_process_check"]
        base.need(not closure["processes"] and not closure["listeners"], "Private resources remain live")
        base.need(counts["before"]["files"] - counts["after"]["files"] == counts["removed_files"] and
                  counts["before"]["bytes"] - counts["after"]["bytes"] == counts["removed_bytes"], "Cleanup accounting mismatch")
        for path in options.create:
            base.path_inside(Path(path), ROOT)
        print(index.create([receipt.relative_to(ROOT).as_posix(), *options.create]))
    index.verify()
