"""038 directed original032 scan regression; single process, no workers."""
from __future__ import annotations
import argparse,copy,hashlib,importlib.util,itertools,json,sys,threading,traceback
from pathlib import Path
from types import SimpleNamespace
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_038_admission_helpers',HERE/'admission_controls.py')
h=importlib.util.module_from_spec(spec);sys.modules[spec.name]=h;spec.loader.exec_module(h)
RAW=h.RAW/'scan/attempt_001'
def capture(identity,p,items=None,revision=1,threshold=10.):
    from human_eye_plugin.blender_host import _acquisition_lower
    items=items or [h.mesh('F'),h.mesh('P',1.),h.mesh('Q',2.)]
    value=h.packet(identity,items);scene=value['capture'];scene['capture_scope']='surface_scan_candidates'
    scene['host_identity']['capture_scope']='surface_scan_candidates'
    scene['capture_state']=dict(instance_id='038-control-connection',epoch=1,revision=revision,selection_key='038-scan-all')
    scene['revision']='038-control-revision-'+str(revision)
    coverage=[]
    for mesh in items:
        bounds=[[min(x[k]for x in mesh['vertices'])for k in range(3)],[max(x[k]for x in mesh['vertices'])for k in range(3)]]
        coverage.append(dict(object_id=mesh['object_id'],name=mesh['name'],source_status='supported',source_mode='evaluated_static',bounds_status='enclosed',bounds_world_m=bounds,reason=None))
    by={x['object_id']:x for x in coverage};pairs=[]
    for a,b in itertools.combinations(sorted(by),2):
        lower=_acquisition_lower(by[a]['bounds_world_m'],by[b]['bounds_world_m'])
        pairs.append(dict(object_ids=[a,b],lower_bound_m=lower,disposition='excluded_strict_bound'if lower>threshold else'retained'))
    binding=value['binding'];binding['directory_sha256']=hashlib.sha256(p['scan']._encoded(coverage)).hexdigest()
    return dict(protocol='single-read-surface-scan-v1',result_kind='acquisition_only_not_surface_scan_result',
        scope='independent_static_triangle_meshes_current_evaluated_surfaces',M3_qualification_performed=False,execution_authority=False,
        threshold_m=threshold,coverage=coverage,binding=binding,pairs=pairs,scope_issues=[],capture=scene)
def progress_snapshot(progress):
    return dict(binding=progress.get('binding'),measured=[dict(ids=list(k),summary=v)for k,v in progress.get('measured',{}).items()],
        unknown=[dict(ids=list(k),reason=v)for k,v in progress.get('unknown',{}).items()],last_dispositions=progress.get('last_dispositions'))
def run(p,identity,context,packet,max_new_pairs=512,delivery=512*1024,checkpoint=lambda s:None):
    from human_eye_plugin.read_context import query_key
    context.activate(packet['capture'],'surface_scan',dict(threshold_m=packet['threshold_m']))
    key=query_key(dict(mode='surface_scan',threshold_m=packet['threshold_m']));progress=context.surface_scan_progress(key);work={}
    def normalized():return context.normalized(lambda:p['router']._validated_scene(packet['capture'],_surface_scan_capture=True,_annotate_scene=False))
    with h.Observer(context.scene_cache)as observer:
        try:
            result,hit=context.result(key,lambda:p['scan'].surface_scan_result(packet,context.scene_cache,checkpoint,diagnostics=work,
                _normalize=normalized,_identity=identity,_progress=progress,max_new_pairs=max_new_pairs,max_delivery_bytes=delivery),cache_partial=False)
            error=None
        except BaseException as exc:result=None;hit=False;error=dict(type=type(exc).__name__,message=str(exc),diagnostic=getattr(exc,'diagnostic',None))
    return dict(result=result,error=error,result_cache_hit=hit,work=work,source_prefix=observer.events,progress=progress_snapshot(progress),
        cache=h.snapshot(context.scene_cache),worker_paths=0)
