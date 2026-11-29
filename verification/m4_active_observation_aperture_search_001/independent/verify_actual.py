"""Rebuild actual evaluated meshes from Blender TCP, project each returned frame, and bind directory, endpoints, image and post-close reopens."""
from pathlib import Path
from hashlib import sha256
from fractions import Fraction as F
import base64,json,sys
import numpy as np
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE));from geometry_checks import contour_proof as observed, prior
from scope_optics import check_frame
from review_geometry import nearest,witness
sys.path.insert(0,str(ROOT.parent/'M4-ACTIVE-OBSERVATION-USABILITY-001'/'review/admin'))
from public_live_review import native_capture,check_ref
sys.path.insert(0,str(ROOT/'install/candidate-site'))
from human_eye_plugin.active_observation_host import CAMERA_DIRECTIONS
from human_eye_plugin.source_region import prepare_region
def read(p):return json.loads(p.read_bytes())
def sha(b):return sha256(b).hexdigest()
def verify(arm):
    root=ROOT/'slots'/arm
    closed=read(root/'HOST_CLOSED.json');end=read(root/'HOST_EXIT.json');pub=read(root/'WIRE_INDEX.json')
    assert closed['failure'] is None and closed['raw_host_geometry_unchanged'] and end['returncode']==0
    assert end['pid']==closed['pid']==read(root/'HOST_READY.json')['pid']
    for name in ['asset','rail_asset']:
        assert closed[name+'_before']==closed[name+'_after']
        assert sha(Path(closed[name+'_after']['path']).read_bytes())==closed[name+'_after']['sha256']
    assert closed['rail_asset_after']['sha256'].startswith('f5469ae8')
    for service in ['ordinary','probed']:
        c=read(root/service/'CLOSED.json');assert c['closed_from_public_eof'] and c['trailing_bytes']==c['process_exit']==0
    captures={};cache={}
    for i,event in enumerate(closed['events'],1):
        dest=root/'host_wire'/f'{i:03}';tx=check_ref(dest/'TX.bin',event['tx']);rx=check_ref(dest/'RX.bin',event['rx'])
        assert tx['type']=='execute_code' and rx['status']=='success'
        raw=rx['result']['result'];prefix='HUMAN_EYE_BLENDER_MCP:';assert raw.startswith(prefix)
        response=json.loads(raw[len(prefix):]);assert response['id']==event['command_id']
        captures[i]=native_capture(response['result'],cache)
    bindings={r['scenario']:r for r in read(root/'DISCOVERY_BINDINGS.json')}
    original=read(ROOT/'preflight/fixture/TRUTH.json')['cases'];all_frames={};cases={};shapes={}
    for exchange in pub:
        i=exchange['id'];label=exchange['label'];dest=root/'wire'/f'{i:03}'
        tx=check_ref(dest/'TX.bin',exchange['tx']);rx=check_ref(dest/'RX.bin',exchange['rx'])
        assert tx['id']==rx['id']==i
        if exchange['method']!='tools/call':continue
        seq,=[j for j,e in enumerate(closed['events'],1) if exchange['started_ns']<=e['started_ns']<=e['sent_ns']<=exchange['closed_ns']]
        assert exchange['scope']==closed['events'][seq-1]['scenario'];cap=captures[seq]
        query=tx['params']['arguments']['query'];blocks=rx['result']['content'];b=json.loads(blocks[0]['text'])
        row=cases[label]=dict(rpc=i,native=seq,status=b['status'],rasters=b.get('work',{}).get('raster_completed',0),error=b.get('error'),rx=sha((dest/'RX.bin').read_bytes()))
        if query['mode']=='directory':
            assert cap['schema']=='human-eye-directory-v1' and cap['objects']==b['objects'] and cap['directory_sha256']==b['directory_sha256']
            binding=bindings[exchange['scope']];assert binding['rpc_id']==i and binding['response_sha256']==row['rx']
            if exchange['scope']=='RAIL':
                objects=b['objects']
                def spans(v):return tuple(b-a for a,b in zip(v['bbox_min'],v['bbox_max'],strict=True))
                target,=[v for v in objects if spans(v)==(2.,2.,0.)]
                walls=[v for v in objects if spans(v)==(1.,11.,6.) and v['bbox_max'][0]<target['bbox_min'][0]]
                ref=min(walls,key=lambda v:target['bbox_min'][0]-v['bbox_max'][0])
                assert target['object_id']==binding['target']['object_id'] and ref['object_id']==binding['reference']['object_id']
                row['selected']=[target['name'],ref['name']];row['objects']=len(objects)
        if label=='RAIL_DEFAULT':
            row['prediction_regions']=len(b['facts']['regions'])
        if label=='RAIL_REF_CURRENT':
            assert query['region_ref']==cases['RAIL_NEAREST']['region_ref'] and b['region_ref']==query['region_ref']
            v=b['task_result']['facts']['surface_proximity']['value'];assert v['distance_m']==.5 and v['nearest_witness']['direction_a_to_b']==[-1.,0.,0.]
        f=b.get('facts',{}).get('focus')
        if not f:continue
        obj=f['object'];ref=f['reference'];region=f['region_ref']
        for o in (obj,ref):
            assert o['host_id']==cap['meshes'][o['object_index']]['object_id']
            assert o['instance_id']==cap['host_identity']['object_instances'][o['host_id']]
        assert region['document_epoch']==cap['host_identity']['document_epoch'] and region['instance_id']==obj['instance_id']
        assert f['complete_surface_visibility']=='unknown'
        if exchange['run']=='ordinary':
            binding=bindings[exchange['scope']]
            assert query['objects']==[{'id':binding['target']['object_id']}] and query['focus']['task_region']['reference']=={'id':binding['reference']['object_id']}
        else:
            assert query['objects']==[{'name':obj['object_name']}] and query['focus']['task_region']['reference']=={'name':ref['object_name']}
        targets=obj['object_name'],ref['object_name'];truth=nearest(cap,*targets);win=witness(f,cap,targets,truth)
        row.update(region_ref=region,target=targets[0],reference=targets[1],distance=win['distance_m'],endpoints=win['actual_points_m'],source_pair=win['nearest_source_pair'],stop=f['stop_reason'])
        if exchange['run']=='probed':
            mask={o['host_id']:o['visible_get'] for o in cap['display_snapshot']['objects']}
            ordered=sha256()
            for mesh in cap['meshes']:
                ordered.update(mesh['name'].encode()+bytes([0,int(mask[mesh['object_id']])]))
                for key,typ in [('vertices','<f8'),('faces','<i8')]:
                    arr=np.asarray(mesh[key],dtype=typ);ordered.update(repr(arr.shape).encode()+arr.tobytes())
            shapes[label]=ordered.hexdigest()
            assert sum(len(m['faces']) for m in cap['meshes'] if mask[m['object_id']])==original[label]['display_face_count']
        if not b['frames']:assert len(blocks)==1 and not f.get('sample');continue
        fr,=b['frames'];image=base64.b64decode(blocks[1]['data'],validate=True)
        path=Path(fr['image_path']).resolve(strict=True);arrays=Path(fr['arrays_path']).resolve(strict=True)
        assert path.is_relative_to(root) and arrays.is_relative_to(root) and path.read_bytes()==image and sha(image)==fr['image_sha256'] and sha(arrays.read_bytes())==fr['arrays_sha256']
        tr=root/'private_returns'/f'{i:03}'/'PRODUCER_1.json'
        if tr.is_file():
            prod=read(tr);ff,=[entry for entry in prod['frames'] if entry['frame_identity']==fr['frame_identity'] and entry['image_sha256']==sha(image)]
            pose=ff['pose'];row['probe_check']=observed(cap,prod)
            start=prod['constructed_frames'][0];origin=check_frame(cap,targets[0],f['primary_source_triangle_index'],start)
            assert origin['all_objects_owner_or_source_mismatches']==0;row['first_source_pixels']=origin['selected']
            row['first_png']=sha(Path(start['image_path']).read_bytes());assert row['first_png']==start['image_sha256']
            with np.load(start['arrays_path'],allow_pickle=False) as ar:
                row['first_arrays']={key:sha(ar[key].tobytes()) for key in ('color','depth','owners','triangle_ids','patch_owners')}
            assert row['first_source_pixels']==0
        else:
            assert exchange['run']=='ordinary' and fr['view_name']=='SCENE'
            prepared=prepare_region(cap,{'region':{'object':{'name':targets[0]},'source_triangle_indices':region['source_triangle_indices']}},_camera_directions=[('SCENE',CAMERA_DIRECTIONS['SCENE'])])
            pose,=prepared.cameras['views']
        src=f['primary_source_triangle_index'];opt=check_frame(cap,targets[0],src,{**fr,'pose':pose})
        assert opt['all_objects_owner_or_source_mismatches']==0
        sample=f['sample'];assert sample['primary_surface_pixels']==opt['selected'] and sample['image_ref']==fr['image_ref']
        anchor=sample.get('sampled_pixel')
        if anchor:
            at=anchor['row'],anchor['column']
            with np.load(arrays,allow_pickle=False) as a:
                owner=int(a['owners'][at]);source=int(a['triangle_ids'][at])-int(a['face_patch_offsets'][owner])
                assert (owner,source)==(obj['object_index'],src) and source==anchor['source_triangle_index']
        assert (b['status']=='complete')==(opt['selected']>=f['minimum_sample_pixels'] and anchor is not None)
        row.update(pixels=opt['selected'],anchor=anchor,depth_error_m=opt['max_matching_depth_error_m'],png=sha(image),file=path.as_posix(),pose=pose['target_to_eye_unit'])
        all_frames[i]=(sha(image),fr['frame_identity'],fr['image_ref'],path.as_posix())
    assert len(shapes)==3
    opened=read(root/'IMAGE_REOPEN.json')
    for f in opened:
        assert all_frames[f['public_rpc_id']]==(f['png']['sha256'],f['frame_identity'],f['image_ref'],Path(f['png']['path']).resolve(strict=True).as_posix())
        assert sha(Path(f['png']['path']).read_bytes())==f['png']['sha256']
    assert len(opened)==6 and all_frames[5]==all_frames[6]
    assert len(pub)==16 and len(cases)==len(captures)==12 and sum(v['rasters'] for v in cases.values())==8
    assert all(cases[k]['rasters']==0 for k in ('RAIL_WARM','RAIL_NO_IMAGE','RAIL_REF_CURRENT'))
    assert cases['RAIL_STALE_REF']['error']=='source_region_ref_document_epoch_changed' and cases['EASY_RECOVERY']['status']=='complete'
    assert cases['RAIL_NEAREST']['pixels']==16216 and cases['RAIL_NEAREST']['distance']==.5
    return dict(cases=cases,closed_pid=closed['pid'],reopens=len(opened),public_exchanges=len(pub),host_calls=len(captures),source_shapes=shapes)
