"""Seal the finished 085 raw archive after the scoped cleanup and cold reopens."""
from argparse import ArgumentParser
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

from cleanup085 import ROOT,REPORT,base


HERE=Path(__file__).resolve().parents[1]
spec=spec_from_file_location("archive_seal",HERE.parent/"m6_plugin_first_call_models_008/seal.py")
index=module_from_spec(spec)
spec.loader.exec_module(index)
index.HERE=HERE
index.RAW=ROOT
index.INDEX=HERE/"EVIDENCE.json"
index.INVENTORY=ROOT/"RAW_INVENTORY.json"
index.PARENT="d0fd9bfedd6fcfdb26d5d669d4d31512c35c37c1"
index.CONTRACT="b7e1f960041448f762acd3f912d8a4b62e16a1bc:docs/M6_PLUGIN_REFINE_OBSERVATION_TO_TRIAL_085_TASK.md"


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
        receipt=base.path_inside(ROOT/REPORT/"CLEANUP_RESULT.json",ROOT)
        result=base.read(receipt)
        counts=result["counts"]
        owner=result["final_process_check"]
        base.need(not owner["processes"] and not owner["listeners"],"Private resources not released")
        base.need(counts["before"]["files"]-counts["after"]["files"]==counts["removed_files"] and
                  counts["before"]["bytes"]-counts["after"]["bytes"]==counts["removed_bytes"],"Cleanup accounting mismatch")
        for path in args.create:
            base.path_inside(Path(path),ROOT)
        print(index.create([receipt.relative_to(ROOT).as_posix(),*args.create]))
    index.verify()
