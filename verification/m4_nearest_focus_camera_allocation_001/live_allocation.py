"""Inspect each real Blender observation and reconstruct geometry, optical contrast and dispatch decisions."""
from pathlib import Path
from hashlib import sha256
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from allocation_review import check,nearest,public_evidence,audit_schedule,prior
from live_independent import current_scene,proof,read_pair
from review_geometry import witness
from finalize_iterative import spectrum

ROOT=HERE.parents[1]
FIX=ROOT/'preflight/fixture'
SCENES=['t18','t13','t09','a12','THRESHOLD','VISIBLE','SEALED']
def sha(path):return sha256(path.read_bytes()).hexdigest()

def run(arm):
    slot=ROOT/'slots'/arm;result=prior.read(slot/'RESULT.json');end=prior.read(slot/'closed.json')
    assert end['blender_exit']==result['worker_exit']==result['model_consumers']==0
    assert end['fixture_sha256_before']==end['fixture_sha256_after']==sha(FIX/'main.blend')==sha(slot/'input.blend')
    assert end['same_before_after_capture']
    scopes=prior.read(slot/'SCOPES.json');assert scopes['restore_same_geometry_identities_display'] and [s['scenario'] for s in scopes['scenarios']]==SCENES
    native=prior.read(FIX/'CURRENT_SOURCE.json')['scenarios'];truth=prior.read(FIX/'TRUTH.json')['cases']
    sources={};geometry={};dist={};switches={}
    for name in SCENES:
        sub=slot/'scenarios'/name
        before=prior.read(sub/'before.json');after=prior.read(sub/'after.json')
        assert {k:v for k,v in before.items() if k not in ('capture_state','revision')}=={k:v for k,v in after.items() if k not in ('capture_state','revision')}
        assert before['source']=='blender' and prior.read(sub/'BRACKET.json')['same_geometry_identities_display']
        if name!=SCENES[0]:
            s=prior.read(sub/'SWITCH.json');assert s['held_native_receipt']['native_pid']==end['pid']
            assert s['held_native_receipt']['scenario']==name
            switches[name]=(s['received_ns']-s['sent_ns'])/1e6
        sources[name]=before;geometry[name]=current_scene(truth[name],native[name],before)
        dist[name]=nearest(before,truth[name]['target'],truth[name]['reference'])
    initial=prior.read(slot/'initial_capture.json');final=prior.read(slot/'post_capture.json')
    assert initial==sources['t18'] and initial['meshes']==final['meshes'] and initial['display_snapshot']==final['display_snapshot']
    expected={q['label']:q['arguments'] for q in prior.read(FIX/'REQUESTS.json')}
    rows={};directory=None;count=0
    for raw in (slot/'wire/INDEX.jsonl').read_bytes().splitlines():
        meta=json.loads(raw);tx,rx=read_pair(slot,meta);label=meta['label'];count+=1
        if tx['method']=='tools/list':directory=rx['result']['tools']
        if label not in expected:continue
        key='t18' if label.startswith('t18_') else label
        cap=sources[key];scene,data=geometry[key]
        target,ref=truth[key]['target'],truth[key]['reference']
        assert tx['params']['name']=='human_eye_scene_observe' and tx['params']['arguments']==expected[label]
        text,*images=rx['result']['content'];raw=text['text'];body=json.loads(raw)
        assert not rx['result'].get('isError') and all('"'+k+'"' not in raw for k in ('excluded_spans','vertices_world','localized_probe','seed_samples'))
        folder=slot/'cases'/label;prod=prior.read(folder/'PRODUCER.json')
        work=prior.read(folder/'WORK.json');frames=prior.read(folder/'FRAMES.json')
        assert len(frames)==len(work['raster_calls'])==prod['work']['raster_completed']<=2 and all(r['completed'] for r in work['raster_calls'])
        assert len(images)==int(expected[label]['include_image'])==len(prod['frames'])
        if images:
            args=check(slot,cap,prod,body,images[0],target,ref,data,offset=truth[key].get('translation_m',(0,0,0)),known=dist[key],batches=True)
            w=args['witness']
            if args['sample_rc'] and scene['sections']:
                assert len(proof.pixel_crossings(scene,prod['frames'][0],args['sample_rc']))==len(scene['sections'])
            record=dict(status=args['status'],optic=spectrum(args['optic']),frames=args['frames'],rays=args['rays'],public=public_evidence(body,images[0],cap))
            if label.endswith('_WARM'):
                assert not frames and prod['work']['result_cache_hit'] and args['optic']['image_sha256']==rows['t18']['optic']['image_sha256']
                record['warm_reused']=True
            else:record['schedule']=audit_schedule(prod,arm=='B')
        else:
            assert not frames and not prod['work'].get('focus_localized_probe_samples')
            w=witness(body['facts']['focus'],cap,(target,ref),dist[key])
            record=dict(status=body['status'],frames=[],rays={'extra':0,'uniform':0})
        record.update(witness=w,public_bytes=len(raw.encode('utf8')),source_triangles=sum(len(m['faces']) for m in cap['meshes']),
            RTT_ms=(meta['received_ns']-meta['sent_ns'])/1.e6,service_ms=(work['service_returned_ns']-work['service_started_ns'])/1.e6,
            stage_ms={k:v['elapsed_ns']/1.e6 for k,v in prod['stages'].items() if isinstance(v,dict) and 'elapsed_ns' in v},
            render_ms=[(s['closed_ns']-s['started_ns'])/1.e6 for s in work['raster_calls']])
        rows[label]=record
    assert list(rows)==list(expected) and len(directory)==5
    out=dict(real_Blender=1,held_pid=end['pid'],business=len(rows),exchanges=count,model=0,closed_exit=0,slot_ms=result['complete_slot_ns']/1.e6,
             completed_frames=sum(len(v['frames']) for v in rows.values()),fixture_sha256=end['fixture_sha256_after'],
             directory=directory,scene_switch_ms=switches,cases=rows)
    prior.write(HERE/(arm+'_LIVE.json'),out)
    print(arm,len(rows),out['completed_frames'],[(k,r['status'],r.get('optic',{}).get('selected')) for k,r in rows.items()])
if __name__=='__main__':run(sys.argv[1])
