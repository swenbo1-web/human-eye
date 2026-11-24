"""Seal 037 local raw files and generate the index used by independent review."""
from __future__ import annotations

import argparse
from pathlib import Path
import json

from driver import HERE, RAW, pin, save


def files_under(root):
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_relative_to(root/"sealed"):
            value=pin(path)
            assert Path(value["path"]).is_relative_to(root.resolve())
            yield {"relative_path":path.relative_to(root).as_posix(),
                   "bytes":value["bytes"],"sha256":value["sha256"]}


def seal():
    raw=list(files_under(RAW))
    assert raw
    manifest=save(RAW/"sealed/RAW_EVIDENCE.json",{"cycle_id":"M6-037-BVH-DIRECTIONAL-BOUND",
                  "root":str(RAW),"count":len(raw),"total_bytes":sum(row["bytes"] for row in raw),"files":raw})
    for row in raw:
        ref=pin(RAW/row["relative_path"])
        assert ref["bytes"]==row["bytes"] and ref["sha256"]==row["sha256"]
    output={
        "cycle_id":"M6-037-BVH-DIRECTIONAL-BOUND","result":pin(HERE/"RESULTS.json"),
        "report":pin(HERE/"REPORT.md"),"task":pin(HERE/"TASK.md"),"raw_manifest":manifest,
        "raw_count":len(raw),"raw_total_bytes":sum(row["bytes"] for row in raw),"raw_sha256_verified":True
    }
    with (HERE/"EVIDENCE.json").open("x",encoding="utf8",newline="\n") as stream:
        json.dump(output,stream,indent=2,ensure_ascii=False)
        stream.write("\n")
    return output


if __name__=="__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(seal(),ensure_ascii=False))
