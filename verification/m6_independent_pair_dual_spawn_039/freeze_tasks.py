"""039 immutable offline invocation manifests, historical mapping and merge truth.

Preparing/loading this archive imports no product or candidate and runs no
geometry kernel. The original call options and complete result commitments
come from the same 038 A cold invocation and its independently equal S1.
"""
from __future__ import annotations
from copy import deepcopy
from fractions import Fraction as Q
import hashlib
import json
from pathlib import Path
import struct
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
RAW=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/freeze')
OLD=Path('D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN')
NATIVE=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND')
SOURCE='0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241'
CONTRACT='bc1cc22dadd56912c97ae39f6621f7ca0e98e49d'

def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf8')

def sha(value):return hashlib.sha256(value).hexdigest()
def read(path):return json.loads(Path(path).read_bytes())
def artifact(path):
    p=Path(path).resolve(strict=True);data=p.read_bytes()
    return {'path':str(p),'bytes':len(data),'sha256':sha(data)}
def checked(ref):
    actual=artifact(ref['path']);assert all(actual[k]==ref[k]for k in('bytes','sha256')),ref['path']
    return Path(actual['path'])
def save(path,value):
    path=Path(path).resolve();assert path.is_relative_to(RAW.resolve())
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb')as out:out.write(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n')
    return artifact(path)
def packed(rows,fmt):return b''.join(struct.pack(fmt,*row)for row in rows)
def square(key):
    assert isinstance(key,(tuple,list))and len(key)==3
    n,d,e=key
    assert type(n)is int and type(d)is int and type(e)is int and n>=0 and d>0
    return Q(n,d)*(Q(2)**e)

def _lpt(tasks,count):
    loads=[0]*count;assignment={};work={str(i):[]for i in range(count)}
    for task in sorted(tasks,key=lambda t:(-t['historical_compute_wall_ns'],t['task_id'])):
        worker=min(range(count),key=lambda w:(loads[w],w))
        assignment[task['task_id']]=worker;loads[worker]+=task['historical_compute_wall_ns']
    for task in tasks:work[str(assignment[task['task_id']])].append(task['task_id'])
    return {'worker_count':count,'rule':'descending 038 original A compute_wall_ns; task_id ties; lighter worker then lower worker index; each worker restores original ordinal order',
        'workers':work,'task_to_worker':assignment,'estimated_worker_kernel_load_ns':loads,
        'merge_order':[t['task_id']for t in tasks],'first_S2_already_observed':False}

