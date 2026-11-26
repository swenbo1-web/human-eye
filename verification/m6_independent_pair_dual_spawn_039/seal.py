"""Hash and independently check the local 039 raw inventory."""
import json
from pathlib import Path
from common import HERE, RAW, pin, save


def main():
    rows=[]
    for path in sorted(RAW.rglob("*")):
        if path.is_file() and not path.is_relative_to(RAW/"sealed"):
            ref=pin(path)
            assert Path(ref["path"]).is_relative_to(RAW.resolve())
            rows.append({"relative_path":path.relative_to(RAW).as_posix(),"bytes":ref["bytes"],"sha256":ref["sha256"]})
    out=save(RAW/"sealed/RAW_EVIDENCE.json",{"cycle_id":"M6-039-INDEPENDENT-PAIR-DUAL-SPAWN",
          "root":str(RAW),"count":len(rows),"bytes":sum(row["bytes"] for row in rows),"files":rows})
    for row in rows:
        check=pin(RAW/row["relative_path"])
        assert check["sha256"]==row["sha256"] and check["bytes"]==row["bytes"]
    result={"cycle_id":"M6-039-INDEPENDENT-PAIR-DUAL-SPAWN","count":len(rows),
            "bytes":sum(row["bytes"] for row in rows),"raw":out,"report":pin(HERE/"REPORT.md"),
            "results":pin(HERE/"RESULTS.json"),"input_freeze":pin(RAW/"freeze/FREEZE_DELIVERY.json"),
            "task":pin(HERE/"TASK.md"),"hashes_verified":True}
    with (HERE/"EVIDENCE.json").open("xb") as stream:
        stream.write((json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode())
    print(result)


if __name__=="__main__":
    main()
