"""Compare complete reducers with matched C++ and Rust SAH splitters on sealed 060 packets."""
import argparse
from collections import Counter
import gc
from itertools import permutations
import json
from pathlib import Path
import random
import sys
from time import perf_counter_ns
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ORDERED = HERE.parent/'bvh_ordered'
sys.path[:0] = [str(ORDERED),str(HERE),str(HERE.parent)]
from adaptive_pool import bind, check, digest
from adaptive_study import rotating, write
from bvh_ordered.field import load, monitored
from run_bvh_live_051 import sha
from scan_profile import continuation, load_fixture, replay as traced_replay

CASES = ('G60_first','Assembly_first','Panels_first','Contact_control')


class Ledger:
    def __init__(self, stop=None):
        self.events = []
        self.stop = stop

    def consume(self, amount, stage):
        self.events.append((stage,amount))
        if len(self.events) == self.stop:
            raise InterruptedError

    def checkpoint(self, stage):
        self.consume(None,stage)


def boundaries(builders):
    rng = random.Random(6101)
    totals = Counter()
    signatures = []
    def flat(n,limit,constant=False):
        out = []
        for i in range(n):
            xyz = [rng.randrange(-limit,limit+1) for _ in range(3)]
            widths = [rng.randrange(0,8) for _ in xyz]
            lo = tuple(-abs(v) for v in xyz) if constant else tuple(xyz)
            hi = tuple(-v for v in lo) if constant else tuple(v+w for v,w in zip(lo,widths))
            out.append(lo+hi+tuple(a+b for a,b in zip(lo,hi)))
        return out
    for n in (0,1,2,12,13,37,129,511,512):
        for limit in (96,(1<<54)-9,(1<<60),(1<<79)):
            for constant in (False,True):
                boxes = flat(n,limit,constant)
                oracle = Ledger()
                expected = builders['python'](boxes,oracle,leaf_size=2)
                for name in ('cpp','rust'):
                    trace = Ledger()
                    check(builders[name](boxes,trace,leaf_size=2)==expected and trace.events==oracle.events,
                          'ordered tree and budget')
                if n == 37:
                    for stop in range(1,len(oracle.events)+1):
                        for name,fn in builders.items():
                            cut = Ledger(stop)
                            try:
                                fn(boxes,cut,leaf_size=2)
                            except InterruptedError:
                                check(cut.events == oracle.events[:stop],'legal stop prefix')
                            else:
                                raise AssertionError('missing stop')
                        totals['cut_positions'] += 1
                signatures.append(digest([expected,oracle.events]))
                totals['trees'] += 1
    return dict(counts=dict(totals),signatures=digest(signatures))


def run(root):
    from adapter import NativeSplit
    plan = load(root/'PLAN.json')
    pin = plan['arms']['python']
    identity = bind(pin['release'],pin)
    from human_eye_plugin import scene_cache, surface_geometry, surface_scan
    archive = Path(plan['archive'])
    for f,k in [('PLAN_FIELD_INDEX.json','fields_identity'),('FIELD_RESULTS.json','fields_results')]:
        check(sha(archive/f)==plan[k],'060 evidence '+f)
    index, info = (load(archive/f) for f in ('PLAN_FIELD_INDEX.json','FIELD_RESULTS.json'))
    arms = {name:NativeSplit(root/f'sah_{name}.dll') for name in ('cpp','rust')
            if sha(root/f'sah_{name}.dll') == plan['dll_sha256'][name]}
    check(set(arms) == {'cpp','rust'}, 'both compiled binaries')
    builders = dict(python=surface_geometry._bvh_from_flat_bounds, **{k:v.build for k,v in arms.items()})
    def fixture(case,i):
        return load_fixture(archive,index,info,case,i)
    parity = {}
    for case in CASES:
        data = fixture(case,1)
        signatures = []
        for name,build in builders.items():
            with patch.object(surface_geometry,'_bvh_from_flat_bounds',build):
                exact = traced_replay(data,identity,'parity')['pair_signatures']
                resume = continuation(data,identity,(0,1,2 if case=='Contact_control' else 17,512))
            signatures.append((digest(exact),digest(resume)))
        check(len(set(signatures)) == 1,'full pair witnesses, budgets, checkpoints and continuation')
        parity[case] = dict(pairs=len(exact),pair_results_and_checkpoints=signatures[0][0],
                            continuation=signatures[0][1])
    validation = dict(cases=parity,boundaries=boundaries(builders))
    if not (root/'PARITY.json').exists():
        write(root/'PARITY.json',validation)
    check(load(root/'PARITY.json') == validation, 'parity on resume')
    sequences = list(permutations(builders))
    for i in range(plan['replay_rounds']):
        accepted = root/f'replay_{i+1:02d}.json'
        if accepted.exists():
            continue
        try_num = 0
        while not accepted.exists():
            try_num += 1
            slot = root/'replay'/f'{i+1}_{try_num}'
            if slot.exists():
                continue
            slot.mkdir(parents=True)
            rows = {}
            with monitored(root,slot) as samples:
                for case in rotating(list(CASES),i):
                    packet,dependencies,original,audit = fixture(case,i+1)
                    order = sequences[(i+CASES.index(case))%len(sequences)]
                    readings = {k:[] for k in builders}
                    for name in (*order,*reversed(order)):
                        gc.collect()
                        tree_ns = []
                        def tree(*args,**kwargs):
                            start = perf_counter_ns()
                            result = builders[name](*args,**kwargs)
                            tree_ns.append(perf_counter_ns()-start)
                            return result
                        native = arms.get(name)
                        if native:
                            native.splits = native.wide = 0
                        cache = scene_cache.SpatialSceneCache(max_bytes=2*1024*1024)
                        work = {}
                        with patch.object(surface_geometry,'_bvh_from_flat_bounds',tree):
                            start = perf_counter_ns()
                            answer = surface_scan.surface_scan_result(packet,cache,lambda stage:None,
                                diagnostics=work,_identity=identity,_dependencies=dependencies)
                            elapsed = perf_counter_ns()-start
                        expected = {k:v for k,v in original.items() if k!='trace_id'}
                        expected['binding'] = {k:v for k,v in expected['binding'].items() if k in answer['binding']}
                        check(answer==expected and work['dispositions']==audit['dispositions'] and
                              work['kernel_calls']==audit['kernel_calls'] and not work['cache_hits'] and
                              {k:w['surface_work'] for k,w in work['pairs'].items()}==
                              {k:w['surface_work'] for k,w in audit['pairs'].items()}, 'full replay and charges')
                        readings[name].append(dict(reducer_ns=elapsed,tree_ns=sum(tree_ns),builds=len(tree_ns),
                            splits=native.splits if native else None,wide=native.wide if native else None))
                    rows[case] = dict(order=order,readings=readings)
            result = dict(slot=str(slot.relative_to(root)), cases=rows)
            write(slot/'result.json', result)
            if not any(s['external'] for s in samples):
                write(accepted,result)
                print('replay',i+1,flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    run(parser.parse_args().root.resolve())
