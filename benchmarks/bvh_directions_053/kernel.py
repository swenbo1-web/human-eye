"""Offline experiments on 052 whole nearest queries. The 032 proof arm changes query coverage."""
from collections import Counter
from contextlib import ExitStack
from fractions import Fraction
import hashlib
from pathlib import Path
import sys
import time
from unittest.mock import patch

from common import digest, paired, require, with_globals


def frozen_fixtures():
    """Generate the published 031 dyadic inputs and check their hashes against the 052 replay in run()."""
    base = ((20,-20,0),(0,20,-20),(-20,0,20))
    def translated(points,shift):
        return [tuple(float(x+d) for x,d in zip(p,shift)) for p in points]
    def layer(s,count):
        return [translated(base,(s+i/4096,s-i/4096,s)) for i in range(count)]
    class Mesh:
        def __init__(self,name,triangles):
            self.object_id = self.name = name
            self.vertices = [point for t in triangles for point in t]
            self.faces = [(i,i+1,i+2) for i in range(0,len(self.vertices),3)]
        def to_dict(self):
            return dict(object_id=self.object_id,name=self.name,vertices=self.vertices,faces=self.faces)
    s,t=4097/4096,-128/4096
    first=translated((base[2],base[0],base[2]),(s+t,s-t,s))
    return {
        'zero489':(Mesh('left',layer(0,128)),Mesh('right',layer(1,128)+layer(2,489))),
        'first_yield':(Mesh('left',layer(0,128)),Mesh('right',[first]+layer(1,127)+layer(2,480))),
        'pair129':(Mesh('left',layer(0,129)),Mesh('right',layer(1,129)))
    }


