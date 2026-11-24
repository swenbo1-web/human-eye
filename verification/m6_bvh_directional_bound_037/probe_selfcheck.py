"""Check the shadow sidecar counts a strictly hidden gap and retains equality."""
from collections import Counter
from types import SimpleNamespace

from driver import RAW, pin, save
from shadow import Shadow, enclosed, interval_gap, perf_counter_ns


def point_leaf(point, face):
    return (point,point,1,[face],None,None)


def main():
    origin = (0,0,0)
    far = (2,2,0)
    peer = (3,1,0)
    left = (origin,far,2,None,point_leaf(origin,0),point_leaf(far,1))
    right = point_leaf(peer,0)
    prepared = [[((origin,),),((far,),)],[((peer,),)]]
    budget = SimpleNamespace(counts=Counter())
    # Before the held pair, an already exact incumbent is sqrt(3/2). The
    # child-envelope gap squared divided by norm squared is exactly 2.
    best=(3,2,("prior_exact",))
    axis=(1,-1,0)
    assert enclosed(left,axis)==(0,0)
    assert interval_gap(enclosed(left,axis),enclosed(right,axis))==2
    monitor=Shadow(prepared,(left,right),0)
    monitor.consider(0,left,right,best,SimpleNamespace(best=best,axis=axis,cutoff=1,epoch=1),budget)
    for serial in (1,2):
        tok=monitor.before_push(serial,budget)
        budget.counts.update({"queue_pushes":1,"work_units":2})
        monitor.after_push(tok,budget)
    # The unchanged loop would dequeue and exclude both strict descendants
    # by node AABB. Emulate that bookkeeping, not any geometry call.
    for serial in (1,2):
        budget.counts.update({"node_pair_visits":1,"work_units":1})
        monitor.begin(serial,budget,perf_counter_ns())
        budget.counts.update({"subtree_pruned_pairs":1,"witness_projection_credit_node_units":1})
        monitor.end(budget)
    positive=monitor.receipt()
    assert positive["stats"]["strict_only_child_envelope"]==1
    proof=positive["root_receipts"][0]
    assert proof["baseline_later_pruned_pairs"]==2
    assert proof["baseline_descendants"]["narrow_phase_pairs"]==0
    bound=(2,1,("prior_exact",))
    equal=Shadow(prepared,(left,right),0)
    equal.consider(0,left,right,bound,SimpleNamespace(best=bound,axis=axis,cutoff=2,epoch=1),budget)
    equality=equal.receipt()
    assert equality["stats"]["projected_nodes"]==1 and not equality["root_receipts"]
    cap=Shadow(prepared,(left,right),0)
    cap.coord_bits=512
    cap.consider(0,left,right,best,SimpleNamespace(best=best,axis=axis,cutoff=1,epoch=1),budget)
    overflow=cap.receipt()
    assert overflow["stats"]["local_bits_skipped"]==1 and not overflow["root_receipts"]
    result=save(RAW/"offline/SMALL_SHADOW_CONTROL.json",{"status":"pass","solver_calls":0,
        "scope":"deterministic pre-existing test geometry; simulated original node event bookkeeping, not a workload or benchmark",
        "candidate_gap":2,"parent_gap":0,"strict":positive,"equality":equality,"width_fallback":overflow})
    print(result)


if __name__=="__main__":
    main()
