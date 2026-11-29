"""Reconstruct live captures from the native wire and validate public discoveries, focus requests and actual returned original images."""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from chain_inputs import prior
from scope_optics import check_frame
def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):return json.loads(path.read_bytes())
def native_capture(value,cache):
    if value.get('schema')=='human-eye-scene-delta-v1':
        for m in value['resources']:cache[m['id'],m['revision']]=m
        current=value['capture'];meshes=[]
        for m in current['meshes']:
            ref=m['_scene_resource']
            assert ref['id'] in value['live_resources']
            local=cache[ref['id'],ref['revision']];mat=ref['matrix'];scale=ref['scale']
            vertices=[[(r[0]*v[0]+r[1]*v[1]+r[2]*v[2]+r[3])*scale for r in mat[:3]] for v in local['vertices_local']]
            meshes.append({**{k:v for k,v in m.items() if k!='_scene_resource'},'faces':local['faces'],'edges':local['edges'],'vertices':vertices})
        return {**current,'meshes':meshes}
    if value.get('schema')=='human-eye-directory-v1' or 'meshes' in value:return value
    return native_capture(value['capture'],cache)
def check_ref(path,spec):
    assert path.resolve()==Path(spec['path']).resolve()
    data=path.read_bytes()
    assert len(data)==spec['bytes'] and sha(data)==spec['sha256']
    return json.loads(data)