def freeze_bundle(name,capture_manifest):
    expected_count=47 if name=='D48'else 10
    phase=capture_manifest['cases'][name]['phases']['cold']
    packet=read(checked(phase['packet']))
    native=read(checked(phase['actual_source_snapshot']))
    by_id={r['object_id']:r for r in packet['capture']['meshes']}
    by_name={r['name']:r for r in native['objects']}
    assert packet['protocol']=='single-read-surface-candidates-v1'
    assert all(r['name']in by_name for r in by_id.values())
    for row in by_id.values():
        original=by_name[row['name']]['evaluated']
        assert packed(row['vertices'],'<3d')==packed(original['vertices_world_m'],'<3d')
        assert row['faces']==original['triangles']
    folder=OLD/'slots'/name/'recovery_01'
    a_ref=artifact(folder/'A/cold/RUN.json');s_ref=artifact(folder/'S1/cold/RUN.json')
    a,s=read(a_ref['path']),read(s_ref['path'])
    assert a['phase']==s['phase']=='cold' and a['error']is None and a['public']['status']=='complete'
    assert len(a['work'])==len(a['pair_cache_prefix'])==expected_count
    events=[e for e in s['worker']['events']if e['event']=='pair']
    assert len(events)==expected_count and s['worker']['counts']['accepted']==expected_count
    assert [r['right']for r in a['work']]==sorted(r['right']for r in a['work'])
    assert {r['right']for r in a['work']}=={r['object_id']for r in packet['coverage']if r['disposition']=='retained'}-{packet['focal_id']}
    tasks=[]
    for ordinal,(call,prefix,event)in enumerate(zip(a['work'],a['pair_cache_prefix'],events),1):
        left,right=by_id[call['left']],by_id[call['right']]
        assert call['left']==packet['focal_id']
        assert call['result_valid']and not call['pair_cache_bypass']and call['work']['surface_pair_count']==1
        assert not call['work']['surface_pair_cache_hit']and call['work']['surface_work']['narrow_phase_pairs']>0
        assert not prefix['hit']and not prefix['was_cached']and prefix['error']is None and not prefix['evictions']
        assert (prefix['left'],prefix['right'],prefix['key'])==(call['left'],call['right'],call['key'])
        assert event['binding']['ordinal']==ordinal and event['binding']['pair_cache_key']==call['key']
        assert event['finished']['status']=='ok'and event['terminal']=='accepted'
        assert prefix['retained_payload_sha256']==event['finished']['result_sha256']
        parts=[packed(left['vertices'],'<3d'),packed(left['faces'],'<3q'),packed(right['vertices'],'<3d'),packed(right['faces'],'<3q')]
        geometry_hash=sha(b''.join(parts));assert geometry_hash==event['binding']['geometry_sha256']
        task_id=f'{name}_{ordinal:04d}'
        task={'task_id':task_id,'ordinal':ordinal,'original_query_invocation':a['request'],
            'original_call_instance':{'request':a['request'],'ordinal':ordinal,'left':call['left'],'right':call['right']},
            'left':{'vertices':left['vertices'],'faces':left['faces']},
            'right':{'vertices':right['vertices'],'faces':right['faces']},
            'left_id':call['left'],'right_id':call['right'],'left_name':left['name'],'right_name':right['name'],
            'geometry_sha256':geometry_hash,'array_directory':[
                {'shape':[len(rows),3],'dtype':dtype,'bytes':len(part)}
                for rows,dtype,part in zip((left['vertices'],left['faces'],right['vertices'],right['faces']),('<f8','<i8','<f8','<i8'),parts)],
            'options':{'retain_exact_rank':True},'result_sha256':prefix['retained_payload_sha256'],
            'result_encoding':'json ensure_ascii=False sort_keys=True compact UTF8 allow_nan=False; original complete result including work',
            'expected_work':call['work']['surface_work'],'expected_exact_sq_key':call['exact_rank_key'],
            'expected_distance_sq':str(square(call['exact_rank_key'])),'expected_distance_m':call['distance_m'],
            'measurement_valid':True,'unknown_reason':call['unknown_reason'],
            'historical_compute_wall_ns':call['compute_wall_ns'],
            'historical_original_cache_key':call['key'],
            'source_binding':{'product_source_sha256':SOURCE,'capture_packet_file_sha256':phase['packet']['sha256'],
                'native_snapshot_file_sha256':phase['actual_source_snapshot']['sha256'],
                'generation':phase['binding_generation'],'scene_revision':packet['capture']['revision'],
                'old_A_result':a_ref,'old_S1_result':s_ref},
            'canonical_native_rows':None,
            'canonical_evidence_limit':'original option does not publish native rows; complete result hash fixes original points/direction and exact rank; native rows separately proved/observed outside performance only'}
        task['task_binding_sha256']=sha(encode({k:v for k,v in task.items()if k not in('left','right')}))
        tasks.append(task)
    if name=='D48':
        truth_ref=artifact(NATIVE/'oracle/d48_actual_cold/RESULT.json');truth=read(truth_ref['path'])
        winner='Peer_000';canonical=truth['winner_fraction_oracle']['canonical_native_triangle_rows']
        for task in tasks:
            if task['right_name']==winner:
                assert Q(task['expected_distance_sq'])==Q(truth['winner_fraction_oracle']['distance_squared'])
                task['canonical_native_rows']=canonical
    else:
        truth_ref=artifact(OLD/'archive/ASSEMBLY_TRUTH.json');truth=read(truth_ref['path'])
        independent={r['name']:r for r in truth['retained_pair_truth']}
        for task in tasks:
            assert Q(task['expected_distance_sq'])==Q(independent[task['right_name']]['distance_squared'])
            task['canonical_native_rows']=independent[task['right_name']]['canonical_native_rows']
    groups={}
    for task in tasks:groups.setdefault(Q(task['expected_distance_sq']),[]).append(task['right_id'])
    ordered=[sorted(groups[value])for value in sorted(groups)]
    assert ordered[0]==[o['id']for o in a['public']['nearest_objects']]
    assert a['public']['coverage']['distance_valid']==expected_count
    # Include canonical evidence in the final per-task identity as well.
    for task in tasks:task['task_binding_sha256']=sha(encode({k:v for k,v in task.items()if k not in('left','right','task_binding_sha256')}))
    result={'schema':'m6-039-frozen-independent-call-bundle-v1','name':name,
        'role':'primary_D48'if name=='D48'else'conditional_short_negative_control_only_after_D48_screen_pass',
        'offline_independent_pre_authorization':True,'product_order_admission_claimed':False,
        'source_sha256':SOURCE,'product_git':'6c93f2375d1073b33e721a168f1fcf610ac6dbdc',
        'tasks':tasks,'S1':_lpt(tasks,1),'S2':_lpt(tasks,2),
        'merge_order':[t['task_id']for t in tasks],
        'merge_expected':{'ordered_object_id_groups':ordered,'nearest_ids':ordered[0],
            'distance_sq':str(min(groups)),'distance_m':a['public']['distance_m'],
            'coverage':a['public']['coverage'],'unresolved':a['public']['unresolved'],
            'original_public':a['public'],'query_binding':packet['binding'],
            'excluded_rows':[r for r in packet['coverage']if r['disposition']=='excluded_strict_bound']},
        'archive_sources':{'capture_manifest':artifact(OLD/'capture/INPUTS.json'),'capture':phase['packet'],
            'native':phase['actual_source_snapshot'],'original_A':a_ref,'original_S1':s_ref,'independent_truth':truth_ref},
        'call_count':expected_count,'source':artifact(__file__),
        'no_cache_or_unknown_or_excluded_tasks':True,'source_scene_geometry_modified':False,
        'historical_duration_sum_ns':sum(t['historical_compute_wall_ns']for t in tasks),
        'future_deadline_contract':{'result_limit_s_from_t0':30,'cleanup_limit_s':5,'all_resources_limit_s_from_t0':35},
        'mapping_reassignment_after_S2_forbidden':True}
    return save(RAW/(name+'.json'),result)

