"""Independent public wire, source-ranking, rays and post-close image verification."""
from base64 import b64decode
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import task_geometry_truth as geom
from run_task_only import read,save,digest
from scope_optics import check_frame
from public_live_review import native_capture,check_ref
from review_geometry import witness,nearest
ROOT=HERE.parents[1]
REASONS={'unmatched_reference':'unmatched_reference','tied_references':'ambiguous_reference',
         'ambiguous_focal':'ambiguous_focal','no_literal_square':'unmatched_focal'}

def checked_obj(cap,obj):
    mesh=cap['meshes'][obj['object_index']]
    assert (mesh['name'],mesh['object_id'])==(obj['object_name'],obj['host_id'])
    assert cap['host_identity']['object_instances'][obj['host_id']]==obj['instance_id']

def check_roles(cap,res,tr):
    for role in ('focal','reference'):
        part=res[role]
        for record in part['candidates']:checked_obj(cap,record)
        if part['selected']:checked_obj(cap,part['selected'])
    if 'distances_squared_m2' in tr:
        assert {r['object_name']:Fraction(r['exact_squared_m2']) for r in res['reference']['candidates']}=={n:Fraction(v) for n,v in tr['distances_squared_m2'].items()}
    if tr['status']=='resolved':
        assert res['status']=='resolved'
        t=tr['target'];r,=tr['winners']
        assert (res['focal']['selected']['object_name'],res['reference']['selected']['object_name'])==(t,r)
    else:
        assert res['reason']==REASONS[tr['status']]
        names=lambda ints:{cap['meshes'][i]['name'] for i in ints}
        if tr['status']=='tied_references':
            assert names(res['reference']['tied_object_indices'])==set(tr['winners'])
        if tr['status']=='ambiguous_focal':
            assert names(res['focal']['tied_object_indices'])==set(tr['focal_candidates'])
        if tr['status']=='no_literal_square':
            assert res['focal']['reason']=='no_literal_square'
    assert res['binding']['document_epoch']==cap['host_identity']['document_epoch']
    return res['reason']

def verify_frame_response(cap,root,rx,prod,truth,task):
    blocks=rx['result']['content'];assert not rx['result'].get('isError')
    b=json.loads(blocks[0]['text']);assert b['read_only'] and not b['execution_authority']
    res=b['facts'].get('task_focus');info=dict(status=b['status'],reason=None,rasters=0,delivered_png=len(blocks)-1)
    if task:
        assert res==prod['facts']['task_focus']
        info['reason']=check_roles(cap,res,truth)
    if truth['status']!='resolved':
        assert b['status']=='unknown' and len(blocks)==1 and not b['frames'] and not prod['constructed_frames'] and 'focus' not in b['facts']
        return info
    target,reference=truth['target'],truth['winners'][0]
    assert b['status']=='complete' and len(blocks)==2
    f=b['facts']['focus'];source=f['primary_source_triangle_index']
    for key,n in (('object',target),('reference',reference)):
        checked_obj(cap,f[key]);assert f[key]['object_name']==n
    npm=witness(f,cap,(target,reference),(Fraction(truth['distance_squared_m2']),[tuple(v) for v in truth['nearest_source_pairs'][reference]]))
    seen=[];returned,=b['frames'];private,=prod['frames']
    for field in ('image_sha256','image_ref','frame_identity','arrays_sha256','image_path','host_binding_sha256','source_revision'):
        assert returned[field]==private[field]
    final_path=Path(returned['image_path']).resolve(strict=True)
    assert final_path.is_relative_to(root.resolve(strict=True))
    assert b64decode(blocks[1]['data'],validate=True)==final_path.read_bytes()
    for frame in prod['constructed_frames']:
        p=Path(frame['image_path']).resolve(strict=True)
        assert p.is_relative_to(root.resolve(strict=True)) and digest(p)==frame['image_sha256']
        assert digest(Path(frame['arrays_path']))==frame['arrays_sha256']
        chk=check_frame(cap,target,source,frame)
        seen.append(dict(frame=frame['frame_identity'],view=frame['view_name'],pixels=chk['selected'],depth_residual=chk['max_matching_depth_error_m'],
                    owner_or_source_mismatches=chk['all_objects_owner_or_source_mismatches']))
    actual,=[k for k in seen if k['frame']==private['frame_identity']]
    s=f['sample'];assert actual['pixels']==s['primary_surface_pixels'] and actual['pixels']>0
    assert s['image_ref']==private['image_ref'] and s['frame_identity']==private['frame_identity']
    pix=s['sampled_pixel'];pt=pix['row'],pix['column']
    with np.load(returned['arrays_path'],allow_pickle=False) as arr:
        owner=int(arr['owners'][pt]);src=int(arr['triangle_ids'][pt])-int(arr['face_patch_offsets'][owner])
        assert (owner,src)==(f['object']['object_index'],source) and src==pix['source_triangle_index']
    info.update(target=target,reference=reference,distance_m=npm['distance_m'],distance_squared_m2=npm['exact_squared_m2'],
                source_pair=npm['nearest_source_pair'],world_points=npm['actual_points_m'],view=private['view_name'],
                pixels=actual['pixels'],sample=pix,rasters=len(seen),all_frames=seen,png=private['image_sha256'],
                ref=private['image_ref'],path=final_path.as_posix())
    return info