def verify(arm):
    root=ROOT/'slots_recovery'/arm
    closed=read(root/'HOST_CLOSED.json');exit=read(root/'HOST_EXIT.json');public=read(root/'WIRE_INDEX.json')
    assert closed['raw_host_geometry_unchanged'] and closed['asset_before']==closed['asset_after'] and closed['failure'] is None
    assert exit['returncode']==0 and exit['pid']==closed['pid']==read(root/'HOST_READY.json')['pid']
    assert len(public)==25 and len(closed['events'])==closed['counts']['read']==21
    for label in ('ordinary','probed'):
        ex=read(root/label/'CLOSED.json')
        assert ex['closed_from_public_eof'] and ex['process_exit']==ex['trailing_bytes']==0
    snapshots={};cache={}
    for i,e in enumerate(closed['events'],1):
        dest=root/'host_wire'/f'{i:03d}';tx=check_ref(dest/'TX.bin',e['tx']);rx=check_ref(dest/'RX.bin',e['rx'])
        assert tx['type']=='execute_code' and rx['status']=='success'
        payload=rx['result']['result'];prefix='HUMAN_EYE_BLENDER_MCP:'
        assert payload.startswith(prefix);out=json.loads(payload[len(prefix):])
        assert out['id']==e['command_id'];snapshots[i]=native_capture(out['result'],cache)
    previous_dir=None;rows={};frames={}; all_anchors=0
    for w in public:
        i=w['id'];label=w['label'];folder=root/'wire'/f'{i:03d}'
        tx=check_ref(folder/'TX.bin',w['tx']);rx=check_ref(folder/'RX.bin',w['rx']);assert tx['id']==rx['id']==i
        if w['method']!='tools/call':continue
        evt,=[j for j,e in enumerate(closed['events'],1) if w['started_ns']<=e['started_ns']<=e['sent_ns']<=w['closed_ns']]
        cap=snapshots[evt];assert w['scope']==closed['events'][evt-1]['scenario']
        q=tx['params']['arguments']['query'];assert tx['params']['name']=='human_eye_scene_observe'
        raw=rx['result']['content'];b=json.loads(raw[0]['text'])
        rec=dict(public_id=i,native_id=evt,status=b['status'],rasters=b.get('work',{}).get('raster_completed',0),
                 raw_tx=w['tx']['sha256'],raw_rx=w['rx']['sha256'])
        rows[label]=rec
        if q.get('mode')=='directory':
            ids={v['object_id'] for v in b['objects']}
            assert cap['schema']=='human-eye-directory-v1' and b['objects']==cap['objects'] and b['directory_sha256']==cap['directory_sha256']
            previous_dir=(w['scope'],i,ids)
        if b.get('error'):
            rec['error']=b['error']; assert not raw[1:]
        f=b.get('facts',{}).get('focus',{})
        if f:
            obj=f['object'];ref=f['region_ref']
            assert previous_dir and previous_dir[0]==w['scope'] and previous_dir[1]<i
            assert q['objects']==[{'id':obj['host_id']}] and obj['host_id'] in previous_dir[2]
            assert cap['host_identity']['object_instances'][obj['host_id']]==ref['instance_id']==obj['instance_id']
            assert obj['host_id']==ref['host_id'] and ref['document_epoch']==cap['host_identity']['document_epoch']
            assert f['selection']==q['focus']
            if 'reference' in f:
                refid=f['reference']['host_id'];assert refid in previous_dir[2] and q['focus']['task_region']['reference']=={'id':refid}
            assert f['complete_surface_visibility']=='unknown'
            rec['from_directory_rpc']=previous_dir[1];rec['target_id']=obj['host_id'];rec['region_ref']=ref
            if b.get('frames'):
                fr,=b['frames'];image=base64.b64decode(raw[1]['data'],validate=True);path=Path(fr['image_path']).resolve(strict=True)
                aff=Path(fr['arrays_path']).resolve(strict=True)
                assert path.is_relative_to(root) and aff.is_relative_to(root) and path.read_bytes()==image and sha(image)==fr['image_sha256']
                assert sha(aff.read_bytes())==fr['arrays_sha256']
                sampled=f.get('sample') or {};anchor=sampled.get('sampled_pixel');source=f.get('primary_source_triangle_index',ref['source_triangle_indices'][0])
                trace=root/'private_returns'/f'{i:03d}'/'PRODUCER_1.json'
                if trace.is_file():
                    matches=[entry for entry in read(trace)['frames'] if entry['frame_identity']==fr['frame_identity'] and entry['image_sha256']==sha(image)]
                    private_frame,=matches
                    pose=private_frame['pose'];rec['pose_source']='same public call private returned frame'
                else:
                    assert w['run']=='ordinary' and fr['view_name']=='SCENE'
                    from human_eye_plugin.active_observation_host import CAMERA_DIRECTIONS
                    from human_eye_plugin.source_region import prepare_region
                    selection={'region':{'object':{'name':obj['object_name']},'source_triangle_indices':ref['source_triangle_indices']}}
                    prepared=prepare_region(cap,selection,_camera_directions=[('SCENE',CAMERA_DIRECTIONS['SCENE'])])
                    pose,=prepared.cameras['views'];rec['pose_source']='registered SCENE reconstructed from actual capture and public source rows'
                optics=check_frame(cap,obj['object_name'],source,{**fr,'pose':pose});count=optics['selected']
                assert sampled.get('primary_surface_pixels',sampled.get('selected_surface_pixels',0))==count
                if anchor:
                    assert sampled['image_ref']==fr['image_ref'] and sampled['frame_identity']==fr['frame_identity']
                    with np.load(aff,allow_pickle=False) as npz:
                        at=anchor['row'],anchor['column'];owner=int(npz['owners'][at]);local=int(npz['triangle_ids'][at])-int(npz['face_patch_offsets'][owner])
                        assert owner==obj['object_index'] and local==anchor['source_triangle_index']==source
                    all_anchors+=1
                assert (b['status']=='complete')==(count>=f['minimum_sample_pixels'] and anchor is not None)
                rec.update(pixels=count,anchor=anchor,png_sha256=sha(image),file=str(path),npz_sha256=fr['arrays_sha256'],
                           other_owner_mismatches=optics['all_objects_owner_or_source_mismatches'],depth_error_m=optics['max_matching_depth_error_m'])
                frames[i]=(sha(image),fr['frame_identity'],fr['image_ref'],str(path))
            else:
                assert len(raw)==1 and not f.get('sample')
    assert len(rows)==21 and sum(row['rasters'] for row in rows.values())==13
    for lab in ['EASY_AUTO','EASY_SOURCE','EASY_NORMAL','EASY_TASK_REF','EASY_NEAREST']:
        assert rows[lab]['pixels']==25279 and rows[lab]['rasters']==1 and rows[lab]['from_directory_rpc']==4
    assert rows['EASY_INVALID']['error']=='object_not_found' and rows['EASY_RECOVERY']['status']!='error'
    assert rows['p05w_STALE_REF']['error']=='source_region_ref_document_epoch_changed'
    assert rows['p05s_REF_CURRENT']['rasters']==rows['p05s_WARM']['rasters']==rows['p05s_NO_IMAGE']['rasters']==0
    assert frames[15]==frames[16] and rows['p05w']['status']!='error'
    reopen=read(root/'IMAGE_REOPEN.json')
    for rep in reopen:
        triple=frames[rep['public_rpc_id']]
        assert triple==(rep['png']['sha256'],rep['frame_identity'],rep['image_ref'],str(Path(rep['png']['path']).resolve(strict=True)))
        assert sha(Path(triple[3]).read_bytes())==triple[0]
    assert len(reopen)==6
    for case in ('p05s','p05w'):
        assert rows[case]['pixels']==(0 if arm=='A' else 2898) and rows[case]['rasters']==2
    assert rows['ROTATED_OPEN']['pixels']==5444 and rows['CLOSED']['pixels']==0
    return dict(cases=rows,close_pid=closed['pid'],confirmed_reopens=len(reopen),body_and_png_anchors=all_anchors,
                public_exchanges=len(public),public_business=len(rows),host_exchanges=len(snapshots),rasters=sum(row['rasters'] for row in rows.values()))
def main():
    sys.path.insert(0,str(ROOT/'install/candidate-site'))
    arm={a:verify(a) for a in 'AB'};assert arm['A']['close_pid']!=arm['B']['close_pid']
    initial=read(ROOT/'slots/A/RESULT.json');assert not initial['passed'] and initial['actual_business_calls']==0
    prior.write(HERE/'PUBLIC_LIVE_REVIEW.json',dict(arms=arm,initial_failed_A=initial['failures']))
    print([(k,v['confirmed_reopens'],v['body_and_png_anchors']) for k,v in arm.items()])
if __name__=='__main__':main()