def freeze_all():
    start,cpu=time.perf_counter(),time.process_time()
    RAW.mkdir(parents=True,exist_ok=True)
    capture=read(OLD/'capture/INPUTS.json')
    assert capture['status']=='pass'
    bundles={name:freeze_bundle(name,capture)for name in('D48','Assembly')}
    absence=save(RAW/'SECOND_ASSET.json',{
        'status':'no_eligible_second_asset','frozen_before_first_S2':True,
        'rule':'existing different family, fixed focal, successful original032 serial trajectory and >=4 necessary precision misses plus credible complete-window20percent space',
        'checked_existing_archive_index':artifact(OLD/'archive/INDEX.json'),
        'checked_existing_archive_review':artifact(ROOT/'verification/m6_nearest_windows_spawn_038/archive_review.md'),
        'successful_serial_evidence':artifact(ROOT/'verification/m6_nearest_windows_spawn_038/RESULTS.json'),
        'Assembly':'valid different family with10actual precision misses, but fixed as short negative control; historical A full255834000ns, sumkernels240420200ns; S1 observedready417727300ns/import328798900ns already exceeds20percent target204667200ns; no demonstrated heavy net space',
        'other_existing_sources':{'D192':'same D48 comb family','G60':'same family and paired request',
            'rotated037':'single paired task, not original global request','Yanyite':'region measurement, different semantics',
            'old_T04':'only four sparse cold kernels, no credible heavy complete-window space',
            'all_overlap':'six single-triangle light meshes','dense_panel':'up to3retained candidates in existing archive scan',
            'dense_micro':'no fixed-focal successful original032 global serial trajectory qualified in existing evidence',
            'assembly28':'existing native non-triangle polygons violate fixed032 acquisition domain'},
        'new_assets_or_queries_or_calibration_or_candidate_timings':0,'no_replacement_after_S2':True})
    return save(RAW/'INPUTS.json',{'schema':'m6-039-frozen-task-index-v1','status':'pass','contract_git':CONTRACT,
        'bundles':bundles,'second_asset_gate':absence,'source':artifact(__file__),
        'freeze_wall_s':time.perf_counter()-start,'freeze_CPU_s':time.process_time()-cpu,
        'Blender':0,'kernel_calls':0,'candidate_timings':0})

def load_bundle(name='D48',verify=True):
    index=read(RAW/'INPUTS.json');assert index['status']=='pass'
    path=checked(index['bundles'][name])if verify else Path(index['bundles'][name]['path'])
    bundle=read(path)
    if verify:
        for ref in bundle['archive_sources'].values():checked(ref)
    return bundle

def validate_result(task,result):
    assert sha(encode(result))==task['result_sha256'],('original_complete_result_hash',task['task_id'])
    assert result.get('measurement_valid')is True
    assert result['work']==task['expected_work']
    assert list(result['_exact_distance_sq'])==task['expected_exact_sq_key']
    assert struct.pack('<d',result['distance_m'])==struct.pack('<d',task['expected_distance_m'])
    return True

def merge_results(bundle,rows):
    """Validate once per invocation, then merge in the original frozen order."""
    if isinstance(rows,list):
        assert len(rows)==len({r['task_id']for r in rows})
        rows={r['task_id']:r['result']for r in rows}
    assert set(rows)==set(bundle['merge_order'])
    for task in bundle['tasks']:validate_result(task,rows[task['task_id']])
    return {'status':'complete','frozen_bundle_name':bundle['name'],'invocation_count':len(rows),
        'merge_order':bundle['merge_order'],'ordered_object_id_groups':bundle['merge_expected']['ordered_object_id_groups'],
        'nearest_ids':bundle['merge_expected']['nearest_ids'],'distance_sq':bundle['merge_expected']['distance_sq'],
        'distance_m':bundle['merge_expected']['distance_m'],'coverage':bundle['merge_expected']['coverage'],
        'unresolved':bundle['merge_expected']['unresolved'],'source_sha256':bundle['source_sha256'],
        'offline_independent_pre_authorization':True,'product_cache_writes':0}

if __name__=='__main__':print(json.dumps(freeze_all(),ensure_ascii=False))
