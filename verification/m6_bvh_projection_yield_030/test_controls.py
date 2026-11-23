"""030 serial independent synthetic controls, with A/D reproduced before F.

This controller never launches Blender or reads archived business geometry.
Every attempt has immutable per-call output and source identity records.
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
from pathlib import Path
import sys
import time
import traceback
from types import ModuleType

HERE=Path(__file__).resolve().parent
PREVIOUS=HERE.parent/'m6_bvh_witness_projection_029'
PINS={
    'A':'52b5abf9a718aa0bcd29abe895f1f07f60ebe2db6ef1cca53b9ec2199f408308',
    'D':'4788d538081bd8337bc1e20bd39abb11739f89e1b86c556e8f34be8e73f09950',
    'F':'a8f4263efbd9958e0fa79daafbbcd12f7546d524388efc1c9be780d99012e09c',
}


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


class Mesh:
    def __init__(self,name,vertices,faces):
        self.object_id=self.name=name
        self.vertices=[tuple(map(float,p)) for p in vertices]
        self.faces=[tuple(map(int,f)) for f in faces]
    def to_dict(self):
        return dict(object_id=self.object_id,name=self.name,vertices=self.vertices,faces=self.faces)


BASE=((20,-20,0),(0,20,-20),(-20,0,20))


def counterexample(near=128,far=480):
    def side(name,layers):
        vertices=[]
        for s,count in layers:
            for i in range(count):
                shift=(s+i/4096,s-i/4096,s)
                vertices.extend(tuple(x+d for x,d in zip(p,shift)) for p in BASE)
        return Mesh(name,vertices,[(3*i,3*i+1,3*i+2) for i in range(len(vertices)//3)])
    return side('left',[(0,near)]),side('right',[(1,near),(2,far)])


def mathematical_input_proof(near,far,left,right):
    """Exact source dyadics, support lower bound, and all-face attainability."""
    rows=[]
    for obj,layers in ((left,[(0,near)]),(right,[(1,near),(2,far)])):
        row=0
        for s,count in layers:
            for i in range(count):
                t=Q(i,4096)
                shift=(Q(s)+t,Q(s)-t,Q(s))
                actual=[tuple(map(Q,obj.vertices[v])) for v in obj.faces[row]]
                expected=[tuple(Q(x)+d for x,d in zip(p,shift)) for p in BASE]
                assert actual==expected
                assert obj.faces[row]==(3*row,3*row+1,3*row+2)
                assert all(sum(p)==3*s for p in actual)
                bary=(Q(1,3)-t/30,Q(1,3)+t/60,Q(1,3)+t/60)
                assert min(bary)>0 and sum(bary)==1
                point=tuple(sum(w*p[k] for w,p in zip(bary,actual)) for k in range(3))
                assert point==(Q(s),Q(s),Q(s))
                rows.append(dict(object=obj.object_id,native_row=row,layer=s,offset_index=i,
                    barycentric=[str(v) for v in bary],attaining_point=[str(v) for v in point]))
                row+=1
    # Cauchy-Schwarz with n=(1,1,1) proves (sum delta)^2/3:
    # near distance²>=3, far>=12. Above witnesses attain each lower bound.
    return dict(status='PASS',near=near,far=far,face_counts=[len(left.faces),len(right.faces)],
        full_pair_count=len(left.faces)*len(right.faces),exact_world_binary64_dyadic=True,
        support_normal=[1,1,1],near_exact_squared='3',far_exact_squared='12',canonical_native_rows=[0,0],
        every_near_pair_attains_squared_3=True,every_far_pair_attains_squared_12=True,face_witnesses=rows,
        input_geometry_sha256=hashlib.sha256(json.dumps([left.to_dict(),right.to_dict()],sort_keys=True,separators=(',',':')).encode()).hexdigest())


class SerialRun:
    def __init__(self,output,runtime_root,*,ad_only=False,barrier_from=None):
        self.output=output;self.runtime_root=runtime_root;self.engines={};self.ordered=[];self.ad_reproduced=False
        self.ad_only=ad_only;self.barrier_from=barrier_from
        self.common=load('_yield030_previous_controls',PREVIOUS/'test_controls.py')
        self.oracle=load('_yield030_independent_oracle',PREVIOUS/'oracle.py')
    def engine(self,arm):
        if arm=='F':assert self.ad_reproduced,'F cannot load or execute before A/D reproduction'
        if arm not in self.engines:
            folder=self.runtime_root/arm/'repo/human_eye_plugin'
            ref=artifact(folder/'surface_proximity.py')
            if arm in PINS:assert ref['sha256']==PINS[arm]
            alias='_yield030_'+arm;package=ModuleType(alias);package.__path__=[str(folder)];sys.modules[alias]=package
            self.engines[arm]=importlib.import_module(alias+'.surface_proximity')
            self.ordered.append(dict(kind='import',arm=arm,source=ref,at_ns=time.perf_counter_ns()))
        return self.engines[arm]
    def call(self,label,arm,left,right,*,checkpoint=None,prepared_pair=None,prepared_trees=None):
        kernel=self.engine(arm);started=time.perf_counter_ns();cpu=time.process_time_ns()
        self.ordered.append(dict(kind='call_start',label=label,arm=arm,at_ns=started))
        value,holder,trace=self.common.measure(kernel,left,right,checkpoint=checkpoint,
            prepared_pair=prepared_pair,prepared_trees=prepared_trees)
        elapsed=time.perf_counter_ns()-started;cpu=time.process_time_ns()-cpu
        raw=dict(label=label,arm=arm,result=value,elapsed_ns=elapsed,cpu_ns=cpu,
            kernel_source=artifact(kernel.__file__),checkpoint_stages=sorted(set(trace)))
        if holder.get('witness_points') is not None:
            origin,factor=holder['pair'][2:4]
            points=tuple(tuple(origin[k]+Q(p[k],factor) for k in range(3)) for p in holder['witness_points'])
            raw['exact_points_world']=[[str(x) for x in p] for p in points]
        ref=save(self.output/(label+'_'+arm+'.json'),raw)
        self.ordered.append(dict(kind='call_end',label=label,arm=arm,at_ns=time.perf_counter_ns(),raw=ref))
        return value,holder,raw
    def validate(self,value,holder,left,right):
        truth=dict(distance_squared=Q(3),input_pair=(0,0))
        return self.common.validate(value,holder,left,right,truth,self.oracle)


def reproduce_and_family(run):
    rows=[];principal=counterexample()
    left,right=principal
    proof=mathematical_input_proof(128,480,left,right)
    save(run.output/'PRINCIPAL_INPUT_PROOF.json',proof)
    if run.barrier_from is None:
        a,ha,ra=run.call('principal_before_F','A',left,right)
        pa=run.validate(a,ha,left,right)
        d,hd,rd=run.call('principal_before_F','D',left,right)
        assert not d['measurement_valid'] and d['reason']=='surface_work_budget'
        assert d['work']['witness_projection_tests']>=32 and d['work'].get('witness_projection_pruned_pairs',0)==0
        run.ad_reproduced=True
        barrier=dict(schema='m6-030-original-AD-barrier-v1',status='PASS',F_loaded_or_run=False,
            input_geometry_sha256=proof['input_geometry_sha256'],A_exact_proof=pa,
            A_raw=artifact(run.output/'principal_before_F_A.json'),D_raw=artifact(run.output/'principal_before_F_D.json'),
            ordered_execution=deepcopy(run.ordered),at_ns=time.perf_counter_ns())
        barrier_ref=save(run.output/'AD_BARRIER.json',barrier)
        if run.ad_only:return dict(status='PASS',barrier_only=True,barrier=barrier_ref)
    else:
        barrier_path=Path(run.barrier_from).resolve(strict=True)
        barrier=json.loads(barrier_path.read_bytes())
        assert barrier['status']=='PASS' and barrier['F_loaded_or_run'] is False
        assert barrier['input_geometry_sha256']==proof['input_geometry_sha256']
        raw=[]
        for arm in ('A','D'):
            ref=barrier[arm+'_raw'];assert artifact(ref['path'])==ref
            value=json.loads(Path(ref['path']).read_bytes())
            assert artifact(run.runtime_root/arm/'repo/human_eye_plugin/surface_proximity.py')['sha256']==value['kernel_source']['sha256']==PINS[arm]
            raw.append(value)
        ra,rd=raw;pa=barrier['A_exact_proof']
        assert ra['result']['measurement_valid'] and rd['result']['reason']=='surface_work_budget'
        run.ordered.extend(deepcopy(barrier['ordered_execution']))
        run.ordered.append(dict(kind='verified_prior_AD_barrier',source=artifact(barrier_path),at_ns=time.perf_counter_ns()))
        run.ad_reproduced=True
    # The first F module import occurs only after both preceding calls and the
    # exact A/D scientific assertions above completed successfully.
    f,hf,rf=run.call('principal_after_AD','F',left,right)
    pf=run.validate(f,hf,left,right)
    assert pa==pf
    assert f['work']['witness_projection_tests']==32
    assert f['work']['witness_projection_no_yield_stops']==1
    rows.append(dict(near=128,far=480,A=ra,D=rd,F=rf,public_exact_native_witness_equal=True))
    for far in (300,384):
        left,right=counterexample(far=far)
        save(run.output/('FAMILY_'+str(far)+'_INPUT_PROOF.json'),mathematical_input_proof(128,far,left,right))
        result={};proofs={}
        for arm in ('A','D','F'):
            value,holder,raw=run.call('family_'+str(far),arm,left,right);result[arm]=raw
            if value['measurement_valid']:proofs[arm]=run.validate(value,holder,left,right)
        assert proofs['A']==proofs['F']
        assert result['F']['result']['work']['witness_projection_tests']==32
        rows.append(dict(near=128,far=far,arms=result,public_exact_native_witness_equal=True))
    left,right=counterexample(near=129,far=0)
    save(run.output/'PAIR_LIMIT_INPUT_PROOF.json',mathematical_input_proof(129,0,left,right))
    limit={}
    for arm in ('A','D','F'):
        value,holder,raw=run.call('near_129_no_far',arm,left,right)
        assert not value['measurement_valid'] and value['reason']=='surface_pair_budget'
        assert value['work']['narrow_phase_pairs']==16384
        limit[arm]=raw
    assert limit['F']['result']['work']['witness_projection_tests']==32
    return dict(status='PASS',principal_AD_reproduced_before_F=True,families=rows,
                original_pair_limit_unknown=limit)


def trigger_controls(run):
    fixture=next(row for row in run.common.fixtures() if row[0]=='tree_289_equal_nonzero')
    _,left,right=fixture;rows=[]
    for arm in ('D','F'):
        kernel=run.engine(arm)
        for completed in (94,95,96):
            evidence={}
            def check(stage,holder):
                if stage=='surface_proximity_narrow_phase_pairs' and holder['work'].counts.get('witness_projection_completed_exact')==completed:
                    evidence.update(deepcopy(holder['work'].counts));raise run.common.Stopped('projection31/32/33 boundary')
            try:run.common.measure(kernel,left,right,checkpoint=check)
            except run.common.Stopped:pass
            else:raise AssertionError('boundary not observed')
            expected=completed-63 if arm=='D' else min(completed-63,32)
            assert evidence['witness_projection_tests']==expected
            assert evidence.get('witness_projection_no_yield_stops',0)==(1 if arm=='F' and expected==32 else 0)
            rows.append(dict(arm=arm,completed_exact=completed,corresponding_D_projection=completed-63,work=evidence,returned_success=False))
    return dict(status='PASS',actual_projection_31_32_33=rows)


def late_witness_and_fresh_query(run):
    kernel=run.engine('F');common=run.common
    left=Mesh('left',[(0.,0.,0.)],[(0,0,0)])
    right=Mesh('right',[(5.,0.,0.),(-5.,10.,-10.),(11.,-2.,-10.),(3.,4.,10.)],[(0,0,0)]*16+[(1,2,3)]*256)
    truth=run.oracle.exhaustive(left,right);assert truth['distance_squared']==25
    original=kernel._nearest_pair;active={};rows=[]
    def pair(a,b,best,budget,plane_distances=None):
        candidate=original(a,b,best,budget,plane_distances)
        prepared=active['holder']['pair'][4]
        native=(next(i for i,t in enumerate(prepared[0]) if t is a),next(j for j,t in enumerate(prepared[1]) if t is b))
        key=(Q(candidate[0],candidate[1]),*native)
        if active['best'] is None or key<active['best']:
            active['updates'].append(dict(ordinal=len(active['calls'])+1,native_rows=list(native),
                disabled=budget.counts.get('witness_projection_no_yield_stops',0)==1,
                actual_projection_tests=budget.counts.get('witness_projection_tests',0),
                direction_builds=budget.counts.get('witness_projection_direction_builds',0)))
            active['best']=key
        active['calls'].append(native)
        return candidate
    kernel._nearest_pair=pair
    try:
        previous=None
        for number in (1,2):
            holder={};active=dict(holder=holder,updates=[],calls=[],best=None)
            opts={} if previous is None else dict(_prepared_pair=previous['pair'],_prepared_trees=previous['trees'])
            value=kernel.measure_surface_proximity(left,right,lambda stage:None,retain_exact_rank=True,
                retain_witness_triangles=True,_prepared_holder=holder,**opts)
            proof=common.validate(value,holder,left,right,truth,run.oracle)
            late=[row for row in active['updates'] if row['disabled']]
            assert len(late)>=3 and late[-1]['native_rows']==[0,0]
            assert all(row['actual_projection_tests']==32 and row['direction_builds']==1 for row in late)
            assert value['work']['witness_projection_tests']==32 and value['work']['witness_projection_no_yield_stops']==1
            assert value['work']['witness_projection_direction_builds']==1
            assert bool(value['work'].get('shared_trees',False)) is (number==2)
            rows.append(dict(query=number,proof=proof,work=value['work'],actual_best_updates=active['updates'],fresh_query=True))
            previous=holder
    finally:kernel._nearest_pair=original
    return dict(status='PASS',runs=rows,witness_changes_after_latch_do_not_restart_projection=True)


def retained_contract_controls(run):
    common=run.common;f=run.engine('F');d=run.engine('D');a=run.engine('A')
    constants=('MAX_FACES','MAX_TRIANGLE_PAIRS','MAX_NARROW_PHASE_PAIRS','MAX_WORK_UNITS','MAX_BITS','_MAX_SCRATCH_BITS',
               'LINEAR_PAIR_LIMIT','WITNESS_PROJECTION_AFTER_COMPLETED','WITNESS_PROJECTION_BUILD_BITS',
               'WITNESS_PROJECTION_AXIS_BITS','WITNESS_PROJECTION_SCRATCH_BITS','WITNESS_PROJECTION_FIRST_ALLOWANCE','WITNESS_PROJECTION_TEST_ALLOWANCE')
    assert all(getattr(d,key)==getattr(f,key) for key in constants)
    math=common.projection_controls(f)
    quota=common.optional_budget_controls(f)
    # Previous controls include strict equality and rational floor, 4096/8193
    # original bounds, local fallback and original RequestBudgetError propagation.
    modules={'D':{'surface_proximity':f},'A':{'surface_proximity':a}}
    stops=common.stop_and_invalid_controls(modules)
    return dict(status='PASS',projection_math_and_old_bit_fallback=math,original_optional_allowance=quota,
                original_stops_and_invalid_sources=stops,unchanged_constants={key:getattr(f,key) for key in constants})


def positive_yield_reused_counters_and_bit_fallback(run):
    common=run.common;f=run.engine('F');d=run.engine('D')
    _,left,right=next(row for row in common.fixtures() if row[0]=='tree_degenerate_oblique_pruning')
    truth=run.oracle.exhaustive(left,right);proofs={};positive={}
    for arm,kernel in (('D',d),('F',f)):
        value,holder,_=common.measure(kernel,left,right)
        proofs[arm]=common.validate(value,holder,left,right,truth,run.oracle)
        positive[arm]=value['work']
    assert proofs['D']==proofs['F']
    for key in ('narrow_phase_pairs','witness_projection_tests','witness_projection_pruned_pairs'):
        assert positive['D'][key]==positive['F'][key]
    assert positive['F']['witness_projection_tests']>32 and positive['F']['witness_projection_pruned_pairs']>0
    assert positive['F'].get('witness_projection_no_yield_stops',0)==0
    _,left,right=next(row for row in common.fixtures() if row[0]=='tree_289_equal_nonzero')
    diagnostics={'witness_projection_tests':1000,'witness_projection_pruned_pairs':9}
    actual_calls=[];original=f._WitnessProjection.prunes
    def counted(self,*args,**kwargs):
        result=original(self,*args,**kwargs);actual_calls.append(result);return result
    f._WitnessProjection.prunes=counted
    try:
        value=f.measure_surface_proximity(left,right,lambda stage:None,diagnostics=diagnostics,retain_exact_rank=True,retain_witness_triangles=True)
    finally:f._WitnessProjection.prunes=original
    assert value['measurement_valid'] and actual_calls==[False]*32
    assert diagnostics['witness_projection_tests']==1032 and diagnostics['witness_projection_pruned_pairs']==9
    assert diagnostics['witness_projection_no_yield_stop_tests']==32
    # No-yield is measured only by actual projections: a 131-bit primitive
    # direction is refused by the unchanged 128-bit local cap before any test.
    left=common.mesh('left',[common.point((0,0,0))]*17)
    right=common.mesh('right',[common.point((1.,2.**-130,0))]*17)
    truth=run.oracle.exhaustive(left,right);fallback={};proofs={}
    for arm in ('A','D','F'):
        value,holder,_=common.measure(run.engine(arm),left,right)
        proofs[arm]=common.validate(value,holder,left,right,truth,run.oracle)
        fallback[arm]=value['work']
    assert proofs['A']==proofs['D']==proofs['F']
    assert fallback['F'].get('witness_projection_tests',0)==0
    assert fallback['F'].get('witness_projection_local_limit_skips',0)>0
    assert fallback['F'].get('witness_projection_no_yield_stops',0)==0
    # Original cooperative errors must still propagate after the latch closed.
    _,left,right=next(row for row in common.fixtures() if row[0]=='tree_289_equal_nonzero')
    service=importlib.import_module(f.__package__+'.live_service');stops=[]
    for marker in (common.Stopped('synthetic cooperative abort after latch'),service.RequestBudgetError('expired','after_no_yield_latch')):
        captured={}
        def check(stage,holder):
            if stage=='surface_proximity_narrow_phase_pairs' and holder['work'].counts.get('witness_projection_completed_exact')==110:
                captured.update(deepcopy(holder['work'].counts));raise marker
        try:common.measure(f,left,right,checkpoint=check)
        except BaseException as error:assert error is marker
        else:raise AssertionError('post-latch abort/expiry returned success')
        assert captured['witness_projection_no_yield_stops']==1 and captured['witness_projection_tests']==32
        stops.append(dict(exception=type(marker).__name__,work=captured,returned_success=False,real_client_cancellation=False))
    return dict(status='PASS',positive_yield_continues=positive,reused_diagnostics=dict(work=diagnostics,actual_test_calls=len(actual_calls)),
                unchanged_bit_fallback=fallback,post_latch_original_stops=stops)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--runtime-root',type=Path,default=HERE/'private/runtime')
    parser.add_argument('--ad-only',action='store_true')
    parser.add_argument('--barrier-from',type=Path)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter_ns();cpu=time.process_time_ns()
    receipt=dict(schema='m6-030-independent-controls-v1',status='RUNNING',started_at=datetime.now(timezone.utc).isoformat(),
        source=artifact(__file__),Blender_started=False,archived_business_cases_run=0,sections={},errors=[])
    run=None
    try:
        run=SerialRun(args.output,args.runtime_root.resolve(),ad_only=args.ad_only,barrier_from=args.barrier_from)
        # This scientific assertion is a prerequisite, not an optional section.
        receipt['sections']['AD_reproduction_and_family']=reproduce_and_family(run)
        actions=[] if args.ad_only else [('trigger_31_32_33',lambda:trigger_controls(run)),
                            ('late_witness_fresh_query',lambda:late_witness_and_fresh_query(run)),
                            ('positive_yield_counter_reuse_cap_after_stop',lambda:positive_yield_reused_counters_and_bit_fallback(run)),
                            ('retained_original_contract',lambda:retained_contract_controls(run))]
        for name,action in actions:
            mark=time.perf_counter_ns()
            try:receipt['sections'][name]=dict(action(),elapsed_ns=time.perf_counter_ns()-mark)
            except BaseException as exc:
                receipt['sections'][name]=dict(status='FAIL',type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc())
                receipt['errors'].append(name)
    except BaseException as exc:
        receipt['errors'].append(dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
    receipt['ordered_execution']=[] if run is None else run.ordered
    receipt['AD_reproduced_before_F']=run is not None and run.ad_reproduced
    receipt['status']='PASS' if not receipt['errors'] and all(row['status']=='PASS' for row in receipt['sections'].values()) else 'FAIL'
    receipt['elapsed_ns']=time.perf_counter_ns()-start;receipt['cpu_ns']=time.process_time_ns()-cpu
    ref=save(args.output/'RESULT.json',receipt)
    print(json.dumps(dict(status=receipt['status'],result=ref,wall_s=receipt['elapsed_ns']/1e9),indent=2))
    raise SystemExit(0 if receipt['status']=='PASS' else 1)


if __name__=='__main__':main()
