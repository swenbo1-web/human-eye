"""Regression of the approved-reference ordinary path with the optional feature unused."""
from pathlib import Path
import traceback

import run037 as run

ROOT=run.ROOT
old,live=run.old,run.live
need,read,pin,put,checked=run.need,run.read,run.pin,run.put,run.checked


def main():
    source=run.select("candidate_compact").product()
    out=ROOT/"ordinary_profile/approved_reference"
    out.parent.mkdir(exist_ok=True)
    row=old.previous.row("face")
    reg=read(checked(row["registration"]))
    baseline=ROOT.with_name("M6-PLUGIN-REFINE-REMAINING-REACH-036")/"engineering/ordinary_stock_001/face_open/ORIGINAL_MEASURE.json"
    truth=read(baseline)["result"]
    owner=None
    t0=old.now()
    result={"status":"failed","stock_receipt":pin(baseline)}
    try:
        gui=old.BASE.load_owner()
        gui.ASSET_SHAS={row["asset"]["sha256"]:"face_ref_regression_037"}
        support=gui.prepare()
        owner=old.STD.boot(out,row,source,support,gui)
        old.REPAIR.prepare_owner(owner,out,reg["object_name"])
        config=old.previous.configure(out,owner,row,source,support)
        before=old.BASE.probe(owner,out,"ORIGINAL_NATIVE",reg["object_name"])
        with old.REPAIR.r1.client(out/"ordinary",config,source["identity"]) as client:
            put(out/"TOOLS.json",client.rpc("tools/list",{}))
            current=old.BASE.observe(client,reg)
            scope=live.ok(old.ask(client,out,"BOUND","bind",**{
              **old.BASE.scope_request(current,reg),"goal":"repair_measured"}),"bound")
            measured=live.ok(old.ask(client,out,"APPROVED_REFERENCE_MEASURE","measure",
                              scope_ref=scope["scope_ref"],measurement_detail="points"),"measured")
        keys=("target_depth_mm","thresholds_mm","reference","points","evaluated_geometry_sha256")
        need(all(measured[k]==truth[k] for k in keys if k in truth) and
             old.BASE.probe(owner,out,"AFTER_MEASURE",reg["object_name"])==before and
             not measured.get("local_profile") and measured["writes"]==0,"Stock approved-reference evidence drifted")
        result.update(status="verified",matched_fields=[k for k in keys if k in truth],
                      candidate_receipt=pin(out/"APPROVED_REFERENCE_MEASURE.json"))
    except Exception:
        result["error"]=traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            result["shutdown"]=old.REPAIR.r1.closed_owner(owner)
        out.mkdir(exist_ok=True,parents=True)
        result["wall_ns"]=old.now()-t0
        put(out/"RESULT.json",result)
        print(result["status"])


if __name__=="__main__":
    main()
