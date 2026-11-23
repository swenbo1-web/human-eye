"""031 serial synthetic, prefix ledger and actual composite-path controls.

The original A/F counterexamples are a durable prerequisite for any G import.
No Blender or archived business geometry is used by this controller.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction as Q
import hashlib
import importlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time
import traceback
from types import ModuleType

HERE=Path(__file__).resolve().parent
OLD029=HERE.parent/'m6_bvh_witness_projection_029'
OLD030=HERE.parent/'m6_bvh_projection_yield_030'
PINS={'A':'52b5abf9a718aa0bcd29abe895f1f07f60ebe2db6ef1cca53b9ec2199f408308',
      'F':'a8f4263efbd9958e0fa79daafbbcd12f7546d524388efc1c9be780d99012e09c',
      'G':'df3b00d1facd0048b101b189fbd811009eb99fd23d74dcffd2246dbb15dd9c89'}
DIRECT_PREPAID=(39,40,41,42,43)
COMPOSITE_PREPAID=(5027,5028,5029)

def artifact(path):
    path=Path(path).resolve(strict=True);raw=path.read_bytes()
    return dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def save(path,value):
    with Path(path).open('x',encoding='utf8',newline='\n') as out:
        json.dump(value,out,ensure_ascii=False,allow_nan=False,indent=2);out.write('\n')
    return artifact(path)
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module);return module

COMMON030=load('_credit031_fixture030',OLD030/'test_controls.py')
Mesh=COMMON030.Mesh

def problem(kind):
    if kind=='zero489':return COMMON030.counterexample(far=489)
    if kind=='original030':return COMMON030.counterexample(far=480)
    if kind=='pair129':return COMMON030.counterexample(near=129,far=0)
    assert kind=='first_yield'
    left,_=COMMON030.counterexample(far=480)
    s,t=Q(4097,4096),Q(-128,4096)
    shift=(s+t,s-t,s)
    vertices=[tuple(float(Q(x)+d) for x,d in zip(COMMON030.BASE[index],shift)) for index in (2,0,2)]
    faces=[(0,1,2)]
    for s,count in ((1,127),(2,480)):
        for i in range(count):
            shift=(s+i/4096,s-i/4096,s)
            start=len(vertices)
            vertices.extend(tuple(x+d for x,d in zip(p,shift)) for p in COMMON030.BASE)
            faces.append((start,start+1,start+2))
    return left,Mesh('right',vertices,faces)

def input_proof(kind,left,right):
    normal=(Q(1),Q(1),Q(1));planes=[]
    for obj in (left,right):
        offsets=[]
        for face in obj.faces:
            sums={sum(Q(x) for x in obj.vertices[v]) for v in face}
            assert len(sums)==1;offsets.append(str(sums.pop()))
        planes.append(offsets)
    row=1 if kind=='first_yield' else 0
    for obj,index,point in ((left,0,(Q(0),)*3),(right,row,(Q(1),)*3)):
        tri=[tuple(map(Q,obj.vertices[v])) for v in obj.faces[index]]
        oracle=load('_credit031_input_oracle',OLD029/'oracle.py')
        assert oracle.triangle_distance([point]*3,tri)[0]==0
    assert min(map(Q,planes[1]))==3 and set(planes[0])=={'0'}
    assert right.faces[0]==(0,1,2)
    if kind=='first_yield':assert right.vertices[0]==right.vertices[2] and len(set(right.faces[0]))==3
    return dict(status='PASS',kind=kind,face_counts=[len(left.faces),len(right.faces)],support_normal=[1,1,1],
        plane_offsets=planes,exact_squared='3',canonical_native_rows=[0,row],
        proof='parallel support-plane Cauchy lower bound attained by exact center points on first near source faces',
        geometry_sha256=hashlib.sha256(json.dumps([left.to_dict(),right.to_dict()],sort_keys=True,separators=(',',':')).encode()).hexdigest())

class Run:
    def __init__(self,output,runtime_root):
        self.output,self.runtime_root=output,runtime_root
        self.kernels={};self.order=[];self.barrier_ready=False
        self.common=load('_credit031_old_controls',OLD029/'test_controls.py')
        self.oracle=load('_credit031_oracle',OLD029/'oracle.py')
    def kernel(self,arm):
        if arm=='G':assert self.barrier_ready,'A/F originals must run before G import'
        if arm not in self.kernels:
            folder=self.runtime_root/arm/'repo/human_eye_plugin';ref=artifact(folder/'surface_proximity.py')
            if arm in PINS:assert ref['sha256']==PINS[arm]
            alias='_credit031_'+arm;package=ModuleType(alias);package.__path__=[str(folder)];sys.modules[alias]=package
            self.kernels[arm]=importlib.import_module(alias+'.surface_proximity')
            self.order.append(dict(kind='import',arm=arm,source=ref,at_ns=time.perf_counter_ns()))
        return self.kernels[arm]
    def call(self,label,arm,left,right,*,prepaid=0,composite=False):
        kernel=self.kernel(arm);holder={};trace=[];original=kernel._Work
        class PrepaidWork(original):
            def __init__(self,checkpoint,diagnostics):
                super().__init__(checkpoint,diagnostics)
                if prepaid:self.consume(prepaid,'equivalent_prepaid_prior_work')
        if prepaid:kernel._Work=PrepaidWork
        self.order.append(dict(kind='call_start',arm=arm,label=label,at_ns=time.perf_counter_ns()))
        begin=time.perf_counter_ns();cpu=time.process_time_ns();metrics={}
        try:
            if composite:
                value=kernel.measure_spatial_relation(left,right,trace.append,diagnostics=metrics,
                    retain_exact_rank=True,prepared_holder=holder)
            else:
                value=kernel.measure_surface_proximity(left,right,trace.append,retain_exact_rank=True,
                    retain_witness_triangles=True,_prepared_holder=holder)
        finally:kernel._Work=original
        raw=dict(label=label,arm=arm,prepaid=prepaid,composite=composite,result=value,metrics=metrics,
            work=holder['work'].counts,kernel=artifact(kernel.__file__),elapsed_ns=time.perf_counter_ns()-begin,
            cpu_ns=time.process_time_ns()-cpu,checkpoint_stages=sorted(set(trace)))
        if 'witness_points' in holder:
            origin,factor=holder['pair'][2:4]
            raw['exact_points_world']=[[str(origin[k]+Q(p[k],factor)) for k in range(3)] for p in holder['witness_points']]
        ref=save(self.output/(label+'_'+arm+'.json'),raw)
        self.order.append(dict(kind='call_end',arm=arm,label=label,raw=ref,at_ns=time.perf_counter_ns()))
        return value,holder,raw
    def validate(self,value,holder,left,right,kind):
        truth=dict(distance_squared=Q(3),input_pair=(0,1 if kind=='first_yield' else 0))
        return self.common.validate(value,holder,left,right,truth,self.oracle)

def original_barrier(run,reuse_zero_from=None):
    cases=[]
    for kind in ('zero489','first_yield'):
        left,right=problem(kind);proof=input_proof(kind,left,right)
        save(run.output/(kind+'_INPUT_PROOF.json'),proof)
        if kind=='zero489' and reuse_zero_from is not None:
            previous=json.loads(Path(reuse_zero_from).read_bytes())
            prior=next(case for case in previous['cases'] if case['kind']=='zero489')
            oldproof=json.loads(Path(prior['input_proof']['path']).read_bytes())
            assert proof['geometry_sha256']==oldproof['geometry_sha256']
            for arm in ('A','F'):
                ref=prior[arm];assert artifact(ref['path'])==ref
                raw=json.loads(Path(ref['path']).read_bytes())
                assert raw['kernel']['sha256']==PINS[arm]
            cases.append(dict(prior,input_proof=artifact(run.output/(kind+'_INPUT_PROOF.json'))))
            for entry in previous['ordered_execution']:
                if entry.get('label')=='first_yield':break
                run.order.append(entry)
            run.order.append(dict(kind='reused_unchanged_zero489_raw',source=artifact(reuse_zero_from),at_ns=time.perf_counter_ns()))
            continue
        a,ha,ra=run.call(kind,'A',left,right);exact=run.validate(a,ha,left,right,kind)
        f,hf,rf=run.call(kind,'F',left,right)
        assert not f['measurement_valid'] and f['reason']=='surface_work_budget'
        if kind=='zero489':assert f['work']['witness_projection_tests']==32 and f['work'].get('witness_projection_pruned_pairs',0)==0
        else:assert f['work']['witness_projection_pruned_pairs']>0
        cases.append(dict(kind=kind,input_proof=artifact(run.output/(kind+'_INPUT_PROOF.json')),A=artifact(run.output/(kind+'_A.json')),
            F=artifact(run.output/(kind+'_F.json')),A_exact_proof=exact))
    run.barrier_ready=True
    barrier=dict(schema='m6-031-original-AF-barrier-v1',status='PASS',G_loaded_or_run=False,cases=cases,
        frozen_direct_prepaid=list(DIRECT_PREPAID),frozen_composite_prepaid=list(COMPOSITE_PREPAID),
        prepaid_derivation='direct A far489 review cost1179608 leaves40; composite030 A surface1170203-2nativechecks +4419support=1174620 leaves5028; each test freezes one below/equal/above before G',
        first_yield_native_source='three distinct native vertex rows; first and third coordinates coincide (base[2],base[0],base[2])',
        ordered_execution=deepcopy(run.order),at_ns=time.perf_counter_ns())
    return save(run.output/'AF_BARRIER.json',barrier)

def verify_barrier(run,path):
    path=Path(path).resolve(strict=True);barrier=json.loads(path.read_bytes())
    assert barrier['status']=='PASS' and barrier['G_loaded_or_run'] is False
    assert barrier['first_yield_native_source'].startswith('three distinct native')
    for case in barrier['cases']:
        kind=case['kind'];left,right=problem(kind)
        ref=case['input_proof'];assert artifact(ref['path'])==ref
        prior=json.loads(Path(ref['path']).read_bytes())
        assert input_proof(kind,left,right)['geometry_sha256']==prior['geometry_sha256']
        for arm in ('A','F'):
            ref=case[arm];assert artifact(ref['path'])==ref
            raw=json.loads(Path(ref['path']).read_bytes())
            assert artifact(run.runtime_root/arm/'repo/human_eye_plugin/surface_proximity.py')['sha256']==raw['kernel']['sha256']==PINS[arm]
    run.order.extend(deepcopy(barrier['ordered_execution']))
    run.order.append(dict(kind='verified_original_AF_barrier',source=artifact(path),at_ns=time.perf_counter_ns()))
    run.barrier_ready=True
    save(run.output/'PREPAID_PLAN.json',dict(frozen_before_G_import=True,direct=list(DIRECT_PREPAID),composite=list(COMPOSITE_PREPAID),
        derivation='Original review distancework1179608 includes2optional nativechecks; core1179606. Direct39/40/41/42/43 crosses optional evidence then core limit. Actual composite030 core1170201+4419support leaves5028. No candidate outcomes select these values.'))
    return barrier

def main_G_phase(run,barrier):
    cases=[]
    for old in barrier['cases']:
        kind=old['kind'];left,right=problem(kind)
        g,hg,raw=run.call(kind,'G',left,right)
        proof=run.validate(g,hg,left,right,kind)
        assert proof==old['A_exact_proof']
        baseline=json.loads(Path(old['A']['path']).read_bytes())
        assert raw['work']['work_units']<=baseline['work']['work_units']
        assert raw['work']['narrow_phase_pairs']<=baseline['work']['narrow_phase_pairs']
        cases.append(dict(kind=kind,G=artifact(run.output/(kind+'_G.json')),A=old['A'],exact_public_native_equal=True))
    for kind in ('original030','pair129'):
        left,right=problem(kind);values={};proofs={}
        for arm in ('A','G'):
            value,holder,raw=run.call(kind,arm,left,right);values[arm]=raw
            if kind=='original030':proofs[arm]=run.validate(value,holder,left,right,kind)
            else:assert not value['measurement_valid'] and value['reason']=='surface_pair_budget' and value['work']['narrow_phase_pairs']==16384
        if proofs:assert proofs['A']==proofs['G']
        assert values['G']['work']['work_units']<=values['A']['work']['work_units']
        cases.append(dict(kind=kind,raw={a:artifact(run.output/(kind+'_'+a+'.json')) for a in ('A','G')}))
    return dict(status='PASS',cases=cases)

def refined_cube(name,radius):
    vertices=[tuple(radius*x for x in p) for p in ((-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
        (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1))]
    faces=((0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,1,5),(0,5,4),
           (2,3,7),(2,7,6),(1,2,6),(1,6,5),(3,0,4),(3,4,7))
    midpoints={};refined=[]
    def midpoint(a,b):
        key=tuple(sorted((a,b)))
        if key not in midpoints:
            midpoints[key]=len(vertices);vertices.append(tuple((x+y)/2 for x,y in zip(vertices[a],vertices[b])))
        return midpoints[key]
    for a,b,c in faces:
        ab,bc,ca=midpoint(a,b),midpoint(b,c),midpoint(c,a)
        refined.extend(((a,ab,ca),(ab,b,bc),(ca,bc,c),(ab,bc,ca)))
    return Mesh(name,vertices,refined)

def budget_and_composite_phase(run):
    rows=[];left,right=problem('zero489')
    for prepaid in DIRECT_PREPAID:
        values={}
        for arm in ('A','G'):
            value,holder,raw=run.call('direct_prepaid_'+str(prepaid),arm,left,right,prepaid=prepaid)
            values[arm]=value
            if arm=='G':run.validate(value,holder,left,right,'zero489')
        a,g=values['A'],values['G']
        if a['measurement_valid']:
            sa,sg=run.common.semantic(a),run.common.semantic(g)
            assert all(run.common.binary(v)==run.common.binary(sg[k]) for k,v in sa.items())
        else:assert a['reason']=='surface_work_budget'
        if prepaid<=40:assert a['measurement_valid'] and a.get('witness_triangle_indices')==[0,0]
        elif prepaid<=42:assert a['measurement_valid'] and not a.get('witness_triangle_indices')
        else:assert not a['measurement_valid']
        assert g['work']['work_units']<=a['work']['work_units']
        rows.append(dict(prepaid=prepaid,A_known_distance=a['measurement_valid'],
            A_native_witness_present=bool(a.get('witness_triangle_indices')),G_known_distance=g['measurement_valid'],
            raw={arm:artifact(run.output/('direct_prepaid_'+str(prepaid)+'_'+arm+'.json')) for arm in ('A','G')}))
    composite=[];left,right=problem('original030')
    for prepaid in COMPOSITE_PREPAID:
        values={};raws={}
        for arm in ('A','G'):
            value,holder,raw=run.call('composite_prepaid_'+str(prepaid),arm,left,right,prepaid=prepaid,composite=True)
            values[arm]=value;raws[arm]=raw
            assert value['surface']['measurement_valid']
            assert run.common.exact_key(value['surface']['_exact_distance_sq'])==3
            assert raw['metrics']['closed_solid_pair_count']==0 and value['closed'] is None
        a,g=values['A'],values['G']
        assert g['measurement_valid'] and g['spatial']['relation']=='separated'
        assert run.common.binary(run.common.semantic(a['surface']))==run.common.binary(run.common.semantic(g['surface']))
        if prepaid<=5028:
            assert a['measurement_valid'] and a['spatial']==g['spatial']
        else:
            assert not a['measurement_valid'] and a['surface']['measurement_valid'] and a['stop_reason']=='surface_work_budget'
        assert raws['G']['work']['work_units']<=raws['A']['work']['work_units']
        composite.append(dict(prepaid=prepaid,A_composite=a['measurement_valid'],G_composite=g['measurement_valid'],
            A_surface_known=a['surface']['measurement_valid'],support_shared_original_surface_budget=True,
            raw={arm:artifact(run.output/('composite_prepaid_'+str(prepaid)+'_'+arm+'.json')) for arm in ('A','G')}))
    left,right=refined_cube('inside',.5),refined_cube('outside',1.)
    closed={}
    for arm in ('A','G'):
        value,holder,raw=run.call('real_closed_fallback',arm,left,right,composite=True)
        assert value['measurement_valid'] and value['closed']['measurement_valid'] and value['spatial']['relation']=='penetrating'
        assert run.common.exact_key(value['surface']['_exact_distance_sq'])==Q(1,4)
        assert raw['metrics']['closed_solid_pair_count']==1
        assert raw['metrics']['support_work']['reason']=='spatial_support_not_strictly_separated'
        assert raw['metrics']['closed_solid_work']['prepared_pair_reused'] is True
        closed[arm]=raw
    assert closed['A']['result']['spatial']==closed['G']['result']['spatial']
    assert run.common.binary(run.common.semantic(closed['A']['result']['surface']))==run.common.binary(run.common.semantic(closed['G']['result']['surface']))
    assert closed['G']['work']['work_units']<=closed['A']['work']['work_units']
    return dict(status='PASS',direct_boundary=rows,composite_support_boundary=composite,
        closed_fallback={arm:artifact(run.output/('real_closed_fallback_'+arm+'.json')) for arm in ('A','G')},
        budget_scope='original measure_spatial_relation shares _Work for distance/publication/support; original closed fallback uses its separate unchanged _ClosedWork, with prepared source pair reused')

def observed_query(kernel,left,right,*,prepared_pair=None,prepared_trees=None):
    holder={};logical=[];charges=[];attempts=[];savings=[];updates=[]
    active=dict(best=None,credit=None,last_stage=None,maps=None)
    work_class=kernel._Work;original_pair=kernel._nearest_pair
    credit_class=getattr(kernel,'_ProjectionCredit',None)
    original_credit=None if credit_class is None else (credit_class.__init__,credit_class.saved_bound,credit_class.attempt)
    class ObservedWork(work_class):
        def consume(self,amount,stage):
            super().consume(amount,stage)
            credit=active['credit']
            if credit is not None and credit.pending_work_start is not None:
                assert credit.available_credit>=0
                charges.append(dict(stage=stage,charged=amount,work=self.counts['work_units'],
                    pending_delta=self.counts['work_units']-credit.pending_work_start,available_credit=credit.available_credit))
    def checkpoint(stage):
        active['last_stage']=stage
        if 'work' in holder and stage in ('surface_proximity_node_pair_visits','surface_proximity_leaf_pair_visits',
            'surface_proximity_aabb_bound_tests','surface_proximity_plane_bound_tests','surface_proximity_publish','surface_proximity_complete'):
            counts=holder['work'].counts
            logical.append(dict(stage=stage,work=counts['work_units'],narrow=counts['narrow_phase_pairs'],best=deepcopy(active['best'])))
    def pair(a,b,best,budget,plane_distances=None):
        candidate=original_pair(a,b,best,budget,plane_distances)
        if active['maps'] is None:active['maps']=[{id(t):i for i,t in enumerate(side)} for side in holder['pair'][4]]
        rows=(active['maps'][0][id(a)],active['maps'][1][id(b)])
        key=(Q(candidate[0],candidate[1]),*rows)
        previous=active['best']
        if previous is None or key<(Q(previous['squared']),*previous['native_rows']):
            origin,factor=holder['pair'][2:4]
            points=kernel._witness(candidate[2])
            active['best']=dict(squared=str(key[0]),native_rows=list(rows),
                points=[[str(origin[k]+Q(p[k],factor)) for k in range(3)] for p in points])
            updates.append(deepcopy(active['best']))
        return candidate
    if credit_class is not None:
        init,saved,attempt=original_credit
        def credit_init(self,budget):
            init(self,budget);active['credit']=self
            assert self.balance==self.spent==self.earned_bounds==self.earned_narrow==0
        def saved_bound(self):
            before=self.balance;work=self.budget.counts['work_units']
            assert active['last_stage']=='surface_proximity_aabb_bound_tests'
            saved(self)
            assert self.balance==before+1 and self.budget.counts['work_units']==work
            savings.append(dict(work=work,balance_before=before,balance_after=self.balance))
        def credit_attempt(self,state,best,i,j,a,b):
            cold=[state is None or row not in state.intervals[side] for side,row in ((0,i),(1,j))]
            upper=(51 if state is None else 0)+5+sum(1+7*len(t[0]) for t,c in zip((a,b),cold) if c)
            assert kernel._wp_attempt_work_bound(state,i,j,a,b)==upper
            before=dict(balance=self.balance,work=self.budget.counts['work_units'],attempts=self.attempts,
                        earned_narrow=self.earned_narrow,spent=self.spent)
            result=attempt(self,state,best,i,j,a,b)
            state,pruned=result;actual=self.budget.counts['work_units']-before['work']
            admitted=self.attempts>before['attempts'];saved_units=0
            if admitted:
                assert before['balance']>=upper and kernel.MAX_WORK_UNITS-before['work']>=upper
                assert 0<=actual<=upper and self.spent-before['spent']==actual
                if pruned:
                    va,vb=len(a[0]),len(b[0]);ea,eb=len(a[3]),len(b[3])
                    saved_units=2+va*(int(bool(b[2]))+eb)+vb*(int(bool(a[2]))+ea)+ea*eb
                    assert kernel._wp_narrow_work_floor(a,b)==saved_units
                    pa=[sum(x*n for x,n in zip(p,state.axis)) for p in a[0]]
                    pb=[sum(x*n for x,n in zip(p,state.axis)) for p in b[0]]
                    gap=max(min(pa)-max(pb),min(pb)-max(pa),0)
                    assert gap*gap*best[1]>sum(n*n for n in state.axis)*best[0]
                assert self.earned_narrow-before['earned_narrow']==saved_units
                assert self.balance==before['balance']-actual+saved_units
            else:assert actual==0 and self.balance==before['balance']
            assert self.balance>=0 and self.available_credit>=0
            attempts.append(dict(native_rows=[i,j],cold_sides=cold,upper=upper,actual=actual,admitted=admitted,
                pruned=pruned,saved_narrow_floor=saved_units,balance_before=before['balance'],balance_after=self.balance))
            return result
        credit_class.__init__,credit_class.saved_bound,credit_class.attempt=credit_init,saved_bound,credit_attempt
    kernel._Work=ObservedWork;kernel._nearest_pair=pair
    try:
        value=kernel.measure_surface_proximity(left,right,checkpoint,retain_exact_rank=True,retain_witness_triangles=True,
            _prepared_pair=prepared_pair,_prepared_trees=prepared_trees,_prepared_holder=holder)
    finally:
        kernel._Work=work_class;kernel._nearest_pair=original_pair
        if credit_class is not None:credit_class.__init__,credit_class.saved_bound,credit_class.attempt=original_credit
    ledger=None
    if active['credit'] is not None:
        c=active['credit'];assert c.balance==c.earned_bounds+c.earned_narrow-c.spent>=0
        assert c.earned_bounds==len(savings)
        assert c.earned_narrow==sum(a['saved_narrow_floor'] for a in attempts)
        assert c.spent==sum(a['actual'] for a in attempts)
        assert c.spent==sum(ch['charged'] for ch in charges)
        ledger=dict(initial_balance=0,balance=c.balance,earned_bounds=c.earned_bounds,earned_narrow=c.earned_narrow,
                    spent=c.spent,attempts=attempts,saved_bounds=savings,each_actual_charge=charges,
                    pending_true_margin_nonnegative=True)
    return value,holder,dict(result=value,logical_prefixes=logical,actual_best_updates=updates,ledger=ledger)

def prefix_phase(run,*,mixed_only=False):
    common=run.common;fixtures=[]
    for name in ('tree_289_equal_nonzero','tree_late_earlier_witness','tree_zero'):
        fixtures.append(next(row for row in common.fixtures() if row[0]==name))
    line=((-1,1,0),(1,-1,0),(0,0,0));move=lambda t,d:tuple(tuple(x+y for x,y in zip(p,d)) for p in t)
    fixtures.append(('oblique_17x65',common.mesh('left',[line]*17),common.mesh('right',[move(line,(.125,.125,0))]+[move(line,(.25,.25,0))]*64)))
    fixtures.append(('primitive_131bit_fallback',common.mesh('left',[common.point((0,0,0))]*17),
                     common.mesh('right',[common.point((1.,2.**-130,0))]*65)))
    huge=lambda obj:Mesh(obj.name,[tuple(x+2.**40 for x in p) for p in obj.vertices],obj.faces)
    _,a,b=fixtures[-2];fixtures.append(('huge_origin_oblique',huge(a),huge(b)))
    if mixed_only:
        fixtures=[('mixed_345_epochs',Mesh('left',[(0.,0.,0.)],[(0,0,0)]),
            Mesh('right',[(5.,0.,0.),(-5.,10.,-10.),(11.,-2.,-10.),(3.,4.,10.)],[(0,0,0)]*16+[(1,2,3)]*256))]
    rows=[]
    for name,left,right in fixtures:
        truth=run.oracle.exhaustive(left,right);outputs={};holders={};proofs={}
        for arm in ('A','G'):
            value,holder,trace=observed_query(run.kernel(arm),left,right)
            proofs[arm]=common.validate(value,holder,left,right,truth,run.oracle);outputs[arm]=trace;holders[arm]=holder
        assert proofs['A']==proofs['G']
        aa,gg=outputs['A']['logical_prefixes'],outputs['G']['logical_prefixes']
        assert len(aa)==len(gg)
        for ordinal,(a,g) in enumerate(zip(aa,gg)):
            assert a['stage']==g['stage'] and a['best']==g['best'],(name,ordinal,a,g)
            assert g['work']<=a['work'] and g['narrow']<=a['narrow'],(name,ordinal,a,g)
        raw=save(run.output/(name+'_PREFIX.json'),dict(fixture=name,proof=proofs['A'],A=outputs['A'],G=outputs['G'],
            every_aligned_logical_prefix_checked=len(aa),G_work_and_narrow_not_above_A=True))
        rows.append(dict(fixture=name,raw=raw,prefixes=len(aa),G_attempts=outputs['G']['result']['work'].get('witness_projection_credit_attempts',0)))
        if name=='oblique_17x65':
            warm={};warmproof={}
            for arm in ('A','G'):
                value,h,trace=observed_query(run.kernel(arm),left,right,prepared_pair=holders[arm]['pair'],prepared_trees=holders[arm]['trees'])
                assert value['work']['shared_trees']
                warmproof[arm]=common.validate(value,h,left,right,truth,run.oracle);warm[arm]=trace
            assert warmproof['A']==warmproof['G']==proofs['A']
            assert len(warm['A']['logical_prefixes'])==len(warm['G']['logical_prefixes'])
            for a,g in zip(warm['A']['logical_prefixes'],warm['G']['logical_prefixes']):
                assert a['stage']==g['stage'] and a['best']==g['best'] and g['work']<=a['work'] and g['narrow']<=a['narrow']
            assert warm['G']['ledger']['initial_balance']==0
            raw=save(run.output/'warm_shared_trees_PREFIX.json',dict(A=warm['A'],G=warm['G'],new_query_zero_credit=True))
            rows.append(dict(fixture='warm_shared_trees',raw=raw,prefixes=len(warm['A']['logical_prefixes'])))
    assert any(row.get('G_attempts',0)>0 for row in rows)
    return dict(status='PASS',cases=rows,scope='every original node/leaf/AABB/plane-bound/publication logical prefix; separate actual-charge ledger checks prove no borrowing inside optional attempts')

def prepared_triangle(points):
    points=tuple(tuple(p) for p in points)
    sub=lambda a,b:tuple(x-y for x,y in zip(a,b))
    dot=lambda a,b:sum(x*y for x,y in zip(a,b))
    u,v=sub(points[1],points[0]),sub(points[2],points[0])
    normal=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]);squared=dot(normal,normal)
    if not squared:points=(min(points),) if min(points)==max(points) else (min(points),max(points))
    edges=[]
    for i in range(3 if squared else len(points)-1):
        start,end=points[i],points[(i+1)%len(points)];delta=sub(end,start)
        edges.append((start,end,delta,dot(delta,delta)))
    return points,normal,squared,edges,tuple((min(p[k] for p in points),max(p[k] for p in points)) for k in range(3))

def ledger_units_and_shift_phase(run):
    g=run.kernel('G');a=run.kernel('A');unit=[]
    near=prepared_triangle(((0,0,0),(1,0,0),(0,1,0)))
    far=prepared_triangle(((0,0,2),(1,0,2),(0,1,2)))
    best=(1,1,('points',(0,0,0),(0,0,1)))
    assert g._wp_attempt_work_bound(None,0,0,near,far)==100
    for balance,remaining,admitted in ((99,1000,False),(100,1000,True),(1000,99,False)):
        work=g._Work(lambda stage:None,{})
        work.counts['work_units']=g.MAX_WORK_UNITS-remaining
        credit=g._ProjectionCredit(work)
        for _ in range(balance):credit.saved_bound()
        before=work.counts['work_units'];state,pruned=credit.attempt(None,best,0,0,near,far)
        actual=work.counts['work_units']-before
        assert (credit.attempts==1) is admitted
        if admitted:
            assert pruned and actual<=100 and credit.earned_narrow==35
            assert credit.balance==balance-actual+35
            assert g._wp_attempt_work_bound(state,0,0,near,far)==5
            before=work.counts['work_units'];old=credit.balance
            state,again=credit.attempt(state,best,0,0,near,far)
            assert again and work.counts['work_units']-before==5 and credit.balance==old-5+35
        else:assert actual==0 and credit.balance==balance
        unit.append(dict(initial_credit=balance,remaining_work=remaining,admitted=admitted,first_actual=actual,
                         ledger=dict(balance=credit.balance,spent=credit.spent,narrow=credit.earned_narrow)))
    # Degenerate feature-entry lower bounds, independently computed and checked
    # against actual original positive-distance narrow calls.
    examples=[prepared_triangle(((0,0,0),)*3),prepared_triangle(((0,0,0),(2,0,0),(1,0,0))),near]
    lower=[]
    for left in examples:
        for base in examples:
            right=prepared_triangle(tuple((p[0],p[1],p[2]+3) for p in (base[0] if len(base[0])==3 else base[0]+(base[0][-1],)*(3-len(base[0])))))
            va,vb=len(left[0]),len(right[0]);ea,eb=len(left[3]),len(right[3])
            expected=2+va*(int(bool(right[2]))+eb)+vb*(int(bool(left[2]))+ea)+ea*eb
            assert g._wp_narrow_work_floor(left,right)==expected
            work=a._Work(lambda stage:None,{})
            result=a._nearest_pair(left,right,None,work)
            assert result[0]>0 and work.counts['work_units']>=expected
            lower.append(dict(hull_points=[va,vb],hull_edges=[ea,eb],floor=expected,actual_A=work.counts['work_units']))
    # Failed construction spends its real units and earns no hypothetical cut.
    work=g._Work(lambda stage:None,{});credit=g._ProjectionCredit(work)
    for _ in range(100):credit.saved_bound()
    p0=prepared_triangle(((0,0,0),)*3);pwide=prepared_triangle((((1<<130),1,0),)*3)
    failed=( (1<<260)+1,1,('points',(0,0,0),(1<<130,1,0)))
    state,pruned=credit.attempt(None,failed,0,0,p0,pwide)
    assert state is False and not pruned and credit.spent>0 and credit.earned_narrow==0
    failed_axis=dict(spent=credit.spent,balance=credit.balance,work=work.counts)
    # A failed interval is paid once and remains a warm cached False entry.
    work=g._Work(lambda stage:None,{});credit=g._ProjectionCredit(work)
    for _ in range(1000):credit.saved_bound()
    px=prepared_triangle(((2,0,0),)*3);bestx=(1,1,('points',(0,0,0),(1,0,0)))
    state,_=credit.attempt(None,bestx,0,0,p0,px)
    huge=prepared_triangle((((1<<512),0,0),)*3)
    before=credit.spent;state,pruned=credit.attempt(state,bestx,99,99,huge,p0)
    assert not pruned and state.intervals[0][99] is False and credit.spent>before
    assert g._wp_attempt_work_bound(state,99,99,huge,p0)==5
    before=credit.spent;state,pruned=credit.attempt(state,bestx,99,99,huge,p0)
    assert not pruned and credit.spent-before<=5
    failed_interval=dict(warm_retry_actual=credit.spent-before,balance=credit.balance,spent=credit.spent)
    # The shifted-priority branch is an internal exact-integer guard fixture.
    # Finite binary64 public inputs cannot generate this 4097-bit total span.
    H=1<<4095
    prepared=([prepared_triangle(((0,0,0),)*3)]*17,
              [prepared_triangle(((1,0,0),)*3)]*128+[prepared_triangle(((-H,0,0),)*3)]*128+[prepared_triangle(((H,0,0),)*3)])
    shifted={}
    for arm,kernel in (('A',a),('G',g)):
        work=kernel._Work(lambda stage:None,{})
        roots=kernel._distance_roots(prepared,work);pair=[]
        span=max(max(x,y)-min(z,w) for x,y,z,w in zip(roots[0][1],roots[1][1],roots[0][0],roots[1][0]))
        shift=max(0,span.bit_length()-(kernel.MAX_BITS-1));assert shift>0
        result=kernel._nearest_tree(prepared,roots,work,pair)
        assert Q(result[0],result[1])==1 and pair==[0,0]
        shifted[arm]=dict(shift=shift,span_bits=span.bit_length(),work=work.counts,native_rows=pair,exact_squared='1')
    assert shifted['A']['work']['work_units']==shifted['G']['work']['work_units']
    assert shifted['G']['work']['witness_projection_credit_node_units']==0
    assert shifted['G']['work']['witness_projection_credit_attempts']==0
    # Exact unshifted integer-key/rational-upper equivalence, equality retained.
    scalar=[]
    for n,d in ((3,2),(1,1),(0,1),((1<<4095)+1,3)):
        for key in (max(0,n//d-1),n//d,n//d+1):
            assert (key>n//d)==(key*d>n)
            scalar.append(dict(key_bits=key.bit_length(),numerator_bits=n.bit_length(),denominator=d,excluded=key>n//d))
    return dict(status='PASS',credit_and_remaining_exact_boundaries=unit,original_narrow_floors=lower,
        failed_axis_real_debit=failed_axis,failed_interval_cached=failed_interval,shifted_internal_control=shifted,
        rational_integer_bound_equivalence=scalar,limits_unchanged=[g.MAX_BITS,g._MAX_SCRATCH_BITS,g.MAX_WORK_UNITS,g.MAX_NARROW_PHASE_PAIRS])

def legacy_and_deadline_phase(run):
    g=run.kernel('G');a=run.kernel('A');common=run.common
    math_proof=common.projection_controls(g)
    invalid_and_original_stops=common.stop_and_invalid_controls({'A':{'surface_proximity':a},'D':{'surface_proximity':g}})
    line=((-1,1,0),(1,-1,0),(0,0,0));move=lambda t,d:tuple(tuple(x+y for x,y in zip(p,d)) for p in t)
    left=common.mesh('left',[line]*17);right=common.mesh('right',[move(line,(.125,.125,0))]+[move(line,(.25,.25,0))]*64)
    service=importlib.import_module(g.__package__+'.live_service');stops=[]
    for stage in ('surface_proximity_witness_projection_tests','surface_proximity_witness_projection_arithmetic'):
        for marker in (common.Stopped('synthetic cooperative abort'),service.RequestBudgetError('expired',stage)):
            credits=[];original=g._ProjectionCredit.__init__
            def init(self,budget):original(self,budget);credits.append(self)
            g._ProjectionCredit.__init__=init
            def checkpoint(actual,holder):
                if actual==stage:raise marker
            try:
                try:common.measure(g,left,right,checkpoint=checkpoint)
                except BaseException as exc:assert exc is marker
                else:raise AssertionError('optional abort/deadline returned success')
            finally:g._ProjectionCredit.__init__=original
            credit=credits[0]
            assert credit.balance>=0 and credit.available_credit>=0 and credit.pending_work_start is None
            assert credit.spent>0 and credit.balance==credit.earned_bounds+credit.earned_narrow-credit.spent
            stops.append(dict(stage=stage,exception=type(marker).__name__,actual_debit=credit.spent,
                              final_credit=credit.balance,returned_success=False))
    # Use the original service context and original monotonic deadline, never a
    # renewed deadline or virtual clock. Test callback waits only until expiry.
    instance=object.__new__(service.LiveSpatialService);instance.request_budget_s=.1
    deadline_receipt={};credits=[];original=g._ProjectionCredit.__init__
    def init(self,budget):original(self,budget);credits.append(self)
    g._ProjectionCredit.__init__=init
    try:
        with instance._request_budget() as request:
            fixed=request['deadline'];deadline_receipt['original_deadline']=fixed
            def checkpoint(stage,holder):
                if stage=='surface_proximity_witness_projection_tests':
                    while time.monotonic()<fixed:pass
                    deadline_receipt['target_stage']=stage
                instance._check_request_budget(stage)
            try:common.measure(g,left,right,checkpoint=checkpoint)
            except service.RequestBudgetError as exc:
                assert exc.code=='live_request_expired' and request['deadline']==fixed
                deadline_receipt.update(code=exc.code,expired_at=time.monotonic(),returned_success=False)
            else:raise AssertionError('actual wall expiry returned success')
    finally:g._ProjectionCredit.__init__=original
    assert deadline_receipt['target_stage']=='surface_proximity_witness_projection_tests'
    credit=credits[0];assert credit.balance>=0 and credit.pending_work_start is None
    deadline_receipt.update(final_credit=credit.balance,actual_debit=credit.spent,deadline_renewed=False)
    # Custom ledger counters from a previous caller cannot fund a new query.
    _,left,right=next(row for row in common.fixtures() if row[0]=='tree_289_equal_nonzero')
    diagnostics={'witness_projection_credit_balance':1000000,'witness_projection_credit_node_units':1000000,
                 'witness_projection_credit_spent_units':1000000,'witness_projection_tests':1000}
    value=g.measure_surface_proximity(left,right,lambda stage:None,diagnostics=diagnostics)
    assert value['measurement_valid']
    assert diagnostics['witness_projection_credit_attempts']==0
    assert diagnostics['witness_projection_credit_balance']==diagnostics['witness_projection_credit_node_units']<100
    return dict(status='PASS',old_strict_equality_bits=math_proof,original_source_invalid_and_stop_contract=invalid_and_original_stops,
                optional_attempt_abort_debits=stops,actual_original_wall_deadline=deadline_receipt,
                reused_diagnostics_new_query=diagnostics,real_client_cancellation_tested=False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true',required=True)
    parser.add_argument('--af-only',action='store_true')
    parser.add_argument('--barrier-from',type=Path)
    parser.add_argument('--reuse-zero-from',type=Path)
    parser.add_argument('--phase',choices=('main','budget','prefix','prefix_mixed','units','legacy'),default='main')
    parser.add_argument('--runtime-root',type=Path,default=HERE/'private/runtime')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    source=Path(__file__).read_bytes()
    with (args.output/'RUNNER_SOURCE.py').open('xb') as out:out.write(source)
    begun=time.perf_counter_ns();cpu=time.process_time_ns()
    receipt=dict(schema='m6-031-independent-controls-v1',status='RUNNING',source=artifact(__file__),
        runner_source=artifact(args.output/'RUNNER_SOURCE.py'),started_at=datetime.now(timezone.utc).isoformat(),
        Blender_started=False,sections={},errors=[])
    run=None
    try:
        run=Run(args.output,args.runtime_root.resolve())
        if args.af_only:receipt['sections']['AF_original_barrier']=dict(status='PASS',barrier=original_barrier(run,args.reuse_zero_from))
        else:
            assert args.barrier_from is not None
            barrier=verify_barrier(run,args.barrier_from)
            if args.phase=='main':receipt['sections']['G_main']=main_G_phase(run,barrier)
            elif args.phase=='budget':receipt['sections']['budget_and_real_composite']=budget_and_composite_phase(run)
            elif args.phase=='prefix':receipt['sections']['logical_prefix_and_ledger']=prefix_phase(run)
            elif args.phase=='prefix_mixed':receipt['sections']['mixed_witness_prefix']=prefix_phase(run,mixed_only=True)
            elif args.phase=='units':receipt['sections']['ledger_units_shift']=ledger_units_and_shift_phase(run)
            elif args.phase=='legacy':receipt['sections']['legacy_and_original_deadline']=legacy_and_deadline_phase(run)
            else:raise NotImplementedError('phase implementation pending')
    except BaseException as exc:
        receipt['errors'].append(dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
    receipt['ordered_execution']=[] if run is None else run.order
    receipt['status']='PASS' if not receipt['errors'] and all(s['status']=='PASS' for s in receipt['sections'].values()) else 'FAIL'
    receipt['elapsed_ns']=time.perf_counter_ns()-begun;receipt['cpu_ns']=time.process_time_ns()-cpu
    ref=save(args.output/'RESULT.json',receipt)
    print(json.dumps(dict(status=receipt['status'],result=ref,wall_s=receipt['elapsed_ns']/1e9),indent=2))
    raise SystemExit(0 if receipt['status']=='PASS' else 1)

if __name__=='__main__':main()
