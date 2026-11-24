"""Control-only fault on the second admitted D48 pair through original MCP/cache."""
from __future__ import annotations

import argparse
import io
import json
import multiprocessing as mp

from evidence import HERE, RAW, SITE, SOURCE, add_product_path, module, pin, read, save, verify_installed, write
from run import ArchivedCapture, RecordPath, cache_view


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag",choices=("initial","recovery_01"),default="initial")
    parser.add_argument("--reconcile",action="store_true")
    args=parser.parse_args()
    if args.reconcile:
        return reconcile(RAW/"entry_faults"/args.tag)
    verify_installed()
    add_product_path()
    from human_eye_plugin import live_service, live_spatial_mcp, scene_cache, task_query
    import numpy as np
    root=RAW/"entry_faults"/args.tag
    root.mkdir(parents=True,exist_ok=False)
    capture=module("_038_frozen_capture_for_faults",HERE/"capture.py")
    for label in ("kernel_failure","bad_binding","late_delivery"):
        out=root/label
        out.mkdir()
        host=ArchivedCapture(capture)
        request=host.select("D48","cold")
        request=dict(request,id="038-fault-"+label)
        config=save(out/"CONFIG.json",{"schema_version":"1.0","enabled":True,"observe_on_prompt":False,
            "project_root":str(SITE),"state_file":str(out/"STATE.json"),"audit_file":str(out/"AUDIT.jsonl"),
            "request_budget_s":2.5 if label=="late_delivery" else 30.,
            "expected_identity":{"source_sha256":SOURCE}})
        scope=live_service.LiveSpatialService(config["path"],host,production_mode=True)
        path=RecordPath("S1",np,live_service,task_query,scene_cache,host,None)
        path.reset(request["id"])
        path.qa_fault=label
        incoming=(json.dumps(request,separators=(",",":"))+"\n")
        write(out/"REQUEST.jsonl",incoming.encode())
        reply=io.StringIO()
        try:
            with path.attach():
                live_spatial_mcp.run_stdio_mcp_server(scope,input_stream=io.StringIO(incoming),output_stream=reply)
        finally:
            closed=path.owner.close()
            write(out/"RESPONSE.jsonl",reply.getvalue().encode())
            record={"case":label,"scope":"control only; second admitted cold pair deliberate fault",
                 "counts":path.owner.counts,"events":path.owner.events,"cleanup":closed,
                 "computed_prefix":path.pairs,"actual_lru_lookups":path.lookups,
                 "cache_after_terminal_response":cache_view(scope._read_context.scene_cache)}
            receipt=save(out/"RUN.json",record)
    reconcile(root)


def reconcile(root):
    outcomes=[]
    for label in ("kernel_failure","bad_binding","late_delivery"):
        out=root/label
        response=read(out/"RESPONSE.jsonl")
        record=read(out/"RUN.json")
        content=json.loads(response["result"]["content"][0]["text"])
        expected="expired" if label=="late_delivery" else "error"
        assert response["result"]["isError"] is True and content["status"]==expected
        assert content["automatic_retry"] is False
        assert record["counts"]=={"dispatched":2,"started":2,"completed":2,"accepted":1,"discarded":1}
        closed=record["cleanup"]
        assert closed["joined"] and closed["ipc_closed"] and closed["exit_code"]==0
        evaluations=record["computed_prefix"]
        lookups=record["actual_lru_lookups"]
        assert len(evaluations)==len(lookups)==2
        assert record["cache_after_terminal_response"]["order"]==[lookups[0]["key"]]
        assert lookups[1]["key"] not in record["cache_after_terminal_response"]["order"]
        if label=="late_delivery":
            assert closed["finished_after_discard_unaccepted"][0]["message"]["status"]=="ok"
        outcomes.append({"case":label,"artifact":pin(out/"RUN.json"),"public_status":content["status"],
                         "accepted_prefix":1,"failed_pair_cached":False,"later_jobs_dispatched":0,
                         "terminal_success_published":False})
    assert not mp.active_children()
    print(save(root/"RESULT.json",{"status":"pass","scope":"offline reconciliation of immutable physical-worker fault receipts",
                                   "rerun_requests":0,"cases":outcomes}))



if __name__=="__main__":
    mp.freeze_support()
    main()