if __name__=='__main__':
    a,b=[verify(k) for k in 'AB']
    assert a['closed_pid']!=b['closed_pid'] and a['source_shapes']==b['source_shapes']
    assert a['cases']['RAIL_NEAREST']['png']==b['cases']['RAIL_NEAREST']['png']
    for label in b['source_shapes']:
        ar=a['cases'][label];br=b['cases'][label]
        assert ar['first_png']==br['first_png'] and ar['first_arrays']==br['first_arrays']
        assert ar['distance']==br['distance'] and ar['source_pair']==br['source_pair'] and ar['endpoints']==br['endpoints']
    assert sorted(k for k in b['source_shapes'] if b['cases'][k]['pixels']>0 and a['cases'][k]['pixels']==0)==['hole_open']
    assert b['cases']['hole_open']['pixels']==4299 and a['cases']['hole_open']['pixels']==0
    for k in ('hole_filled','closed_self'):
        assert all(side['cases'][k]['pixels']==0 and side['cases'][k]['status']=='unknown' for side in (a,b))
    prior.write(HERE/'NATIVE_REVIEW.json',dict(A=a,B=b))
    print([(k,a['cases'][k].get('pixels'),b['cases'][k].get('pixels')) for k in b['cases'] if 'pixels' in b['cases'][k]],flush=True)