def blind():
    idx=read(HERE/'reserved_tasks/INDEX.json')
    results={}
    for name,meta in idx.items():
        f=HERE/'reserved_tasks'/(name+'.json')
        assert meta['file_sha256']==digest(f)
        item=read(f);root=HERE/'blind_runs'/name;d=root/name
        rx=read(d/'RX.bin');tx=read(d/'TX.bin');disp=read(d/'DISPATCH.json')
        assert tx['params']['arguments']==item['arguments']
        b=json.loads(rx['result']['content'][0]['text']);tr=geom.role_truth(item['capture'],geom.GOALS['rail_panel'])
        assert tr['status']==meta['truth']['status'] and tr.get('distance_squared_m2')==meta['truth'].get('distance_squared_m2')
        if b['facts']['task_focus'].get('reason')=='unsupported_instruction':
            assert not disp['host_reads'] and not disp['actual_rasters'] and len(rx['result']['content'])==1 and not b['frames'] and not (d/'PRODUCER.json').exists()
            info=dict(status=b['status'],reason='unsupported_instruction',rasters=0,delivered_png=0)
            passed=tr['status']=='no_literal_square'
        else:
            info=verify_frame_response(item['capture'],root,rx,read(d/'PRODUCER.json'),tr,True)
            assert disp['host_reads']==1 and info['rasters']==disp['actual_rasters'];passed=True
            if name=='role02':
                refs=b['facts']['task_focus']['reference']['candidates']
                assert min(refs,key=lambda r:Fraction(r['aabb_lower_squared_m2']))['object_name']!=info['reference']
                info['surface_vs_box']=[{k:r[k] for k in ('object_name','aabb_lower_squared_m2','exact_squared_m2')} for r in refs]
        results[name]=dict(expected=tr['status'],passed=passed,actual=info,submitted=item['arguments']['task_instruction'],
                           wire_tx=digest(d/'TX.bin'),wire_rx=digest(d/'RX.bin'),host_reads=disp['host_reads'])
    save(HERE/'BLIND_SCORE.json',results)
    print([(k,v['passed'],v['actual']['reason'])for k,v in results.items()],flush=True)