def run(archive):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from run_bvh_nearest_051 import audit, raw_lower, square
    from test_bvh_nearest_051 import packet as make_packet
    from human_eye_plugin import _surface_proximity_032 as checked
    from human_eye_plugin import surface_proximity, task_query
    from human_eye_plugin.runtime_identity import runtime_identity
    from human_eye_plugin.scene_cache import SpatialSceneCache

    identity = runtime_identity()
    require(identity['source_sha256']==archive.summary['installed']['candidate']['source'], 'installed source')
    stages = surface_proximity._WORK_STAGES

    def accounted_tick(self, kind, amount=1):
        stage = stages.get(kind)
        self.checkpoint(stage if stage is not None else 'surface_proximity_' + kind)
        counts = self.counts
        total = counts['work_units'] + amount
        if total > checked.MAX_WORK_UNITS:
            raise checked._DomainError('surface_work_budget')
        counts['work_units'] = total
        if kind == 'surface_bvh_build':
            counts['tree_build_units'] += amount
        counts[kind] = counts.get(kind, 0) + amount

    # Change only the admission to the existing object-level proof. All actually
    # solved pairs still enter the unmodified dispatcher with their original budgets.
    probe_proof = with_globals(task_query._NearestSeparation.exclusion, _use_032_surface=lambda focal,peer: False)
    def query(packet, arm):
        diagnostics = {}
        with ExitStack() as stack:
            if arm == 'meter':
                stack.enter_context(patch.object(checked._Work,'tick',accounted_tick))
            elif arm == 'proof':
                stack.enter_context(patch.object(task_query._NearestSeparation,'exclusion',probe_proof))
            start = time.perf_counter_ns()
            result = task_query.surface_nearest_result(packet,SpatialSceneCache(),lambda stage: None,
                                                       diagnostics=diagnostics,_identity=identity)
            elapsed = time.perf_counter_ns() - start
        return elapsed,result,diagnostics

    sources = [('original',n,f'captures/original/candidate/{n}/capture.json',f'offline_final/{n}-audit.json')
               for n in ('G508','D48','G60','Assembly')]
    sources += [('edited',n,f'captures/edited/candidate/{n}/capture.json',f'edited_final/{n}-audit.json')
                for n in ('G508','D48','G60','Assembly')]
    sources += [('guard',n,f'guard/candidate/{n}/capture.json',f'guard_final/{n}-audit.json')
                for n in ('Single','TiedDistance','HighOverlap','AllContact')]
    cases = {}
    orders = [('base','meter','proof'),('proof','meter','base'),('meter','base','proof'),('proof','base','meter'),
              ('meter','proof','base'),('base','proof','meter'),('base','meter','proof'),('proof','meter','base')]
    for phase,name,cap,ref in sources:
        packet, old = archive.json(cap),archive.json(ref)['candidate']
        reps = (8 if phase == 'original' else 4) if name == 'G508' else 1
        rows = []
        canonical = {}
        for i,order in enumerate(orders[:reps]):
            row = dict(order=order)
            observed = {}
            for arm in order:
                row[arm], answer, work = query(packet,arm)
                observed[arm]=(answer,work)
            answer,work = observed['base']
            require(digest(answer)==digest(old['result']) and work['kernel_calls']==old['kernels'],
                    'frozen reference query')
            require(digest(observed['meter'])==digest(observed['base']), 'accounting changed result or work')
            alternate,alt_work = observed['proof']
            for k,v in alt_work['pairs'].items():
                require(v==work['pairs'][k], 'retained per-pair work')
            probe = dict(pairs=old['pairs'],result=alternate,proofs=alt_work['pretree_exclusions'])
            comparable = dict(pairs=old['pairs'],result=answer,proofs=work['pretree_exclusions'])
            if i==0:
                audit(packet,comparable,probe)
                canonical = dict(result=digest(alternate),proofs=digest(alt_work['pretree_exclusions']))
            require(canonical == dict(result=digest(alternate),proofs=digest(alt_work['pretree_exclusions'])),
                    'non-deterministic proof')
            rows.append(row)
        added = set(probe['proofs']) - set(old['proofs'])
        cases[f'{phase}_{name}'] = dict(rounds_ns=rows,baseline_calls=work['kernel_calls'],proof_calls=alt_work['kernel_calls'],
            baseline_coverage=answer['coverage'],proof_coverage=alternate['coverage'],base_result_sha256=digest(answer),
            proof_result_sha256=canonical['result'],extra_proofs={oid:probe['proofs'][oid] for oid in sorted(added)},
            methods=dict(Counter(probe['proofs'][oid]['method'] for oid in added)),
            timing={a:paired(rows,a) for a in ('meter','proof')} if reps>1 else {})
        print(phase,name,'kernels',work['kernel_calls'],alt_work['kernel_calls'],
              cases[f'{phase}_{name}']['timing'] or 'correctness only',flush=True)

    historical = archive.json('031_052.json')['rows']
    fixtures = frozen_fixtures()
    controls = {}
    for name,(left,right) in fixtures.items():
        expected = historical[name]
        require(digest([left.to_dict(),right.to_dict()]) == expected['input_sha256'], 'historic input')
        h = hashlib.sha256()
        counts = Counter()
        def checkpoint(stage):
            counts[stage] += 1
            h.update(stage.encode()+b'\0')
        with patch.object(checked._Work,'tick',accounted_tick):
            res = surface_proximity.measure_surface_proximity(left,right,checkpoint,retain_exact_rank=True,
                                                            retain_witness_triangles=True)
        require(digest(res)==digest(expected['result']) and h.hexdigest()==expected['checkpoint_order_sha256']
                and counts==expected['stages'], '031 prefix/work/result differences')
        controls[name]=dict(result_sha256=digest(res),checkpoints=sum(counts.values()),order_sha256=h.hexdigest())

    # The historical pair stays exactly as published; prepend one valid, easier object.
    # Its plane is one quarter of the displacement to the historical far plane.
    left,right=fixtures['pair129']
    control=make_packet([('focal',0,1),('a_incumbent',0,1),('z_pair129',0,1)])
    focal,incumbent,hard=control['capture']['meshes']
    focal.update(vertices=left.vertices,faces=left.faces)
    hard.update(vertices=right.vertices,faces=right.faces)
    incumbent.update(vertices=[[c+0.25 for c in p] for p in left.vertices[:3]],faces=[[0,1,2]])
    _,ordinary,ordinary_work=query(control,'base')
    _,with_proof,proof_work=query(control,'proof')
    require(ordinary['unresolved']=={'z_pair129':'surface_pair_budget'} and
            ordinary['status']=='partial' and with_proof['status']=='complete', 'budget visibility counterexample')
    p=proof_work['pretree_exclusions']['z_pair129']
    require(p['upper_peer_id']=='a_incumbent' and raw_lower(focal,hard,p)==square(p['lower_sq_key']) and
            square(p['lower_sq_key']) > square(p['upper_sq_key']) == Fraction(3,16), 'exact prefix counterexample')
    boundary=dict(input_sha256=digest(control),ordinary=ordinary,unrestricted=with_proof,proof=p,
                  historical_pair_input_sha256=historical['pair129']['input_sha256'],
                  kernels=[ordinary_work['kernel_calls'],proof_work['kernel_calls']])

    # Use the real 052 call graph to distinguish contact slices that publish an intersection from empty slices.
    packet = archive.json('captures/original/candidate/G508/capture.json')
    original_slice,original_intersection=checked._plane_slice,checked._intersection
    counts=Counter()
    def counted_slice(*args,**kwargs):
        counts['slices']+=1
        return original_slice(*args,**kwargs)
    def counted_intersection(*args,**kwargs):
        before=counts['slices']
        result=original_intersection(*args,**kwargs)
        if counts['slices']>before:
            counts['sliced_contact' if result else 'sliced_disjoint']+=1
        counts['intersection_tests']+=1
        return result
    with patch.object(checked,'_plane_slice',counted_slice),patch.object(checked,'_intersection',counted_intersection):
        _,answer,_=query(packet,'base')
    require(digest(answer)==cases['original_G508']['base_result_sha256'], 'contact observation changed output')
    return dict(queries=cases,historical_meter_controls=controls,budget_counterexample=boundary,
                g508_contact_path=dict(counts),timing='offline full nearest, fresh cache per query, no-op deadline observer')
