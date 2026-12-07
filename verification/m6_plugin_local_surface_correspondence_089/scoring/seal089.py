"""Freeze the final 089 evidence index, after scoped cleanup and artifact reopening."""
from argparse import ArgumentParser
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

from cleanup089 import ROOT,REPORT,base


HERE=Path(__file__).resolve().parents[1]
spec=spec_from_file_location("archive_seal",HERE.parent/"m6_plugin_first_call_models_008/seal.py")
archive=module_from_spec(spec)
spec.loader.exec_module(archive)
archive.HERE,archive.RAW=HERE,ROOT
archive.INDEX=HERE/"EVIDENCE.json"
archive.INVENTORY=ROOT/"RAW_INVENTORY.json"
archive.PARENT="a84460b7a9553e936fc7517bac30c7306ed630d1"
archive.CONTRACT="5939ffc11d83e0447a852f4c4b044d6e0493b600:docs/M6_PLUGIN_LOCAL_SURFACE_CORRESPONDENCE_089_TASK.md"


def records(root,excluded):
    files,_=base.tree(root,(excluded,))
    return [{"relative":relative.as_posix(),**archive.pin(path)} for path in files
            if (relative:=path.relative_to(root)).as_posix()!="coordination/COMPLETION_CALLBACK.json" and
            "__pycache__" not in relative.parts and not any(piece.lower() in {"auth.json","auth.json.lock","credentials.json"} for piece in relative.parts)]


archive.records=records


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    args=cli.parse_args()
    if args.create:
        path=base.path_inside(ROOT/REPORT/"CLEANUP_RESULT.json",ROOT)
        result=base.read(path)
        counts=result["counts"]
        final=result["final_process_check"]
        base.need(not final["processes"] and not final["listeners"],"Scoped processes/listeners remain live")
        base.need(counts["before"]["files"]-counts["after"]["files"]==counts["removed_files"] and
                  counts["before"]["bytes"]-counts["after"]["bytes"]==counts["removed_bytes"],"Actual cleanup did not match its journal")
        for source in args.create:
            base.path_inside(Path(source),ROOT)
        print(archive.create([path.relative_to(ROOT).as_posix(),*args.create]))
    archive.verify()
