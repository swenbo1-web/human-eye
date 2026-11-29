"""Verify the two held Blender clients, their original native geometry and each public image and distance."""
from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import prior,OLD
from scope_review import examine
from scope_optics import raster,subject
from scope_certificates import verify
from live_independent import read_pair
from live_verification import verify_capture

ROOT=HERE.parents[1];FIX=ROOT/'preflight/fixture'
def read(path):
    return json.loads(path.read_bytes())
def sha(path):
    return sha256(path.read_bytes()).hexdigest()

def full_capture(cap,obj):
    verify_capture(cap,obj)
    items={m['name']:m for m in obj['objects']}
    display={v['host_id']:v for v in cap['display_snapshot']['objects']}
    assert len(items)==len(display)==len(cap['meshes'])
    assert cap['unit']=='m' and cap['display_snapshot']['view_layer']['name']==obj['view_layer']
    for m in cap['meshes']:
        native=items[m['name']];seen=display[m['object_id']]
        assert seen['visible_get']==native['visible'] and cap['host_identity']['object_instances'][m['object_id']]==seen['instance_id']
        assert m['faces']==native['evaluated']['triangles']
        assert np.array_equal(m['vertices'],native['evaluated']['vertices_world'])
    return dict(objects=len(items),vertices=sum(len(m['vertices']) for m in cap['meshes']),faces=sum(len(m['faces']) for m in cap['meshes']),
                visible_faces=sum(len(m['faces']) for m in cap['meshes'] if display[m['object_id']]['visible_get']))

def movement(before,after,truth):
    geo=read(FIX/'TASK_GEOMETRY.json')
    merged={}
    for k,cap in [('e14',before),('MOVED_IN',after)]:
        obj={m['name']:m for m in cap['meshes']}
        merged[k]={v['historical_ordinal']:obj[n] for n,v in geo[k]['source_objects'].items() if v['historical_ordinal'] is not None}
    src,dst=merged.values()
    assert set(src)==set(dst)==set(range(24))
    t0=np.asarray(dst[0]['vertices'][0])-src[0]['vertices'][0]
    trans=np.array(truth['MOVED_IN']['dense_move_translation_m']);max_dev=0.
    for i in src:
        assert src[i]['faces']==dst[i]['faces']
        diff=np.asarray(dst[i]['vertices'])-np.asarray(src[i]['vertices'])
        err=float(np.max(np.abs(diff-t0-(trans if i>=4 else 0.))))
        assert err<1e-5,(i,err)
        max_dev=max(err,max_dev)
    return dict(moved_objects=20,moved_triangles=sum(len(src[i]['faces']) for i in range(4,24)),
                moved_vertices=sum(len(src[i]['vertices']) for i in range(4,24)),
                relative_body_translation_m=trans.tolist(),max_translation_error_m=max_dev)

def calibrated_counts(cap,tgt,row):
    from human_eye_plugin.source_region import prepare_region
    views=[('REFERENCE_'+str(i),p['target_to_eye_unit']) for i,p in enumerate(prior.proposed_poses('q62'))]
    prepared=prepare_region(cap,{'region':{'object':{'name':tgt},'source_triangle_indices':[row]}},_camera_directions=views)
    oi=subject(cap,tgt);answer={}
    for v in prepared.cameras['views']:
        owner,face,dep,_=raster(cap,v)
        target=(owner==oi)&(face==row)
        answer[v['name']]=int(target.sum())
    return answer

