"""038 original installed032 serial admission/cache controls; no worker process.

This single controller process uses tiny explicitly synthetic geometry. Source
prefix observation and controlled callbacks are not performance measurements.
"""
from __future__ import annotations
import argparse,copy,hashlib,importlib.util,json,math,sys,threading,time,traceback
from pathlib import Path
HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/admission')
BASE=Path('D:/he_m3_bvh032_private_654c1f69/.human-eye/releases/9.7.2+b32g')
PYTHON=Path('D:/he_m3_bvh032_private_654c1f69/venv/Scripts/python.exe')
SHA='0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241'
def ref(path):
    p=Path(path).resolve();b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def save(path,value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n')as f:json.dump(value,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
    return ref(p)
def load():
    entry=BASE/'admin/target_runtime_entry.py';assert ref(entry)['sha256']=='9d1c899abaaf199f4bc19e231d5232853baf7d353f3ff681080a7c20c4768cf6'
    spec=importlib.util.spec_from_file_location('_038_fixed_bootstrap',entry);m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
    proof=m.validate_binding(expected_python=sys.executable);sys.path.insert(0,proof['module_root']);identity,origins=m.verify_imported_runtime(proof)
    assert identity['source_sha256']==SHA and identity['source_kind']=='installed_distribution'and len(identity['source_files'])==143
    from human_eye_plugin import task_query,scene_cache,surface_proximity,auto_router,live_service
    return m,proof,identity,dict(task=task_query,cache=scene_cache,surface=surface_proximity,router=auto_router,service=live_service)
def mesh(identity,z=0.,faces=1,unused=False):
    return dict(object_id=identity,mark_label=identity,name=identity,vertices=[[0.,0.,z],[1.,0.,z],[0.,1.,z]]+([[9.,9.,9.]]if unused else []),
        faces=[[0,1,2]]*faces,color_rgb=[100,110,120],local_axes=[[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]],pivot_world=[0.,0.,z])
def packet(identity,items=None):
    items=items or [mesh('F'),mesh('P',1.),mesh('Q',2.)]
    instances={x['object_id']:'instance-'+x['object_id']for x in items}
    full=dict(schema_version='1.0',document_epoch='038-synthetic-document',object_instances=instances,capture_scope='complete_scene_meshes')
    scene=dict(revision='038-synthetic-revision',unit='m',coordinate_frame='world',source='blender',meshes=items,
        capture_scope='surface_nearest_candidates',host_identity={**full,'capture_scope':'surface_nearest_candidates'})
    hostsha=next(x['sha256']for x in identity['source_files']if x['path']=='human_eye_plugin/blender_host.py')
    coverage=[dict(object_id=x['object_id'],disposition='retained')for x in items]
    return dict(protocol='single-read-surface-candidates-v1',result_kind='acquisition_only_not_nearest_result',
        scope='independent_static_triangle_meshes_current_evaluated_surfaces',M3_qualification_performed=False,execution_authority=False,
        binding=dict(host_source_sha256=hostsha,unit='m',coordinate_frame='world',same_main_thread_read=True,scale_length=1.,frame=1,
            directory_sha256=hashlib.sha256(json.dumps(coverage,sort_keys=True).encode()).hexdigest(),host_identity=full),
        coverage=coverage,focal_id='F',upper_seed_id=None,witness_upper_bound_m=None,capture=scene)
def snapshot(cache):
    with cache._lock:
        return dict(keys=list(cache._measurements),entries=[dict(key=k,bytes=len(v[0]),payload_sha256=hashlib.sha256(v[0]).hexdigest())for k,v in cache._measurements.items()],
            stats={k:v for k,v in cache.stats().items()if k!='estimated_compute_ms_avoided'},
            time_derived_estimates_separate=dict(saved_ms=cache._estimated_saved_ms,compute_ms=[x[1]for x in cache._measurements.values()]))
def comparable(s):return {k:v for k,v in s.items()if k!='time_derived_estimates_separate'}
def read_key(p,cache,left,right,source='blender',rank=True,algorithm=None,parameters=None):
    if parameters is None:parameters=dict(source=source,unit='m',coordinate_frame='world',world_witness_tolerance_m=p['task'].COLLISION_TOLERANCE_M)
    if rank and algorithm is None:parameters['retain_exact_rank']=True
    algorithm=algorithm or ('task-surface-proximity-exact-world-rank-v3'if rank else'task-surface-proximity-exact-bvh-v4')
    with cache._lock:
        return p['cache']._digest(p['cache']._encode(dict(algorithm=algorithm,parameters=parameters,
            focal=cache._measurement_mesh(left),reference=cache._measurement_mesh(right))))
def normalize(p,pack):return p['router']._validated_scene(pack['capture'],_surface_nearest_capture=True,_annotate_scene=False)
class Observer:
    def __init__(self,cache):self.cache=cache;self.events=[]
    def __enter__(self):sys.setprofile(self.observe);return self
    def __exit__(self,*args):sys.setprofile(None)
    def observe(self,frame,event,arg):
        if event not in ('call','return'):return
        name=frame.f_code.co_name
        if name not in ('surface_nearest_result','_surface_pair_measurement','measure_surface_proximity','pair_measurement','_rank_surface_results'):return
        filename=frame.f_code.co_filename
        if not Path(filename).is_relative_to(BASE/'site-packages'):return
        loc=frame.f_locals;right=loc.get('right',loc.get('reference'));row=dict(event=event,function=name,source=filename,line=frame.f_code.co_firstlineno,
            candidate_id=getattr(right,'object_id',None))
        if name=='pair_measurement'and event=='return':row['cache_after_original_return']=snapshot(self.cache)
        self.events.append(row)
def nearest(p,identity,pack,cache,checkpoint=lambda stage:None):
    work={}
    with Observer(cache)as observer:
        try:
            result=p['task'].surface_nearest_result(pack,cache,checkpoint,diagnostics=work,_identity=identity)
            error=None
        except BaseException as exc:result=None;error=dict(type=type(exc).__name__,message=str(exc),diagnostic=getattr(exc,'diagnostic',None))
    return dict(result=result,error=error,work=work,source_prefix=observer.events,cache=snapshot(cache))
def pair(p,left,right,cache,**kw):
    work={};v=p['task']._surface_pair_measurement(left,right,cache,lambda s:None,source=kw.pop('source','blender'),diagnostics=work,retain_exact_rank=True,**kw)
    return v,work
def admitted(v):return [x['candidate_id']for x in v['source_prefix']if x['event']=='call'and x['function']=='_surface_pair_measurement']
def main(output):
    output.mkdir(parents=True,exist_ok=False);bootstrap,proof,identity,p=load();cases=[]
    def keep(name,value):
        reference=save(output/(name+'.json'),value);cases.append(dict(name=name,status='pass',receipt=reference))
    pack=packet(identity);scene,meshes,fingerprint=normalize(p,pack);by={x.object_id:x for x in meshes};F,P,Q=by['F'],by['P'],by['Q']
    cache=p['cache'].SpatialSceneCache();before=snapshot(cache)
    keys=[read_key(p,cache,F,x)for x in (P,Q)]
    assert len(set(keys))==2 and all(k not in cache._measurements for k in keys)and comparable(before)==comparable(snapshot(cache))
    value=nearest(p,identity,pack,cache);assert value['error']is None and admitted(value)==['P','Q']and value['work']['kernel_calls']==2
    assert value['result']['nearest_ids']==['P']and value['result']['distance_m']==1.
    assert all(w['surface_work']['work_units']>0 for w in value['work']['pairs'].values())
    keep('initial_distinct_missing_then_original_serial',dict(initial_read_only_probe=before,keys=keys,after_probe=snapshot(p['cache'].SpatialSceneCache()),execution=value,
        cache_eligible_missing_prefix=2,unconditional_semantic_window=1))
    again=nearest(p,identity,pack,cache);assert again['work']['kernel_calls']==0 and again['work']['cache_hits']==2
    keep('natural_real_pair_cache_reuse',again)
    # Duplicate keys, changed algorithm/source/order and actual resident version.
    before=snapshot(cache);same=[read_key(p,cache,F,x)for x in (P,P,Q)];assert same[0]==same[1]!=same[2]and comparable(before)==comparable(snapshot(cache))
    changed=[read_key(p,cache,F,P,source='other-source'),read_key(p,cache,P,F),read_key(p,cache,F,P,rank=False),
        read_key(p,cache,F,P,algorithm='different-version',parameters={})]
    assert len(set([same[0],*changed]))==5
    cache._bind_read_meshes(('capture',1,1),meshes);v1=read_key(p,cache,F,P)
    cache._bind_read_meshes(('capture',1,2),meshes);v2=read_key(p,cache,F,P);assert v1!=v2
    keep('key_conflicts_order_source_algorithm_resource_version',dict(duplicate_sequence=same,changed_keys=changed,resident_versions=[v1,v2],
        read_probe_preserves_state=True,duplicate_distinct_window_stops_at=1))
    # Actual LRU promotion and count eviction, using real exact-kernel payloads.
    _,extra,_=normalize(p,packet(identity,[mesh('F'),mesh('P',1.),mesh('Q',2.),mesh('R',3.)]));R=next(x for x in extra if x.object_id=='R')
    cache=p['cache'].SpatialSceneCache(max_measurements=2);pair(p,F,P,cache);pair(p,F,Q,cache);s0=snapshot(cache)
    _,hit=pair(p,F,P,cache);s1=snapshot(cache);assert hit['surface_pair_cache_hit']and s1['keys']==s0['keys'][::-1]
    pair(p,F,R,cache);s2=snapshot(cache);assert read_key(p,cache,F,Q)not in s2['keys']and len(s2['keys'])==2
    keep('real_LRU_promotion_and_item_write_eviction',dict(before=s0,promoted=s1,after_write=s2))
    cache=p['cache'].SpatialSceneCache(max_measurements=2);pair(p,F,Q,cache);pair(p,F,R,cache)
    future_q=read_key(p,cache,F,Q);before=snapshot(cache);assert future_q in before['keys']and read_key(p,cache,F,P)not in before['keys']
    run=nearest(p,identity,pack,cache);assert admitted(run)==['P','Q']and run['work']['kernel_calls']==2 and not run['work']['pairs']['Q']['surface_pair_cache_hit']
    keep('P_write_evicts_initial_future_Q_hit',dict(before=before,initial_Q_hit=True,execution=run))
    # Byte capacity policy only, explicitly labelled mocked valid values.
    value=dict(measurement_valid=True,payload='x'*400);key=read_key(p,cache,F,P,rank=False,algorithm='byte-policy-control',parameters={})
    charge=p['cache']._charge(p['cache']._encode(value),key)+64;limit=max(1024,2*charge)
    cache=p['cache'].SpatialSceneCache(max_bytes=limit,max_measurements=10);writes=[]
    for right in (P,Q,R):
        cache.pair_measurement(F,right,lambda:copy.deepcopy(value),parameters={},algorithm_version='byte-policy-control');writes.append(snapshot(cache))
    assert len(writes[1]['keys'])==2 and len(writes[2]['keys'])==2 and writes[0]['keys'][0]not in writes[2]['keys']
    assert writes[2]['stats']['accounted_bytes']<=limit
    keep('actual_byte_accounting_eviction_mock_payload',dict(payload_scope='mock valid JSON only; tests original cache policy, not geometric truth',entry_charge=charge,limit=limit,writes=writes))
    cache=p['cache'].SpatialSceneCache();unknown=[]
    for _ in range(2):
        x,h=cache.pair_measurement(F,P,lambda:dict(measurement_valid=False,reason='controlled_unknown'),algorithm_version='unknown-policy');unknown.append(dict(hit=h,state=snapshot(cache)))
    assert not any(x['hit']for x in unknown)and not cache._measurements and cache._computations==2
    def badcompute():raise RuntimeError('controlled-compute-failure')
    try:cache.pair_measurement(F,P,badcompute,algorithm_version='exception-policy')
    except RuntimeError:pass
    else:raise AssertionError('exception swallowed')
    assert not cache._measurements
    keep('unknown_and_exception_not_memoized',dict(unknown=unknown,after_exception=snapshot(cache)))
    # Actual nearest route cache-bypass and actual original4096-face rejection.
    bypass=nearest(p,identity,packet(identity,[mesh('F'),mesh('P',1.,unused=True),mesh('Q',2.)]),p['cache'].SpatialSceneCache())
    assert bypass['error']is None and bypass['work']['kernel_calls']==2 and bypass['cache']['stats']['measurement_computations']==1
    keep('actual_unreferenced_vertex_cache_bypass',bypass)
    over=nearest(p,identity,packet(identity,[mesh('F'),mesh('P',1.,faces=4096),mesh('Q',2.)]),p['cache'].SpatialSceneCache())
    assert over['error']is None and over['result']['status']=='partial'and 'P'in over['result']['unresolved']and admitted(over)==['P','Q']
    assert over['work']['pairs']['P']['surface_work']['work_units']==0
    keep('actual_original_geometry_limit_unknown_then_Q',over)
    # Real original absolute deadline with no clock replacement or renewal.
    from types import SimpleNamespace
    config=dict(schema_version='1.0',enabled=True,observe_on_prompt=False,project_root=str(BASE/'site-packages'),
        state_file=str(output/'state.json'),audit_file=str(output/'audit.jsonl'),request_budget_s=.08)
    save(output/'CONFIG.json',config);service=p['service'].LiveSpatialService(output/'CONFIG.json',host=SimpleNamespace())
    for target in ('after_surface_nearest_pair','before_Q_pair'):
        cache=p['cache'].SpatialSceneCache();stages=[];before_count=0;deadline=None
        def check(stage):
            nonlocal before_count
            stages.append(stage)
            if stage=='before_surface_nearest_pair':before_count+=1
            expire=(stage==target or target=='before_Q_pair'and stage=='before_surface_nearest_pair'and before_count==2)
            if expire:
                while service._remaining_request_budget()>0:
                    threading.Event().wait(min(.05,service._remaining_request_budget()+.02))
            service._check_request_budget(stage)
        with service._request_budget()as budget:
            deadline=budget['deadline'];run=nearest(p,identity,pack,cache,check);assert budget['deadline']==deadline
        save(output/('raw_expiry_'+target+'.json'),dict(deadline=deadline,stages=stages,execution=run))
        assert run['error']['type']=='RequestBudgetError'and admitted(run)==['P']and len(cache._measurements)==1
        keep('actual_absolute_expiry_'+target,dict(deadline_absolute=deadline,clock='original time.monotonic',deadline_renewed=False,stages=stages,execution=run,
            cache_P_committed=True,Q_source_entry_observed=False))
    class MockDeliveryFailure(RuntimeError):pass
    cache=p['cache'].SpatialSceneCache();stages=[]
    def delivery(stage):
        stages.append(stage)
        if stage=='surface_proximity_publish':raise MockDeliveryFailure('control-only terminal delivery/receive boundary failure inside P compute')
    run=nearest(p,identity,pack,cache,delivery);assert run['error']['type']=='MockDeliveryFailure'and admitted(run)==['P']and not cache._measurements
    keep('terminal_P_compute_mock_delivery_failure',dict(stages=stages,execution=run,label='synthetic callback exception, not client cancel or actual IPC'))
    # Rank-stage failure retains already committed prefix; no invented rollback.
    cache=p['cache'].SpatialSceneCache()
    def rankfail(stage):
        if stage=='surface_proximity_rank_candidate':raise MockDeliveryFailure('controlled rank-stage terminal')
    run=nearest(p,identity,pack,cache,rankfail);assert run['error']and admitted(run)==['P','Q']and len(cache._measurements)==2
    keep('rank_failure_preserves_both_committed_pairs',run)
    ties=nearest(p,identity,packet(identity,[mesh('Q',1.),mesh('F'),mesh('P',1.)]),p['cache'].SpatialSceneCache())
    assert admitted(ties)==['P','Q']and ties['result']['nearest_ids']==['P','Q']
    near=nearest(p,identity,packet(identity,[mesh('F'),mesh('P',1.),mesh('Q',math.nextafter(1.,0.))]),p['cache'].SpatialSceneCache())
    assert near['result']['nearest_ids']==['Q']
    _,dups,_=normalize(p,packet(identity,[mesh('F',faces=2),mesh('P',1.,faces=2)]));a,b=dups
    witness=p['surface'].measure_surface_proximity(a,b,lambda s:None,retain_exact_rank=True,retain_witness_triangles=True)
    assert list(witness['witness_triangle_indices'])==[0,0]and witness['distance_m']==1.
    keep('exact_rank_order_oneULP_and_canonical_native_rows',dict(ties=ties,oneULP=near,duplicate_native_faces_witness=witness))
    # Late publication refusal calls the actual original publication check.
    cache=p['cache'].SpatialSceneCache()
    with service._request_budget()as budget:
        run=nearest(p,identity,pack,cache,service._check_request_budget);assert run['error']is None
        deadline=budget['deadline']
        while service._remaining_request_budget()>0:
            threading.Event().wait(min(.05,service._remaining_request_budget()+.02))
        try:service._check_request_budget('before_stdio_write',publication=True)
        except p['service'].RequestBudgetError as exc:pub=dict(type=type(exc).__name__,diagnostic=exc.diagnostic)
        else:raise AssertionError('late publication allowed')
        assert budget['deadline']==deadline
    keep('genuine_absolute_expiry_original_publication_check',dict(execution=run,error=pub,
        scope='actual service check only; original stdio error-wire emission is lifecycle-owner scope',positive_publication_allowed=False))
    assert p['surface'].MAX_FACES==4096 and p['surface'].MAX_NARROW_PHASE_PAIRS==16384 and p['surface'].MAX_WORK_UNITS==1179648
    bootstrap.verify_imported_runtime(proof)
    result=dict(schema='m6-038-formal-serial-admission-controls-v1',status='pass',cases=cases,case_count=len(cases),
        maximum_unconditional_semantic_window=1,parallel_windows_2_and_4='not_admissible_under_no_extra_work_contract',
        reasoning='Actual terminal P failure or original absolute expiry excludes Q source entry despite initially distinct missing keys. Initial necessity is conditional on unpassed later checks.',
        installation=dict(proof=proof,source_sha256=identity['source_sha256'],source_count=len(identity['source_files']),actual_python=sys.executable,
            source_files=[ref(BASE/'site-packages/human_eye_plugin'/x)for x in ('task_query.py','scene_cache.py','surface_proximity.py','live_service.py')]),
        original_limits=dict(faces=4096,narrow_pairs=16384,work_units=1179648),source=ref(__file__),
        synthetic_geometry_only=True,product_files_changed=False,Blender_started=0,worker_processes=0,multiprocessing_calls=0,
        timing_claims=False,scan_controls='not run by admission owner; root/runtime owns directed zero-worker scan regressions')
    receipt=save(output/'RESULT.json',result);print(json.dumps(receipt))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=RAW/'attempt_001');args=parser.parse_args()
    try:main(args.output)
    except BaseException as exc:
        if args.output.exists()and not (args.output/'FAILURE.json').exists():save(args.output/'FAILURE.json',dict(type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc(),source=ref(__file__)))
        raise
