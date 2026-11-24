"""Exercise physical Windows worker binding, late receipt, failure and reaping."""
from __future__ import annotations

import argparse
import multiprocessing as mp
import time
from types import SimpleNamespace

from evidence import RAW, add_product_path, save, verify_installed
from spawn_worker import OneWorker, ParentDeadline, WorkerRejected, enough_transport_reserve


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag",default="initial",choices=("initial","recovery_01","recovery_02"))
    args=parser.parse_args()
    verify_installed()
    add_product_path()
    import numpy as np
    from human_eye_plugin.surface_proximity import measure_surface_proximity
    a=SimpleNamespace(vertices=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]],dtype="<f8"),
                      faces=np.array([[0,1,2]],dtype="<i8"))
    b=SimpleNamespace(vertices=a.vertices+np.array([0.,0.,.25]),faces=a.faces)
    base=measure_surface_proximity(a,b,lambda _:None,retain_exact_rank=True,retain_witness_triangles=True)
    binding={"request":"small_control","capture_sha256":"a"*64,"left":"one","right":"two","generation":["QA",1,1]}
    root=RAW/"worker_controls"/args.tag
    root.mkdir(parents=True,exist_ok=False)
    cases={}
    inert=OneWorker()
    assert not enough_transport_reserve(time.monotonic()+.1,False)
    assert not enough_transport_reserve(time.monotonic()-1,False)
    assert inert.process is None and inert.counts["dispatched"]==0
    cases["near_deadline_predispatch_fallback"]={"status":"pass","counts":inert.counts}
    for label in ("valid","kernel_failure","bad_binding","kernel_expiry","late_delivery"):
        owner=OneWorker()
        error=None
        value=None
        opened=time.perf_counter_ns()
        try:
            # Prestart the actual transport for these small lifecycle-only
            # controls. The real nearest request starts lazily inside budget.
            owner.start(time.monotonic()+6.)
            allowance=.150 if label in ("kernel_expiry","late_delivery") else 4.
            deadline=time.monotonic()+allowance
            try:
                value=owner.solve(np,a,b,binding,deadline,{"retain_exact_rank":True,"retain_witness_triangles":True},
                                  None if label=="valid" else label)
            except (ParentDeadline,WorkerRejected) as exc:
                error=type(exc).__name__+":"+str(exc)
        finally:
            close=owner.close()
        receipt={"case":label,"error":error,"counts":owner.counts,"events":owner.events,
                 "received_value":value,"cleanup":close,"exercise_wall_ns":time.perf_counter_ns()-opened}
        save(root/(label+".json"),receipt)
        assert close["joined"] and close["ipc_closed"] and close["exit_code"]==0
        assert close["process_handle_closed"] and not close["force_terminated_owned_only"]
        assert owner.counts["dispatched"]==owner.counts["started"]==owner.counts["completed"]==1
        if label=="valid":
            assert owner.counts["accepted"]==1 and owner.counts["discarded"]==0
            assert value==base
        else:
            assert owner.counts["accepted"]==0 and owner.counts["discarded"]==1
            assert value is None and error is not None
        if label in ("kernel_expiry","late_delivery"):
            assert close["finished_after_discard_unaccepted"]
            late=close["finished_after_discard_unaccepted"][0]["message"]
            assert late["status"]==("expired" if label=="kernel_expiry" else "ok")
        cases[label]={k:receipt[k] for k in ("error","counts","exercise_wall_ns")}
    print(save(root/"RESULT.json",{"status":"pass","scope":"single-process-per-case physical Pipe; small control geometry only",
                "cases":cases,"main_workload_runs":0,"automatic_recomputations":0}))


if __name__=="__main__":
    mp.freeze_support()
    main()
