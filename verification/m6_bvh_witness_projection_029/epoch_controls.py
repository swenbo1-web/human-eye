"""Narrow 029 synthetic epoch/order control; no archived assets or Blender."""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import importlib
import json
from pathlib import Path
import sys
import time
from types import ModuleType

HERE=Path(__file__).resolve().parent
EXPECTED_D_SHA="4788d538081bd8337bc1e20bd39abb11739f89e1b86c556e8f34be8e73f09950"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    sys.path.insert(0,str(HERE))
    import test_controls as common
    oracle=common.load('_epoch029_independent',HERE/'oracle.py')
    package=ModuleType('_epoch029_D')
    package.__path__=[str(HERE/'private/runtime/D/repo/human_eye_plugin')]
    sys.modules[package.__name__]=package
    kernel=importlib.import_module(package.__name__+'.surface_proximity')
    source=common.artifact(kernel.__file__)
    assert source['sha256']==EXPECTED_D_SHA
    left=common.Mesh('left',[(0.,0.,0.)],[(0,0,0)])
    right=common.Mesh('right',[(5.,0.,0.),(-5.,10.,-10.),(11.,-2.,-10.),(3.,4.,10.)],
                      [(0,0,0)]*16+[(1,2,3)]*256)
    truth=oracle.exhaustive(left,right)
    assert truth['distance_squared']==25 and truth['input_pair']==(0,0)
    actual_states=[]
    all_runs=[]
    original_build=kernel._WitnessProjection.from_best
    original_pair=kernel._nearest_pair
    original_prunes=kernel._WitnessProjection.prunes
    active={}

    def build(cls,best,budget):
        state=original_build(best,budget)
        assert state is not False
        assert state.intervals==({}, {})
        assert all(state.intervals[side] is not prior.intervals[oldside]
                   for prior in actual_states for side in (0,1) for oldside in (0,1))
        actual_states.append(state)  # retain identities across epochs and queries
        active['epochs'].append(dict(epoch=state.epoch,completed_exact=budget.counts['witness_projection_completed_exact'],
            axis=list(state.axis),norm_squared=state.norm_squared,cutoff=state.cutoff,
            best_squared=str(Fraction(best[0],best[1])),interval_maps_initially_empty=True,
            maps_distinct_from_every_prior_epoch_and_query=True))
        return state

    def pair(a,b,best,budget,plane_distances=None):
        candidate=original_pair(a,b,best,budget,plane_distances)
        prepared=active['holder']['pair'][4]
        rows=(next(i for i,t in enumerate(prepared[0]) if t is a),
              next(i for i,t in enumerate(prepared[1]) if t is b))
        active['exact_order'].append(dict(input_pair=list(rows),
            completed_ordinal=len(active['exact_order'])+1,
            result_squared=str(Fraction(candidate[0],candidate[1]))))
        return candidate

    def prunes(self,i,j,a,b,budget):
        result=original_prunes(self,i,j,a,b,budget)
        active['tests'].append(dict(epoch=self.epoch,input_pair=[i,j],pruned=result,
            left_interval=list(self.intervals[0][i]),right_interval=list(self.intervals[1][j])))
        return result

    kernel._WitnessProjection.from_best=classmethod(build)
    kernel._nearest_pair=pair
    kernel._WitnessProjection.prunes=prunes
    begun=time.perf_counter_ns()
    try:
        previous=None
        for index in range(2):
            holder={}
            active=dict(holder=holder,epochs=[],exact_order=[],tests=[])
            options={} if previous is None else dict(_prepared_pair=previous['pair'],_prepared_trees=previous['trees'])
            result=kernel.measure_surface_proximity(left,right,lambda stage:None,retain_exact_rank=True,
                retain_witness_triangles=True,_prepared_holder=holder,**options)
            proof=common.validate(result,holder,left,right,truth,oracle)
            assert result['distance_m']==5. and tuple(result['witness_triangle_indices'])==(0,0)
            earliest=next(row['completed_ordinal'] for row in active['exact_order'] if row['input_pair']==[0,0])
            assert earliest>64
            assert len(active['epochs'])>=3 and result['work']['witness_projection_invalidations']>=3
            assert all(not row['pruned'] for row in active['tests'])
            assert len({tuple(row['axis']) for row in active['epochs']})>=2
            assert bool(result['work'].get('shared_trees',False)) is (index==1)
            all_runs.append(dict(query=index+1,proof=proof,work=result['work'],
                canonical_row_0_first_exact_completed_ordinal=earliest,epochs=active['epochs'],
                exact_call_order=active['exact_order'],projection_tests=active['tests'],
                maps_distinct_from_prior_queries=True))
            previous=holder
    finally:
        kernel._WitnessProjection.from_best=original_build
        kernel._nearest_pair=original_pair
        kernel._WitnessProjection.prunes=original_prunes
    receipt=dict(schema='m6-029-synthetic-epoch-control-v1',status='PASS',source=common.artifact(__file__),
        kernel=source,oracle=common.artifact(HERE/'oracle.py'),fixture=dict(left=left.to_dict(),right=right.to_dict()),
        runs=all_runs,elapsed_ns=time.perf_counter_ns()-begun,Blender_started=False,archived_cases_run=0,
        instrumentation='process-local wrappers record original exact returns and accepted state/cache identities; source files unchanged')
    ref=common.save(args.output/'RESULT.json',receipt)
    print(json.dumps(dict(status='PASS',result=ref,elapsed_ns=receipt['elapsed_ns']),indent=2))


if __name__=='__main__':
    main()