def run(arm):
    slot=ROOT/'slots'/arm;rec=read(slot/'RESULT.json');cls=read(slot/'closed.json')
    assert cls['blender_exit']==rec['worker_exit']==rec['model_consumers']==0
    assert cls['same_before_after_capture'] and cls['fixture_sha256_before']==cls['fixture_sha256_after']==sha(FIX/'main.blend')==sha(slot/'input.blend')
    native=read(FIX/'CURRENT_SOURCE.json')['scenarios'];truth=read(FIX/'TRUTH.json')['cases']
    scenarios=[s['scenario'] for s in read(slot/'SCOPES.json')['scenarios']]
    assert set(scenarios)==set(native)==set(truth)
    sources={};checks={}
    for i,key in enumerate(scenarios):
        sub=slot/'scenarios'/key;b=read(sub/'before.json');a=read(sub/'after.json')
        assert b['source']=='blender' and read(sub/'BRACKET.json')['same_geometry_identities_display']
        assert {k:v for k,v in b.items() if k not in ('capture_state','revision')}=={k:v for k,v in a.items() if k not in ('capture_state','revision')}
        if i:
            ticket=read(sub/'SWITCH.json')['held_native_receipt'];assert ticket['native_pid']==cls['pid'] and ticket['scenario']==key
        checks[key]=full_capture(b,native[key]);sources[key]=b
    start=read(slot/'initial_capture.json');end=read(slot/'post_capture.json')
    assert start==sources[scenarios[0]] and start['meshes']==end['meshes'] and start['display_snapshot']==end['display_snapshot']
    delta=movement(sources['e14'],sources['MOVED_IN'],truth)
    reference_views={}
    expected={i['label']:i['arguments'] for i in read(FIX/'REQUESTS.json')};rows={};catalog=None;total=0
    for line in (slot/'wire/INDEX.jsonl').read_bytes().splitlines():
        meta=json.loads(line);tx,rx=read_pair(slot,meta);label=meta['label'];total+=1
        if tx['method']=='tools/list':catalog=sha256(prior.g.canonical(rx['result']['tools'])).hexdigest()
        if label not in expected:continue
        key=label.removesuffix('_WARM').removesuffix('_NO_IMAGE');cap=sources[key]
        assert tx['params']=={'name':'human_eye_scene_observe','arguments':expected[label]}
        assert not rx['result'].get('isError');blocks=rx['result']['content'];body=json.loads(blocks[0]['text'])
        data=dict(id=label,capture=cap,arguments=expected[label])
        area=slot/'cases'/label;work=read(area/'WORK.json');p=read(area/'PRODUCER.json');frames=read(area/'FRAMES.json')
        assert len(frames)==len(work['raster_calls'])==p['work']['raster_completed']<=2 and all(r['completed'] for r in work['raster_calls'])
        row=examine(data,p,body,blocks)
        if label.endswith('_WARM'):
            assert p['work']['result_cache_hit'] and 'focus_view_direction_selection' not in p['stages']
            original=read(slot/'cases'/key/'PRODUCER.json')
            assert all(p.get(k)==original.get(k) for k in ('focus_proposal_geometry','frames','constructed_frames','binding','facts'))
            scope=verify(cap,original)
            assert scope==rows[key]['proposal_scope']
            if scope is not None:row['verified_retained_cold_scope']=True
        else:
            scope=verify(cap,p)
        row.update(proposal_scope=scope,RTT_ms=(meta['received_ns']-meta['sent_ns'])/1e6,
                   service_ms=(work['service_returned_ns']-work['service_started_ns'])/1e6,public_bytes=len(blocks[0]['text'].encode()))
        if label.endswith('_WARM'):
            assert not frames and p['work']['result_cache_hit'] and rows[key]['optic']['image_sha']==row['optic']['image_sha']
        if arm=='B' and key==label and key in ('e13','e14','MOVED_IN','NEAR_CLEAR','FAR_BLOCKER','SELF_OCCLUSION','OVER_DENSE','THRESHOLD'):
            reference_views[key]=calibrated_counts(cap,truth[key]['target'],p['facts']['focus']['primary_source_triangle_index'])
        rows[label]=row
    assert list(rows)==list(expected) and catalog is not None
    out=dict(arm=arm,pid=cls['pid'],closed=0,scenarios=checks,movement=delta,calibrated=reference_views,cases=rows,business=len(rows),
             tools_sha=catalog,exchanges=total,rasters=sum(r['rendered'] for r in rows.values()),slot_ms=rec['complete_slot_ns']/1e6,
             fixture_sha=cls['fixture_sha256_after'],raster_budget=2,localized_budget=64,models=0)
    dest=HERE/(arm+'_LIVE.json')
    if dest.is_file():
        assert read(dest)==out,'independent recheck disagrees with original closed-slot record'
    else:
        prior.write(dest,out)
    print(arm,[(k,v['status'],v.get('optic',{}).get('selected')) for k,v in rows.items()],flush=True)
if __name__=='__main__':
    sys.path.insert(0,str((OLD/'install/candidate-site').resolve(strict=True)))
    run(sys.argv[1])