def main(output):
    output.mkdir(parents=True,exist_ok=False);bootstrap,proof,identity,p=h.load()
    from human_eye_plugin import surface_scan,read_context
    p['scan']=surface_scan;cases=[]
    def keep(name,value):cases.append(dict(name=name,status='pass',receipt=h.save(output/(name+'.json'),value)))
    pack=capture(identity,p);context=read_context.ReadContext();rows=[]
    for i in range(3):
        v=run(p,identity,context,pack,max_new_pairs=1);assert not v['error']and v['work']['kernel_calls']==1
        assert v['work']['continuation_hits']==i and v['result']['coverage']['measured_match']==i+1
        assert v['result']['coverage']['deferred']==2-i and v['result']['status']==('complete'if i==2 else'partial')
        rows.append(v)
    warm=run(p,identity,context,pack,max_new_pairs=1);assert warm['result_cache_hit']and not warm['source_prefix']and warm['work']=={}
    keep('original_new_pair_quota_and_same_capture_progress',dict(sequence=rows,natural_complete_result_cache=warm,
        scope='original ReadContext+surface_scan_result on explicit control-only native-order triangle packet, not a Blender capture'))
    # This full-packet control has no per-resource SceneDeltaDecoder dependency
    # proof: the actual fallback read-version keys conservatively change all3.
    edited=capture(identity,p,[h.mesh('F'),h.mesh('P',.5),h.mesh('Q',2.)],revision=2)
    value=run(p,identity,context,edited);h.save(output/'raw_edit.json',value)
    assert not value['error']and not value['result_cache_hit']and value['work']['kernel_calls']==3 and value['work']['cache_hits']==0
    assert value['work']['continuation_hits']==0 and value['result']['status']=='complete'
    keep('changed_capture_without_dependency_proof_conservatively_recomputes_all',dict(execution=value,forced_cache_clear=False,
        scope='actual fallback version binding; this packet provides no per-resource dependency proof, so unchanged-pair reuse is not inferred'))
    # Original source admission over4096faces returns unknown, not deferred; on
    # later quota0 that established unknown reason remains unknown.
    over=capture(identity,p,[h.mesh('F'),h.mesh('P',1.,faces=4096),h.mesh('Q',2.)]);ctx=read_context.ReadContext()
    first=run(p,identity,ctx,over);assert not first['error']and first['result']['status']=='partial'
    assert first['result']['coverage']['unknown']==2 and first['result']['coverage']['measured_match']==1
    second=run(p,identity,ctx,over,max_new_pairs=0);assert not second['error']and second['result']['coverage']['unknown']==2 and second['result']['coverage']['deferred']==0
    assert second['work']['kernel_calls']==0 and second['work']['continuation_hits']==1
    keep('original_geometry_unknown_persists_not_false_deferred_or_complete',dict(first=first,quota_zero_retry=second))
    # Fresh quota0 is deferred rather than an invented measurement or unknown.
    zero=run(p,identity,read_context.ReadContext(),pack,max_new_pairs=0)
    assert zero['result']['status']=='partial'and zero['result']['coverage']['deferred']==3 and zero['work']['kernel_calls']==0
    assert zero['cache']['stats']['measurement_computations']==0 and not zero['cache']['entries']
    keep('zero_original_new_pair_budget_defers_all_without_cache_write',zero)
    # Original delivery budget truncates facts; larger later budget continues
    # exact summaries without solving the pairs again.
    ctx=read_context.ReadContext();complete=run(p,identity,ctx,pack);full=complete['result'];minimum=copy.deepcopy(full);minimum['matches']=[]
    cap=(len(surface_scan._encoded(full))+len(surface_scan._encoded(minimum)))//2
    ctx=read_context.ReadContext();limited=run(p,identity,ctx,pack,delivery=cap)
    assert not limited['error']and limited['result']['status']=='partial'and limited['result']['delivery']['complete']is False
    assert limited['result']['delivery']['delivered_matches']<limited['result']['delivery']['matches_total']
    resumed=run(p,identity,ctx,pack);assert resumed['result']['status']=='complete'and resumed['work']['kernel_calls']==0 and resumed['work']['continuation_hits']==3
    keep('original_delivery_budget_partial_then_summary_continuation',dict(cap=cap,limited=limited,resumed=resumed))
    # Genuine same absolute budget expires before the second pair, retaining
    # only the first legally committed scan summary and pair cache entry.
    config=dict(schema_version='1.0',enabled=True,observe_on_prompt=False,project_root=str(h.BASE/'site-packages'),state_file=str(output/'state.json'),
        audit_file=str(output/'audit.jsonl'),request_budget_s=.08)
    h.save(output/'CONFIG.json',config);service=p['service'].LiveSpatialService(output/'CONFIG.json',host=SimpleNamespace());count=0;stages=[];ctx=read_context.ReadContext()
    def check(stage):
        nonlocal count
        stages.append(stage)
        if stage=='surface_scan_pair':
            count+=1
            if count==2:
                while service._remaining_request_budget()>0:threading.Event().wait(min(.05,service._remaining_request_budget()+.02))
        service._check_request_budget(stage)
    with service._request_budget()as budget:
        absolute=budget['deadline'];expired=run(p,identity,ctx,pack,checkpoint=check);assert budget['deadline']==absolute
    assert expired['error']['type']=='RequestBudgetError'and len(expired['progress']['measured'])==1 and len(expired['cache']['entries'])==1
    assert len([x for x in expired['source_prefix']if x['event']=='call'and x['function']=='measure_surface_proximity'])==1
    keep('genuine_absolute_scan_expiry_retains_only_committed_progress',dict(deadline=absolute,clock='original time.monotonic',stages=stages,execution=expired,renewed=False))
    bootstrap.verify_imported_runtime(proof)
    result=dict(schema='m6-038-original-scan-directed-controls-v1',status='pass',cases=cases,case_count=len(cases),
        installed_source_sha256=identity['source_sha256'],source_count=len(identity['source_files']),source=h.ref(__file__),helper=h.ref(HERE/'admission_controls.py'),
        scan_source=h.ref(surface_scan.__file__),context_source=h.ref(read_context.__file__),original_sourceguard=proof,
        synthetic_packet_only=True,worker_paths=0,worker_processes=0,multiprocessing_calls=0,Blender_started=0,scan_performance_runs=0,
        scope='fixed installed original reducer/ReadContext and actual kernel; no native host or new scan mechanism')
    print(json.dumps(h.save(output/'RESULT.json',result)))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--output',type=Path,default=RAW);args=a.parse_args()
    try:main(args.output)
    except BaseException as exc:
        if args.output.exists()and not (args.output/'FAILURE.json').exists():h.save(args.output/'FAILURE.json',dict(type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc(),source=h.ref(__file__)))
        raise
