"""Index every retained raw file, leaving the one-time handoff receipt separate."""
from __future__ import annotations

import json
from pathlib import Path

from evidence import HERE, RAW, pin, save


def seal():
    members=[]
    for path in sorted(RAW.rglob("*")):
        if not path.is_file() or path.is_relative_to(RAW/"sealed"):
            continue
        ref=pin(path)
        assert Path(ref["path"]).is_relative_to(RAW.resolve())
        members.append({"relative_path":path.relative_to(RAW).as_posix(),"bytes":ref["bytes"],"sha256":ref["sha256"]})
    assert members
    out=save(RAW/"sealed/RAW_EVIDENCE.json",{"cycle_id":"M6-038-NEAREST-WINDOWS-SPAWN",
                 "root":str(RAW),"count":len(members),"bytes":sum(row["bytes"] for row in members),"files":members})
    for row in members:
        ref=pin(RAW/row["relative_path"])
        assert ref["sha256"]==row["sha256"] and ref["bytes"]==row["bytes"]
    answer={"cycle_id":"M6-038-NEAREST-WINDOWS-SPAWN","report":pin(HERE/"REPORT.md"),
            "result":pin(HERE/"RESULTS.json"),"inputs":pin(HERE/"INPUTS.json"),"task":pin(HERE/"TASK.md"),
            "raw_manifest":out,"raw_count":len(members),"raw_bytes":sum(row["bytes"] for row in members),"verified_all":True}
    with (HERE/"EVIDENCE.json").open("x",encoding="utf8",newline="\n") as stream:
        json.dump(answer,stream,indent=2,ensure_ascii=False)
        stream.write("\n")
    print(json.dumps(answer,ensure_ascii=False))


if __name__=="__main__":
    seal()
