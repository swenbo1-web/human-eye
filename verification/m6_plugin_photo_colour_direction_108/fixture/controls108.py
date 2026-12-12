"""Read-only closure of actual native controls and released photos, once all cases are frozen."""
from collections import Counter
from context108 import FIX, ROOT, pin, exact, read, save
from seal108 import verified
import sys


def collect():
    records=[]
    for file in sorted((ROOT/"engineering").rglob("NATIVE_BEFORE.json")):
        slot=file.parent
        raw=read(file)["response"]
        unchanged={}
        for key in ("NATIVE_AFTER_FORECAST","NATIVE_STOPPED","NATIVE_RESTORED","AFTER_ACTUAL_REVERT","NATIVE_AFTER_REVERT"):
            observed=slot/(key+".json")
            if observed.is_file():
                row=read(observed)
                unchanged[key]=dict(stamp=pin(observed),identical=raw==row["response"])
        receipt=slot/"FORECAST.json"
        evidence={}
        if receipt.exists():
            entry=read(receipt)["value"]
            fp=entry.get("footprint",{})
            evidence=dict(source=pin(receipt),status=entry.get("status"),reason=entry.get("reason"),
                          issued=fp.get("proposed_texels"),proposed=[z["texel_top_left"] for z in fp.get("proposed",[])],
                          excluded=Counter(z.get("reason") for z in fp.get("retained",[])))
        records.append(dict(subject=slot.relative_to(ROOT).as_posix(),before=pin(file),controls=unchanged,forecast=evidence))
    workers=[read(f) for f in sorted(FIX.glob("*/PROCESS.json"))]
    work={"count":len(workers),"seconds":sum(p["wall_s"] for p in workers),
          "cpu_seconds":sum(p["peaks"].get("worker_cpu_ns",0) for p in workers)/1e9,
          "peak_working_set_bytes":max((p["peaks"].get("peak_working_set_bytes",0) for p in workers),default=0)}
    assert all(p["reaped"] and not p["terminated"] for p in workers)
    return dict(controls=records,resource=work)


if __name__=="__main__":
    lock=verified(sys.argv[1],sys.argv[3] if len(sys.argv)>3 else "SCORING_LOCK.json")
    save(FIX/sys.argv[2],dict(approved=lock,**collect()))