def live():
    matrix=read(ROOT/'review/TASK_MATRIX.json');cases=matrix['cases'];all_arms={}
    for slot in ('rail_A','rail_B','assembly_A','assembly_B'):
        asset,arm=slot.split('_');root=ROOT/'slots'/slot;meta=read(root/'HOST_CLOSED.json');exit=read(root/'HOST_EXIT.json')
        close=read(root/'probed/CLOSED.json')
        assert meta['failure'] is None and meta['raw_host_geometry_unchanged'] and exit['returncode']==0
        assert exit['pid']==meta['pid']==read(root/'HOST_READY.json')['pid']
        assert close['closed_from_public_eof'] and close['process_exit']==close['trailing_bytes']==0
        assert meta['initial']['sha256']==digest(Path(meta['initial']['path']))==digest(Path(meta['final']['path']))==meta['final']['sha256']
        assert meta['asset_before']==meta['asset_after'] and meta['asset_after']['sha256']==digest(root/'input.blend')==matrix['assets'][asset]
        cap={};cache={};scope=read(root/'WIRE_INDEX.json');result={}
        for j,event in enumerate(meta['events'],1):
            dest=root/'host_wire'/f'{j:03}'
            req=check_ref(dest/'TX.bin',event['tx']);res=check_ref(dest/'RX.bin',event['rx'])
            assert req['type']=='execute_code' and res['status']=='success' and event['command']=='capture'
            msg=res['result']['result'];tag='HUMAN_EYE_BLENDER_MCP:';assert msg.startswith(tag)
            reply=json.loads(msg[len(tag):]);assert reply['id']==event['command_id']
            cap[j]=native_capture(reply['result'],cache)
        for step in scope:
            i=step['id'];dest=root/'wire'/f'{i:03}';tx=check_ref(dest/'TX.bin',step['tx']);rx=check_ref(dest/'RX.bin',step['rx'])
            assert tx['id']==rx['id']==i
            if step['method']!='tools/call':continue
            label=step['label'];name=label.removesuffix('_EXPLICIT');task=label==name;args=tx['params']['arguments']
            if task:assert args==cases[name]['arguments']
            else:assert 'task_instruction' not in args and args['query']['focus']['task_region']['relation']=='nearest_surface'
            matches=[j for j,event in enumerate(meta['events'],1) if step['started_ns']<=event['started_ns']<=event['sent_ns']<=step['closed_ns']]
            if task and arm=='A':
                assert not matches and rx['result']['isError']
                err=json.loads(rx['result']['content'][0]['text'])['error'];assert err=='active_observation accepts visual observation without instruction, pair, goal or scene_delta'
                row=dict(status='error',reason=err,rasters=0,delivered_png=0)
            else:
                j,=matches;current=cap[j]
                if name=='rail_literal_square':
                    truth={'status':'no_literal_square'}
                    from freeze_task_matrix import occupied
                    areas={m['name']:occupied(m) for m in current['meshes'] if m['name'] in ('M21','M05')}
                    assert areas=={'M05':448,'M21':Fraction(7,4)}
                else:
                    truth=geom.role_truth(current,geom.GOALS[name])
                    assert truth['status']==cases[name]['expected']['status'] and truth.get('distance_squared_m2')==cases[name]['expected'].get('distance_squared_m2')
                prod=read(root/'private_returns'/f'{i:03}'/'PRODUCER_1.json')
                row=verify_frame_response(current,root,rx,prod,truth,task)
                if task and name=='rail_floor':assert prod['facts']['task_focus']['focal']['selected']['projected_area_m2_exact']=='448'
            row.update(tx=step['tx']['sha256'],rx=step['rx']['sha256'],host_reads=len(matches),rtt_ms=(step['closed_ns']-step['started_ns'])/1e6)
            result[label]=row
        for reopen in read(root/'IMAGE_REOPEN.json'):
            row=result[reopen['label']]
            assert row['png']==reopen['png']['sha256']==digest(Path(reopen['png']['path']))
            assert row['path']==Path(reopen['png']['path']).as_posix() and row['ref']==reopen['image_ref']
        denominators=dict(mcp=len(scope),business=len(result),host=len(cap),rasters=sum(x['rasters'] for x in result.values()),reopens=len(read(root/'IMAGE_REOPEN.json')))
        all_arms[slot]=dict(results=result,denominators=denominators,closed=True,blender_pid=meta['pid'])
    assert len({r['blender_pid'] for r in all_arms.values()})==4
    for name,one in cases.items():
        a=all_arms[one['asset']+'_A']['results'];b=all_arms[one['asset']+'_B']['results'];assert a[name]['tx']==b[name]['tx']
        if one['expected']['status']=='resolved':
            gold=a[name+'_EXPLICIT'];assert all(b[name][k]==gold[k]==b[name+'_EXPLICIT'][k] for k in ('png','pixels','source_pair','distance_m'))
    totals={key:sum(v['denominators'][key] for v in all_arms.values()) for key in all_arms['rail_A']['denominators']}
    assert totals==dict(mcp=24,business=16,host=11,rasters=12,reopens=9)
    save(HERE/'NATIVE_REVIEW.json',dict(arms=all_arms,totals=totals))
    print(totals,flush=True)
if __name__=='__main__':
    {'live':live,'blind':blind}[sys.argv[1]]()
