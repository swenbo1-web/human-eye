"""Offline receipt-parser compatibility. Does not modify the frozen code, measurements or method."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import need, save, pin, loaded, read, HERE, verify_sources, sources_lock, ensure_isolated
import intake
import schedule

original = intake.tuple_for


def interpret(snap,pair,data,current,points):
    if data["status"]=="unknown":
        # 116 BASE carries an explicitly null candidate on a measured refusal.
        need("candidate" in data and data["candidate"] is None and not data["trial_authorized"]
             and data["writes"]==0 and not data["geometry_edit_authorized"])
        return None
    return original(snap,pair,data,current,points)


def resume(folder,expected,version):
    table = pin(folder/"MEASURED.json")
    need(table["sha256"]==expected)
    locked = loaded(loaded(table)["lock"])
    verify_sources(locked["files"])
    changes = sources_lock([HERE/"score_resume.py"])
    save(folder/(version+"_METHOD.json"),dict(files=changes, original=table,
         first="parser required absent candidate in every unknown, failed on G12 after G11",
         rule="for measured unknown require explicit null candidate and no trial or authorization",
         unchanged="all primary algorithms, inputs, registries, denominators, acquired measurements"))
    intake.tuple_for = interpret
    result = schedule.evaluate(folder,expected,version)
    verify_sources(changes)
    return result


if __name__=="__main__":
    ensure_isolated()
    print(resume(Path(sys.argv[1]).resolve(strict=True),*sys.argv[2:]))
