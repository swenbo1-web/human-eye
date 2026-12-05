"""Seal the 083 experiment, frozen source, and scoped cleanup receipts."""
from argparse import ArgumentParser
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

from cleanup083 import ROOT,REPORT,base


HERE=Path(__file__).resolve().parents[1]
spec=spec_from_file_location("archive_seal",HERE.parent / "m6_plugin_first_call_models_008/seal.py")
index=module_from_spec(spec)
spec.loader.exec_module(index)
index.HERE=HERE
index.RAW=ROOT
index.INDEX=HERE / "EVIDENCE.json"
index.INVENTORY=ROOT / "RAW_INVENTORY.json"
index.PARENT="c5995212cb4941e3abb0163bf5cb32dc0f3a116d"
index.CONTRACT="eb56793dd8cebce82e0077292f9b8f50646c6fc7:docs/M6_PLUGIN_REFINE_SELECTED_POINT_REINSPECTION_083_TASK.md"


def records(root,excluded):
    files,_=base.tree(root,(excluded,))
    return [{"relative":relative.as_posix(),**index.pin(path)} for path in files
            if (relative:=path.relative_to(root)).as_posix()!="coordination/COMPLETION_CALLBACK.json"
            and "__pycache__" not in relative.parts
            and not any(name.lower() in {"auth.json","auth.json.lock","credentials.json"} for name in relative.parts)]


index.records=records


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    args=cli.parse_args()
    if args.create:
        cleanup=base.path_inside(ROOT/REPORT/"CLEANUP_RESULT.json",ROOT)
        details=base.read(cleanup)
        counts=details["counts"]
        owners=details["final_process_check"]
        base.need(not owners["processes"] and not owners["listeners"],"Owned resources still present")
        base.need(counts["before"]["files"]-counts["after"]["files"]==counts["removed_files"] and
                  counts["before"]["bytes"]-counts["after"]["bytes"]==counts["removed_bytes"],"Cleanup accounting mismatch")
        entries = [base.path_inside(ROOT / name, ROOT).relative_to(ROOT).as_posix() for name in args.create]
        print(index.create([cleanup.relative_to(ROOT).as_posix(), *entries]))
    index.verify()
