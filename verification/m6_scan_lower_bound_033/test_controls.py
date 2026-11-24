"""033 independent synthetic/offline proof and cache-boundary controls.

No Blender, archived business scene or performance matrix is run here. Every
attempt keeps its executed runner bytes, raw results and immutable timing.
"""
from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction as Q
import hashlib
import importlib
import importlib.util
import inspect
import json
import math
from pathlib import Path
import sys
import time
import traceback
from types import ModuleType

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'m6_bounded_surface_scan_027'

def artifact(path):
    p=Path(path).resolve(strict=True);raw=p.read_bytes()
    return dict(path=str(p),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def save(path,value):
    with Path(path).open('x',encoding='utf8',newline='\n') as out:
        json.dump(value,out,ensure_ascii=False,allow_nan=False,indent=2);out.write('\n')
    return artifact(path)
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module;spec.loader.exec_module(module);return module

common=load('_lower033_previous_controls',OLD/'test_controls.py')
oracle=load('_lower033_fraction_oracle',OLD/'oracle.py')
Mesh=common.Mesh
mesh=common.triangles
point=common.point

def modules(arms):
    result={}
    for arm in arms:
        alias='_lower033_'+arm;package=ModuleType(alias)
        package.__path__=[str(HERE/'private/runtime'/arm/'repo/human_eye_plugin')];sys.modules[alias]=package
        result[arm]={name:importlib.import_module(alias+'.'+name)
                     for name in ('surface_proximity','scene_cache','scene_residency')}
    return result

def measure(kernel,left,right,tau,*,checkpoint=None,prepaid=0):
    original=kernel._Work
    class Prepaid(original):
        def __init__(self,check,diagnostics):
            super().__init__(check,diagnostics)
            if prepaid:self.consume(prepaid,'equivalent_prepaid_prior_work')
    if prepaid:kernel._Work=Prepaid
    try:return common.measure(kernel,left,right,tau=tau,checkpoint=checkpoint)
    finally:kernel._Work=original

def record_negative(value,kernel):
    assert type(value) is kernel._SurfaceScanNegative
    return dict(type=type(value).__name__,threshold_key=list(value.threshold_key),
        lower_key=None if getattr(value,'lower_key',None) is None else list(value.lower_key),
        lower_strict=getattr(value,'lower_strict',None),payload=value._cache_payload(),work=getattr(value,'work',None),
        no_fake_distance_or_points=not any(hasattr(value,k) for k in ('distance_m','point_a_world','point_b_world','_exact_distance_sq')))

def fixtures():
    plane=((20,-20,0),(0,20,-20),(-20,0,20))
    moved=tuple(tuple(x+1 for x in p) for p in plane)
    tiny=math.nextafter(0.,math.inf)
    edge_outside=((10.25,0,-10.25),(10.5,-.25,-10.25),(10.25,.25,-10.5))
    mixed=[edge_outside]*85+[moved]*85+[tuple((p[0]+100+i/1024,p[1],p[2]) for p in plane) for i in range(87)]
    return [
        ('linear_aabb',mesh('a',[point((0,0,0))]),mesh('b',[point((2,0,0))]),1.),
        ('node_aabb',mesh('a',[point((0,0,0))]),mesh('b',[point((2+i/1024,0,0)) for i in range(257)]),1.),
        ('plane_cover',mesh('a',[plane]),mesh('b',[moved]*257),1.),
        ('linear_exact_leaf',mesh('a',[plane]),mesh('b',[moved]),1.),
        ('rational_exact_leaf',mesh('a',[point((0,0,0))]),mesh('b',[((1,0,1),(0,2,1),(0,2,1))]),1.25),
        ('mixed_terminal_min',mesh('a',[plane]),mesh('b',mixed),.25),
        ('zero_contact',mesh('a',[point((0,0,0))]),mesh('b',[point((0,0,0))]),0.),
        ('zero_positive',mesh('a',[point((0,0,0))]),mesh('b',[point((1,0,0))]),0.),
        ('subnormal_gap',mesh('a',[point((0,0,0))]),mesh('b',[point((tiny,0,0))]),0.),
        ('wide_lower_fallback',mesh('a',[((0,0,0),(0,0,tiny),(0,0,0))]),mesh('b',[point((1e308,0,0))]),1.),
    ]

def baseline_phase(loaded):
    return dict(status='PASS',kernel=common.kernel_controls(loaded,oracle),
                cache=common.cache_controls(loaded['B'],oracle),
                scope='unchanged 027 independent numerical and cache controls on frozen 033 A/B sources')

def exact_key(kernel,tau):
    fraction=Q(tau)
    return kernel._exact_distance_key(fraction.numerator**2,1,fraction.denominator)

def mathematical_phase(loaded,output):
    a=loaded['A']['surface_proximity'];b=loaded['B']['surface_proximity'];d=loaded['D']['surface_proximity'];rows=[]
    for label,left,right,tau in fixtures():
        truth=oracle.exact_mesh_distance(left,right)
        va,ha,_=common.measure(a,left,right)
        vb,hb,_=measure(b,left,right,tau);vd,hd,trace=measure(d,left,right,tau)
        negative=truth['distance_squared']>Q(tau)**2
        if negative:
            assert type(vb) is b._SurfaceScanNegative and type(vd) is d._SurfaceScanNegative
            bound=getattr(vd,'lower_key',None)
            if bound is not None:
                assert Q(tau)**2<oracle.key_squared(bound)<=truth['distance_squared']
                assert vd.lower_strict is False
            if label=='wide_lower_fallback':assert bound is None
            evidence=record_negative(vd,d)
            assert evidence['no_fake_distance_or_points']
        else:
            assert isinstance(vd,dict) and vd.get('measurement_valid')
            pa=oracle.validate_measurement(va,ha,left,right,truth)
            pb=oracle.validate_measurement(vb,hb,left,right,truth)
            pd=oracle.validate_measurement(vd,hd,left,right,truth)
            assert pa['public']==pb['public']==pd['public']
            evidence=dict(public=pd,work=vd['work'])
        ref=save(output/(label+'_MATH.json'),dict(fixture=label,threshold=tau,truth_squared=str(truth['distance_squared']),
            canonical_native_rows=list(truth['input_pair']),expected_negative=negative,D=evidence,
            B=record_negative(vb,b) if negative else dict(public=pb),A_known=va.get('measurement_valid'),
            original_stages=sorted(set(trace))))
        rows.append(dict(fixture=label,raw=ref))
    # A completed bound d>=2 must use strict comparison, while the old d>tau0
    # rule independently retains inclusive reuse of its own original tau0.
    _,left,right,tau=fixtures()[0];negative,_,_=measure(d,left,right,tau)
    equality=[]
    for requested,expected in ((.5,'threshold'),(1.,'threshold'),(1.5,'lower_bound'),
        (math.nextafter(2.,0.),'lower_bound'),(2.,None),(math.nextafter(2.,math.inf),None)):
        used=negative._exclusion_kind(exact_key(d,requested),lambda stage:None)
        assert used==expected,(requested,used,expected)
        equality.append(dict(requested=requested,exact_squared=str(Q(requested)**2),exclusion=used))
    fields=negative._cache_payload()
    assert not any(word in json.dumps(fields) for word in ('vertices','triangles','directions','work_units','coverage'))
    assert len(json.dumps(fields))<16384
    return dict(status='PASS',fixtures=rows,strict_equality_ULP=equality,bounded_scalar_payload=fields)

def capture_fixture(modules,decoder=None,*,edit=False,delete=False,epoch=1,revision=None):
    decoder=decoder or modules['scene_residency'].SceneDeltaDecoder()
    ids=('a','c') if delete else ('a','b','c')
    values={'a':0.,'b':.5 if edit else 2.,'c':10.}
    matrix=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    frame=revision if revision is not None else 3 if delete else 2 if edit else 1
    identity=dict(schema_version='1.0',document_epoch='d'*64,
                  object_instances={oid:oid+'-instance' for oid in ids},capture_scope='surface_scan_candidates')
    full=dict(identity,capture_scope='complete_scene_meshes')
    meshrows=[dict(object_id=oid,name=oid,_scene_resource=dict(id=oid,revision=2 if edit and oid=='b' else 1,matrix=matrix,scale=1)) for oid in ids]
    scene=dict(unit='m',coordinate_frame='world',source='blender',capture_scope='surface_scan_candidates',revision='fixture-'+str(frame),
        capture_state=dict(instance_id='033-fixture-connection',epoch=epoch,revision=frame,selection_key='033-fixture'),
        host_identity=identity,meshes=meshrows)
    payload=dict(protocol='single-read-surface-scan-v1',execution_authority=False,capture=scene,
                 binding=dict(host_source_sha256='a'*64,host_identity=full))
    resources=[dict(id=oid,revision=2 if edit and oid=='b' else 1,vertices_local=[(values[oid],0.,0.)]*3,
        faces=[[0,1,2]],edges=[[0,1],[1,2],[2,0]]) for oid in ids]
    decoded=decoder.apply(dict(schema='human-eye-scene-delta-v1',capture=payload,resources=resources,live_resources=list(ids)))
    deps=decoder.surface_scan_dependencies(decoded);assert deps is not None
    meshes=[Mesh(row['object_id'],row['vertices'],row['faces']) for row in decoded['capture']['meshes']]
    return decoder,decoded,deps,meshes

def cache_phase(loaded,output):
    m=loaded['D'];kernel=m['surface_proximity'];Cache=m['scene_cache'].SpatialSceneCache
    source_sha=artifact(kernel.__file__)['sha256'];calls=[]
    def bind(cache,decoder=None,**opts):
        decoder,packet,deps,meshes=capture_fixture(m,decoder,**opts)
        assert cache._bind_surface_scan_meshes(meshes,deps,source_sha,capture=packet)
        return decoder,packet,deps,meshes
    def call(cache,left,right,tau,*,ordinary=False,checkpoint=None):
        diagnostics={}
        def compute():
            calls.append(dict(a=left.object_id,b=right.object_id,tau=tau,ordinary=ordinary))
            return common.measure(kernel,left,right)[0] if ordinary else measure(kernel,left,right,tau,checkpoint=checkpoint)[0]
        value,hit=cache.pair_measurement(left,right,compute,algorithm_version='033-controls',parameters={'exact':True},
            _surface_scan=not ordinary,_diagnostics=diagnostics,
            _surface_scan_threshold_key=None if ordinary else exact_key(kernel,tau),_surface_scan_checkpoint=checkpoint)
        return value,hit,diagnostics
    cache=Cache();decoder,packet,deps,objects=bind(cache)
    a,b,c=objects;rows=[]
    for tau,want_hit in ((1.,False),(.5,True),(1.5,True),(math.nextafter(2.,0.),True),(2.,False),(math.nextafter(2.,math.inf),True),(1.,True)):
        value,hit,diag=call(cache,a,b,tau);assert hit is want_hit
        if tau<2 and len(calls)==1:assert type(value) is kernel._SurfaceScanNegative
        else:assert isinstance(value,dict) and value['distance_m']==2.
        rows.append(dict(tau=tau,hit=hit,diagnostics=diag))
    ordinary=Cache();_,_,_,obs=bind(ordinary)
    call(ordinary,obs[0],obs[1],1.)
    value,hit,_=call(ordinary,obs[0],obs[1],1.5,ordinary=True)
    assert not hit and value['measurement_valid'] and value['distance_m']==2.
    life=Cache();decoder,packet,deps,objects=bind(life);a,b,c=objects
    call(life,a,b,1.);call(life,a,c,1.)
    decoder,packet,deps,refreshed=bind(life,decoder,revision=2)
    refresh=call(life,refreshed[0],refreshed[1],1.5);assert refresh[1]
    decoder,packet,deps,edited=bind(life,decoder,edit=True,revision=3)
    changed=call(life,edited[0],edited[1],1.5);unchanged=call(life,edited[0],edited[2],1.5)
    assert not changed[1] and changed[0]['distance_m']==.5 and unchanged[1]
    stale_b=edited[1]
    decoder,packet,deps,deleted=bind(life,decoder,edit=True,delete=True,revision=4)
    assert [obj.object_id for obj in deleted]==['a','c']
    keep=call(life,deleted[0],deleted[1],1.5);assert keep[1]
    stale=call(life,deleted[0],stale_b,.25);assert not stale[1] and stale[2]['surface_dependency_used'] is False
    decoder,packet,deps,reconnected=bind(life)
    reconnect=call(life,reconnected[0],reconnected[2],1.5);assert not reconnect[1]
    decoder,packet,deps,epoch_objects=bind(life,decoder,epoch=2)
    epoch=call(life,epoch_objects[0],epoch_objects[2],1.5);assert not epoch[1]
    # No authority token and a changed source identity cannot inherit negatives.
    unbound=Cache();old=len(calls);call(unbound,a,c,1.);call(unbound,a,c,1.5)
    assert len(calls)==old+2 and unbound.stats()['measurement_entries']==0
    foreign=Cache();decoder,packet,deps,obs=bind(foreign);call(foreign,obs[0],obs[1],1.)
    assert foreign._bind_surface_scan_meshes(obs,deps,'e'*64,capture=packet)
    switched=call(foreign,obs[0],obs[1],1.5);assert not switched[1]
    forged=deepcopy(packet);assert not foreign._bind_surface_scan_meshes(obs,deps,source_sha,capture=forged)
    cap=Cache(max_measurements=1);_,_,_,obs=bind(cap)
    call(cap,obs[0],obs[1],1.);call(cap,obs[0],obs[2],1.);again=call(cap,obs[0],obs[1],1.5)
    assert not again[1] and cap.stats()['measurement_entries']==1 and cap._bytes()==cap._slow_recount_bytes()
    exported=cap.export_state();assert '_surface_scan_negative' not in json.dumps(exported)
    cap.import_state(exported,preserve_measurements=False);assert cap.stats()['measurement_entries']==0
    # Unknown results never become reusable exclusions.
    unknown=Cache();_,_,_,obs=bind(unknown)
    for _ in range(2):
        value,hit=unknown.pair_measurement(obs[0],obs[1],lambda:dict(measurement_valid=False,reason='fixture_unresolved'),
            algorithm_version='033-controls',_surface_scan=True,_surface_scan_threshold_key=exact_key(kernel,1.))
        assert not hit
    assert unknown.stats()['measurement_entries']==0
    return dict(status='PASS',online_equality_ULP=rows,normal_refresh_reuses=refresh[1],edit_changed_misses=not changed[1],
        edit_unchanged_inherits=unchanged[1],delete_unchanged_inherits=keep[1],deleted_object_cannot_use_bound=not stale[1],
        reconnect_misses=not reconnect[1],epoch_misses=not epoch[1],runtime_source_change_misses=not switched[1],
        LRU_bytes_accounting_exact=True,unknown_not_memoized=True,import_export_no_negative_transfer=True,
        ordinary_nearest_recomputes=True,no_wall_clock_TTL_added=True,actual_compute_calls=calls)

def coverage_phase(loaded,output,*,mixed_only=False):
    d=loaded['D']['surface_proximity'];proof_class=d._ScanLowerProof
    originals=(proof_class.__init__,proof_class.aabb,proof_class.plane,proof_class.exact_leaf)
    cases=[]
    selected=[row for row in fixtures() if row[0]=='mixed_terminal_min'] if mixed_only else fixtures()[:5]
    for label,left,right,tau in selected:
        events=[];instances=[];covered=set()
        def init(self,*args,**kwargs):originals[0](self,*args,**kwargs);instances.append(self)
        def node_rows(node):
            return list(node[3]) if node[3] is not None else node_rows(node[4])+node_rows(node[5])
        def add(self,kind,pairs,ratio):
            assert len(pairs)==len(set(pairs)) and not covered.intersection(pairs)
            covered.update(pairs)
            factor=self.factor
            for i,j in pairs:
                a=[left.vertices[v] for v in left.faces[i]];b=[right.vertices[v] for v in right.faces[j]]
                true=oracle.triangle_distance(a,b)[0]
                assert ratio/Q(factor*factor)<=true
            events.append(dict(kind=kind,weight=len(pairs),native_pairs=[list(pair) for pair in pairs],
                integer_frame_lower=str(ratio),world_lower=str(ratio/Q(factor*factor))))
        def aabb(self,a,b,weight=1,kind='leaf_aabb'):
            caller=inspect.currentframe().f_back.f_locals
            if kind=='node_aabb':
                pairs=[(i,j) for i in node_rows(caller['left']) for j in node_rows(caller['right'])]
            else:pairs=[(caller['i'],caller['j'])]
            assert len(pairs)==weight
            ratio=Q(sum(max(xlo-yhi,ylo-xhi,0)**2 for (xlo,xhi),(ylo,yhi) in zip(a,b)))
            add(self,kind,pairs,ratio)
            return originals[1](self,a,b,weight,kind)
        def plane(self,a,b,planes):
            caller=inspect.currentframe().f_back.f_locals
            distances,squared=(planes[0],a[2]) if planes[1] is None else (planes[1],b[2])
            assert squared>0 and (all(x>0 for x in distances) or all(x<0 for x in distances))
            add(self,'plane',[(caller['i'],caller['j'])],Q(min(abs(x) for x in distances)**2,squared))
            return originals[2](self,a,b,planes)
        def exact_leaf(self,candidate):
            caller=inspect.currentframe().f_back.f_locals
            add(self,'exact_leaf',[(caller['i'],caller['j'])],Q(candidate[0],candidate[1]))
            return originals[3](self,candidate)
        proof_class.__init__,proof_class.aabb,proof_class.plane,proof_class.exact_leaf=init,aabb,plane,exact_leaf
        try:value,holder,_=measure(d,left,right,tau)
        finally:proof_class.__init__,proof_class.aabb,proof_class.plane,proof_class.exact_leaf=originals
        assert type(value) is d._SurfaceScanNegative and value.lower_key is not None
        assert covered=={(i,j) for i in range(len(left.faces)) for j in range(len(right.faces))}
        instance=instances[0];assert instance.remaining==0 and not instance.active
        expected=min(Q(e['world_lower']) for e in events)
        assert oracle.key_squared(value.lower_key)==expected
        if mixed_only:
            assert {'node_aabb','plane','exact_leaf'}<={event['kind'] for event in events}
            assert expected==Q(1,8)
        ref=save(output/(label+'_COVERAGE.json'),dict(fixture=label,full_native_pair_count=len(covered),
            terminal_partition_disjoint=True,every_terminal_checked_against_independent_fraction_distance=True,
            terminals=events,negative=record_negative(value,d),final_remaining=instance.remaining))
        cases.append(dict(fixture=label,raw=ref))
    if mixed_only:return dict(status='PASS',mixed_full_partition=cases,
        global_minimum_uses_actual_exact_leaf_not_larger_plane_or_node_lower=True)
    # Simulate one omitted terminal notification while keeping original full
    # traversal intact. This must lose the upgrade, never the original d>tau.
    _,left,right,tau=next(row for row in fixtures() if row[0]=='plane_cover')
    original_record=proof_class._record;captured=[];dropped=False
    def init(self,*args,**kwargs):originals[0](self,*args,**kwargs);captured.append(self)
    def record(self,kind,weight,make):
        nonlocal dropped
        if not dropped:dropped=True;return
        return original_record(self,kind,weight,make)
    proof_class.__init__,proof_class._record=init,record
    try:missing,_,_=measure(d,left,right,tau)
    finally:proof_class.__init__,proof_class._record=originals[0],original_record
    assert dropped and type(missing) is d._SurfaceScanNegative and missing.lower_key is None
    assert captured[0].remaining==1 and missing.work['scan_lower_bound_fallback_reason']=='incomplete_terminal_partition'
    assert missing._exclusion_kind(exact_key(d,1.5),lambda stage:None) is None
    assert missing._exclusion_kind(exact_key(d,1.),lambda stage:None)=='threshold'
    # A partial collector followed by a positive contact is never a negative.
    left=mesh('a',[point((0,0,0))]);right=mesh('b',[point((2,0,0)),point((0,0,0))])
    value,holder,_=measure(d,left,right,1.)
    truth=oracle.exact_mesh_distance(left,right)
    oracle.validate_measurement(value,holder,left,right,truth)
    assert value['work']['scan_lower_bound_fallback_reason']=='positive_hit'
    return dict(status='PASS',full_partitions=cases,missing_one_exit=dict(negative=record_negative(missing,d),remaining=1,
        higher_threshold_cannot_reuse=True,original_threshold_still_reuses=True),partial_then_positive=value)

def budget_phase(loaded,output):
    b=loaded['B']['surface_proximity'];d=loaded['D']['surface_proximity'];rows=[];plan=[]
    examples=[row for row in fixtures() if row[0] in ('linear_aabb','plane_cover','rational_exact_leaf')]
    for label,left,right,tau in examples:
        base,_,_=measure(b,left,right,tau)
        assert type(base) is b._SurfaceScanNegative
        amount=base.work['work_units']
        plan.append(dict(fixture=label,original_B_work=amount,
            tests=[dict(remaining_after_B=remaining,prepaid=b.MAX_WORK_UNITS-amount-remaining)
                   for remaining in (-1,0,1,127,128,129)]))
    save(output/'BUDGET_PLAN.json',dict(frozen_offsets=[-1,0,1,127,128,129],B_only_calibration=plan,
                                      original_work_limit=b.MAX_WORK_UNITS,no_global_limit_changes=True))
    for fixture,entry in zip(examples,plan):
        label,left,right,tau=fixture
        for test in entry['tests']:
            prepaid=test['prepaid'];vb,_,_=measure(b,left,right,tau,prepaid=prepaid)
            vd,_,_=measure(d,left,right,tau,prepaid=prepaid)
            known=type(vb) is b._SurfaceScanNegative
            if known:
                assert type(vd) is d._SurfaceScanNegative
                assert vb.threshold_key==vd.threshold_key and vd.work['work_units']==vb.work['work_units']
                if test['remaining_after_B']<128:assert vd.lower_key is None
                else:assert vd.lower_key is not None
                detail=dict(B=record_negative(vb,b),D=record_negative(vd,d))
            else:
                assert not vb['measurement_valid'] and not vd['measurement_valid'] and vb['reason']==vd['reason']=='surface_work_budget'
                detail=dict(B=vb,D=vd)
            rows.append(dict(fixture=label,prepaid=prepaid,remaining_after_B=test['remaining_after_B'],B_known=known,
                no_original_known_to_unknown=True,evidence=detail))
    # Bound the optional collector's own budget, including failed completion.
    def proof_with_budget():return d._ScanLowerProof((1,1),d._Work(lambda stage:None,{}),1,1)
    left=((0,0),)*3;right=((2,2),(0,0),(0,0))
    normal=proof_with_budget();normal.aabb(left,right);assert normal.finish() is not None
    unit_cost=normal.units;private=[]
    for available in (unit_cost-1,unit_cost):
        proof=proof_with_budget();proof.units=d.SCAN_LOWER_PROOF_MAX_UNITS-available
        proof.aabb(left,right);key=proof.finish()
        assert (key is not None) is (available==unit_cost)
        assert proof.units<=d.SCAN_LOWER_PROOF_MAX_UNITS
        private.append(dict(available=available,normal_complete_cost=unit_cost,upgraded=key is not None,
                            actual_units=proof.units,status=proof.budget.counts))
    # In the actual entry, optional allowance exhaustion preserves the B proof.
    original_init=d._ScanLowerProof.__init__
    def prepaid_private(self,*args,**kwargs):
        original_init(self,*args,**kwargs);self.units=d.SCAN_LOWER_PROOF_MAX_UNITS-unit_cost+1
    d._ScanLowerProof.__init__=prepaid_private
    try:limited,_,_=measure(d,*fixtures()[0][1:])
    finally:d._ScanLowerProof.__init__=original_init
    assert type(limited) is d._SurfaceScanNegative and limited.lower_key is None
    assert limited.work['scan_lower_bound_fallback_reason']=='private_work_limit'
    malformed=[]
    for name,action in [
        ('missing_exit',lambda p:None),('overweight',lambda p:p.aabb(left,right,2)),
        ('missing_plane',lambda p:p.plane(None,None,None)),('missing_exact_leaf',lambda p:p.exact_leaf(None)),
        ('not_above_threshold',lambda p:p.exact_leaf((1,1,('points',(0,0,0),(1,0,0))))),
        ('ratio_reduced_over_4096bits',lambda p:p.exact_leaf((1<<4096,1,('points',(0,0,0),(1,0,0))))),
        ('scratch_product_precheck',lambda p:p.aabb(((0,0),)*3,((1<<4096,1<<4096),(0,0),(0,0)))),
    ]:
        proof=proof_with_budget();action(proof);assert proof.finish() is None
        malformed.append(dict(case=name,status=proof.budget.counts,remaining=proof.remaining))
    # Enhanced cache payloads are scalar and reject malformed ratios/strictness.
    negative,_,_=measure(d,*fixtures()[0][1:]);payload=negative._cache_payload();rejected=[]
    for name,change in [
        ('strictness_true',lambda p:p.update(_surface_scan_lower_strict=True)),
        ('negative_numerator',lambda p:p['_surface_scan_lower_v1'].__setitem__(0,-1)),
        ('zero_denominator',lambda p:p['_surface_scan_lower_v1'].__setitem__(1,0)),
        ('bool_component',lambda p:p['_surface_scan_lower_v1'].__setitem__(0,True)),
        ('oversize_integer',lambda p:p['_surface_scan_lower_v1'].__setitem__(0,1<<4096)),
        ('oversize_exponent',lambda p:p['_surface_scan_lower_v1'].__setitem__(2,16385)),
        ('missing_lower_field',lambda p:p.pop('_surface_scan_lower_strict')),
    ]:
        altered=deepcopy(payload);change(altered)
        try:d._SurfaceScanNegative._from_cache(altered)
        except ValueError:rejected.append(name)
        else:raise AssertionError('malformed lower proof accepted: '+name)
    # Cooperative stop and original typed expiry must cross every new stage
    # and cache publication without returning or installing a partial proof.
    service=importlib.import_module(d.__package__+'.live_service')
    m=loaded['D'];Cache=m['scene_cache'].SpatialSceneCache
    sha=artifact(d.__file__)['sha256'];stopped=[]
    def bind_new():
        cache=Cache();_,packet,deps,objects=capture_fixture(m)
        assert cache._bind_surface_scan_meshes(objects,deps,sha,capture=packet)
        return cache,objects
    def cached(cache,objects,tau,check):
        return cache.pair_measurement(objects[0],objects[1],
            lambda:measure(d,objects[0],objects[1],tau,checkpoint=check)[0],algorithm_version='033-budget-controls',
            _surface_scan=True,_surface_scan_threshold_key=exact_key(d,tau),_surface_scan_checkpoint=check)
    stages=('surface_scan_lower_terminal','surface_scan_lower_arithmetic','surface_scan_lower_normalize',
        'surface_scan_lower_compare','surface_scan_lower_finish','surface_proximity_publish',
        'surface_proximity_complete','surface_scan_negative_cache_store')
    for stage in stages:
        for kind in ('cooperative_abort','original_deadline'):
            cache,objects=bind_new()
            marker=common.Stopped('033 synthetic cooperative abort') if kind=='cooperative_abort' else service.RequestBudgetError('expired',stage)
            reached=[]
            def check(actual):
                if actual==stage:reached.append(actual);raise marker
            try:cached(cache,objects,1.,check)
            except BaseException as exc:assert exc is marker
            else:raise AssertionError('stopped result returned '+stage)
            assert reached and cache.stats()['measurement_entries']==0 and cache._measurement_bytes==0
            stopped.append(dict(stage=stage,kind=kind,returned_success=False,new_entries=0))
    # Existing complete proof survives a later comparison's expired request.
    cache,objects=bind_new();cached(cache,objects,1.,lambda stage:None)
    snapshot=dict(cache._measurements);charge=cache._measurement_bytes
    marker=service.RequestBudgetError('expired','surface_scan_lower_cache_compare')
    def fail_compare(stage):
        if stage=='surface_scan_lower_cache_compare':raise marker
    try:cached(cache,objects,1.5,fail_compare)
    except BaseException as exc:assert exc is marker
    else:raise AssertionError('expired stronger cache comparison returned')
    assert dict(cache._measurements)==snapshot and cache._measurement_bytes==charge
    # Real monotonic original request deadline. B is known before expiry, then
    # D's cache comparison reaches the same deadline; it is never reset.
    instance=object.__new__(service.LiveSpatialService);instance.request_budget_s=.1
    wall={}
    with instance._request_budget() as request:
        original_deadline=request['deadline'];cache,objects=bind_new()
        vb,_,_=measure(b,objects[0],objects[1],1.,checkpoint=lambda stage:instance._check_request_budget(stage))
        assert type(vb) is b._SurfaceScanNegative
        vd,hit=cached(cache,objects,1.,lambda stage:instance._check_request_budget(stage))
        assert not hit and vd.lower_key is not None
        before=dict(cache._measurements)
        def expire(stage):
            if stage=='surface_scan_lower_cache_compare':
                while time.monotonic()<original_deadline:pass
            instance._check_request_budget(stage)
        try:cached(cache,objects,1.5,expire)
        except service.RequestBudgetError as exc:
            assert exc.code=='live_request_expired' and request['deadline']==original_deadline
            wall=dict(B_known_before_expiry=True,D_known_cold_before_expiry=True,
                D_compare_after_expiry='live_request_expired',original_deadline=original_deadline,
                expired_at=time.monotonic(),deadline_reset=False,returned_expired_success=False,
                original_cache_entry_unchanged=dict(cache._measurements)==before)
        else:raise AssertionError('real wall expiry returned a cached proof')
    with instance._request_budget():
        resumed,hit=cached(cache,objects,1.5,lambda stage:instance._check_request_budget(stage))
        assert hit and type(resumed) is d._SurfaceScanNegative
    constants=('MAX_FACES','MAX_TRIANGLE_PAIRS','MAX_NARROW_PHASE_PAIRS','MAX_WORK_UNITS','MAX_BITS','_MAX_SCRATCH_BITS','LINEAR_PAIR_LIMIT')
    assert all(getattr(b,name)==getattr(d,name) for name in constants)
    return dict(status='PASS',original_work_boundary=rows,optional_private_boundary=private,
        actual_private_allowance_degrades_to_old_B=record_negative(limited,d),incomplete_or_invalid_obligations=malformed,
        malformed_cache_payloads_rejected=rejected,abort_and_expiry_stages=stopped,
        prior_entry_survives_expired_comparison=True,actual_original_wall_deadline=wall,
        new_separate_request_can_reuse_prior_complete_proof=True,
        unchanged_original_limits={name:getattr(d,name) for name in constants},real_client_wire_cancel_tested=False)

def shared_source_phase(loaded,output):
    m=loaded['D'];d=m['surface_proximity'];cache=m['scene_cache'].SpatialSceneCache()
    decoder=m['scene_residency'].SceneDeltaDecoder();calls=[]
    def bind(*,move_clone=False,resource_edit=False):
        ids=('a','b','clone');matrix=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
        identity=dict(schema_version='1.0',document_epoch='shared-document',capture_scope='surface_scan_candidates',
                      object_instances={oid:'instance-'+oid for oid in ids})
        scene=dict(unit='m',coordinate_frame='world',source='blender',capture_scope='surface_scan_candidates',
            revision='shared-'+str(move_clone)+'-'+str(resource_edit),host_identity=identity,
            capture_state=dict(instance_id='shared-capture',epoch=1,revision=3 if resource_edit else 2 if move_clone else 1,selection_key='shared'),meshes=[])
        for oid in ids:
            transform=deepcopy(matrix)
            if oid=='clone' and move_clone:transform[0][3]=-1.75
            rid='a' if oid=='a' else 'b'
            scene['meshes'].append(dict(object_id=oid,name=oid,_scene_resource=dict(id=rid,
                revision=2 if resource_edit and rid=='b' else 1,matrix=transform,scale=1)))
        payload=dict(protocol='single-read-surface-scan-v1',execution_authority=False,capture=scene,
            binding=dict(host_source_sha256='a'*64,host_identity=dict(identity,capture_scope='complete_scene_meshes')))
        resources=[dict(id=rid,revision=2 if resource_edit and rid=='b' else 1,
            vertices_local=[(0. if rid=='a' else .5 if resource_edit else 2.,0.,0.)]*3,
            faces=[[0,1,2]],edges=[[0,1],[1,2],[2,0]]) for rid in ('a','b')]
        decoded=decoder.apply(dict(schema='human-eye-scene-delta-v1',capture=payload,resources=resources,live_resources=['a','b']))
        deps=decoder.surface_scan_dependencies(decoded);assert deps is not None
        objects=[Mesh(row['object_id'],row['vertices'],row['faces']) for row in decoded['capture']['meshes']]
        assert cache._bind_surface_scan_meshes(objects,deps,artifact(d.__file__)['sha256'],capture=decoded)
        return objects
    def call(objects,j,tau):
        def compute():calls.append((j,tau));return measure(d,objects[0],objects[j],tau)[0]
        return cache.pair_measurement(objects[0],objects[j],compute,algorithm_version='033-shared-controls',
            _surface_scan=True,_surface_scan_threshold_key=exact_key(d,tau))
    objects=bind();first=call(objects,1,1.);clone=call(objects,2,1.)
    assert not first[1] and not clone[1] and len(calls)==2
    clone_repeat=call(objects,2,1.5);assert clone_repeat[1]
    moved=bind(move_clone=True)
    ordinary=call(moved,1,1.5);changed=call(moved,2,1.5)
    assert ordinary[1] and not changed[1] and changed[0]['measurement_valid'] and changed[0]['distance_m']==.25
    edited=bind(resource_edit=True)
    a=call(edited,1,1.5);b=call(edited,2,1.5)
    assert not a[1] and not b[1] and a[0]['distance_m']==b[0]['distance_m']==.5
    return dict(status='PASS',shared_resource_two_distinct_object_instances_miss_initially=True,
        same_instance_strengthened_repeat_hits=True,clone_matrix_edit_invalidates_only_clone=True,
        shared_mesh_resource_edit_invalidates_both_objects=True,actual_solver_calls=calls,
        retained_measurement_bytes=cache._measurement_bytes,exact_accounting=cache._bytes()==cache._slow_recount_bytes())

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',choices=('baseline','inherited_D','math','coverage','coverage_mixed','cache','shared','budget'),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    with (args.output/'RUNNER_SOURCE.py').open('xb') as out:out.write(Path(__file__).read_bytes())
    start=time.perf_counter_ns();cpu=time.process_time_ns()
    receipt=dict(schema='m6-033-offline-controls-v1',status='RUNNING',source=artifact(__file__),
        runner_source=artifact(args.output/'RUNNER_SOURCE.py'),started_at=datetime.now(timezone.utc).isoformat(),
        Blender_started=False,performance_matrix=False,sections={},errors=[],
        exact_reference=artifact(OLD/'oracle.py'),baseline_controls=artifact(OLD/'test_controls.py'))
    try:
        loaded=modules(('A','B') if args.phase=='baseline' else ('A','B','D'))
        receipt['kernel_sources']={a:artifact(m['surface_proximity'].__file__) for a,m in loaded.items()}
        if args.phase=='baseline':value=baseline_phase(loaded)
        elif args.phase=='inherited_D':value=dict(status='PASS',
            inherited_kernel=common.kernel_controls({'A':loaded['A'],'B':loaded['D']},oracle),
            inherited_cache=common.cache_controls(loaded['D'],oracle),
            scope='original 027 tests executed unchanged with D supplied at B interface, including actual invalid indices, nonfinite sources, face limits and unknown propagation')
        elif args.phase=='math':value=mathematical_phase(loaded,args.output)
        elif args.phase=='cache':value=cache_phase(loaded,args.output)
        elif args.phase=='coverage':value=coverage_phase(loaded,args.output)
        elif args.phase=='coverage_mixed':value=coverage_phase(loaded,args.output,mixed_only=True)
        elif args.phase=='budget':value=budget_phase(loaded,args.output)
        elif args.phase=='shared':value=shared_source_phase(loaded,args.output)
        else:raise NotImplementedError('candidate controls await immutable runtime API')
        receipt['sections'][args.phase]=value
    except BaseException as exc:
        receipt['errors'].append(dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
    receipt['status']='PASS' if not receipt['errors'] and all(s['status']=='PASS' for s in receipt['sections'].values()) else 'FAIL'
    receipt['elapsed_ns']=time.perf_counter_ns()-start;receipt['cpu_ns']=time.process_time_ns()-cpu
    ref=save(args.output/'RESULT.json',receipt)
    print(json.dumps(dict(status=receipt['status'],result=ref,wall_s=receipt['elapsed_ns']/1e9),indent=2))
    raise SystemExit(0 if receipt['status']=='PASS' else 1)

if __name__=='__main__':main()
