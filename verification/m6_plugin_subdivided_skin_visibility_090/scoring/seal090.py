"""Seal the 090 audit only after scoped de-duplication and independent asset reopening."""
from argparse import ArgumentParser
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path

from cleanup090 import ROOT, REPORT, base


HERE=Path(__file__).resolve().parents[1]
spec=spec_from_file_location("archive_seal",HERE.parent/"m6_plugin_first_call_models_008"/"seal.py")
archive=module_from_spec(spec)
spec.loader.exec_module(archive)
archive.HERE,archive.RAW=HERE,ROOT
archive.INDEX=HERE/"EVIDENCE.json"
archive.INVENTORY=ROOT/"RAW_INVENTORY.json"
archive.PARENT="d563b20a0d9e820d75f9279d2bc017e4e0971273"
archive.CONTRACT="d570fb59dd21dae03f702e411065c672804d5de4:docs/M6_PLUGIN_SUBDIVIDED_SKIN_VERTEX_VISIBILITY_090_TASK.md"


def records(root,excluded):
    files,_=base.tree(root,(excluded,))
    return [{"relative":relative.as_posix(),**archive.pin(path)} for path in files
            if (relative:=path.relative_to(root)).as_posix()!="coordination/COMPLETION_CALLBACK.json" and
            "__pycache__" not in relative.parts and not any(part.lower() in {"auth.json","auth.json.lock","credentials.json"} for part in relative.parts)]


archive.records=records


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--create",nargs="+")
    args=cli.parse_args()
    if args.create:
        path=base.path_inside(ROOT/REPORT/"CLEANUP_RESULT.json",ROOT)
        facts=base.read(path)
        counts=facts["counts"]
        final=facts["final_process_check"]
        base.need(not final["processes"] and not final["listeners"],"Isolated native process or port is still active")
        base.need(facts["actual_previous_historical_cold_open"]["owned_handle_waited"] is True and
                  facts["actual_previous_historical_cold_open"]["exit_code"]==0,
                  "No actual older historical Blender source was confirmed after deletion")
        base.need(counts["before"]["files"]-counts["after"]["files"]==counts["removed_files"] and
                  counts["before"]["bytes"]-counts["after"]["bytes"]==counts["removed_bytes"],"Actual cleanup totals do not match")
        for source in args.create:
            base.path_inside(Path(source),ROOT)
        print(archive.create([path.relative_to(ROOT).as_posix(),*args.create]))
    archive.verify()
