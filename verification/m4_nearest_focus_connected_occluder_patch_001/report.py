"""Summarize the sealed paired native and installed replay evidence without new rendering."""

import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image


BATCH = 'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
WELD = ('d02','d04')
SEAM = ('d01','d03')
CLOSED = ('d05','d06','SELF_OCCLUSION')
WARM = ('d01_WARM','d01_NO_IMAGE')
EXPECTED = ('d01',*WARM,'d02','d03','d04','d05','d06','SELF_OCCLUSION','VISIBLE')


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def check_image(frame, entry, focus):
    png, npz = (Path(frame[k]) for k in ('image_path','arrays_path'))
    assert digest(png)==frame['image_sha256'] and digest(npz)==frame['arrays_sha256']
    with np.load(npz,allow_pickle=False) as data, Image.open(png) as image:
        color, depth = data['color'], data['depth']
        assert np.array_equal(color,np.asarray(image.convert('RGB')))
        obj=focus['object']['object_index']
        tri=focus['primary_source_triangle_index']
        surface=(data['owners']==obj)&(data['triangle_ids']==data['face_patch_offsets'][obj]+tri)
        assert np.isfinite(depth[surface]).all()
    pixels=int(surface.sum())
    assert pixels==entry['sample']['selected_surface_pixels']
    sample=entry['sample'].get('sampled_pixel')
    if sample:
        assert surface[sample['row'],sample['column']] and sample['source_triangle_index']==tri
    padded=np.pad(surface,1)
    cols, rows=color.shape[1],color.shape[0]
    edge_count=changes=strong=0
    max_contrast=0
    wide=color.astype(np.int16)
    border=np.pad(wide,((1,1),(1,1),(0,0)),mode='edge')
    for y,x in ((1,0),(1,2),(0,1),(2,1)):
        outer=surface & ~padded[y:y+rows,x:x+cols]
        difference=np.abs(wide-border[y:y+rows,x:x+cols]).max(axis=2)[outer]
        edge_count+=len(difference)
        changes+=int((difference>0).sum())
        strong+=int((difference>=24).sum())
        if len(difference):
            max_contrast=max(max_contrast,int(difference.max()))
    seen=set(map(tuple,np.argwhere(surface)))
    components=[]
    while seen:
        queue=deque([seen.pop()])
        count=0
        while queue:
            y,x=queue.popleft()
            count+=1
            for point in ((y-1,x),(y+1,x),(y,x-1),(y,x+1)):
                if point in seen:
                    seen.remove(point)
                    queue.append(point)
        components.append(count)
    assert sum(components)==pixels
    return {'png_sha256':frame['image_sha256'],'arrays_sha256':frame['arrays_sha256'],
            'target_pixels':pixels,'component_sizes':sorted(components,reverse=True),
            'boundary_adjacencies':edge_count,'with_rgb_change':changes,
            'with_rgb_difference_at_least_24':strong,'max_rgb_difference':max_contrast}


def arm(root, name, audit):
    slot=root/'slots'/name
    closed=read(slot/'RESULT.json')
    assert closed['passed'] and closed['worker_exit']==closed['closed']['blender_exit']==0
    assert closed['model_consumers']==0
    wire=[json.loads(x) for x in (slot/'wire/INDEX.jsonl').read_bytes().splitlines()]
    assert tuple(x['label'] for x in wire[2:])==EXPECTED and len(wire)==closed['confirmed_wire_exchanges']
    cases={}
    for event in wire[2:]:
        label=event['label']
        folder=slot/'cases'/label
        result,work,frames=(read(folder/f) for f in ('PRODUCER.json','WORK.json','FRAMES.json'))
        facts=result['facts']['focus']
        count=len(frames)
        scored=audit['cases'][label]
        assert count==len(work['raster_calls'])==scored['actual_rasters']<=2
        assert all(row['completed'] for row in work['raster_calls']) and scored['status']==result['status']
        pixels=[row['sample']['selected_surface_pixels'] for row in frames]
        audited_pixels=[row['winning_source_pixels'] for row in scored['constructed_frames']]
        cached_pixels=None
        if label=='d01_WARM':
            cold=audit['cases']['d01']['constructed_frames']
            assert count==0 and scored['constructed_frames']==cold
            cached_pixels=audited_pixels
        else:
            assert pixels==audited_pixels
        metrics=result['work']
        extra=metrics.get('focus_localized_probe_samples',0)+metrics.get('focus_occluder_edge_probe_samples',0)
        assert 0<=extra<=64
        optics=None
        image_ref=(facts.get('sample') or {}).get('image_ref')
        if result['status']=='complete' and count:
            selected,=(row for row in frames if row['frame']['image_ref']==image_ref)
            optics=check_image(selected['frame'],selected,facts)
        private=result.get('focus_occluder_edge',{})
        stages=result['stages']
        numbers={k:v for k,v in metrics.items() if type(v) is int and k.startswith(('focus_occluder','focus_view_probe'))}
        engine={'state':private.get('state'),'selected_candidate':private.get('selected_candidate'),
                'edge_ms':private.get('elapsed_ns',0)/1e6 if 'focus_view_direction_selection' in stages else 0}
        patch=private.get('patch_fallback',{})
        engine.update(patch_state=patch.get('state'),patch_rows=patch.get('rows_checked',0),
                      patch_extra_samples=metrics.get('focus_occluder_patch_probe_samples',0))
        if private.get('selected_candidate') is not None:
            name=private['selected_candidate']
            proposals={**private['candidates'],**patch.get('candidates',{})}
            proposal=proposals[name]
            engine['direction']=proposal['pose']['target_to_eye_unit']
            engine['extra_target_samples']=proposal['hits']
        cases[label]={'status':result['status'],'actual_frames':count,'pixels':pixels,
                      'cached_pixels':cached_pixels,'stop_reason':scored['stop_reason'],'engine':engine,'optics':optics,'captioned_frames':len(result['frames']),
                      'extra_samples_new':extra,'running_counts':numbers,
                      'public_ms':(event['received_ns']-event['sent_ns'])/1e6,
                      'service_ms':(work['service_returned_ns']-work['service_started_ns'])/1e6,
                      'public_bytes':{'TX':event['tx']['bytes'],'RX':event['rx']['bytes']},
                      'raster_ms':sum(x['closed_ns']-x['started_ns'] for x in work['raster_calls'])/1e6,
                      'stages_ms':{k:v['elapsed_ns']/1e6 for k,v in stages.items()
                                   if isinstance(v,dict) and 'elapsed_ns' in v}}
    assert sum(x['actual_frames'] for x in cases.values())==15
    scoped=read(slot/'SCOPES.json')
    timed=[x[k] for x in scoped['scenarios'] for k in ('before','after')]+[scoped['restore']]
    peak=lambda rows: max((r.get('peak_working_set_bytes',0) for r in rows),default=0)
    return {'cases':cases,'Blender_slots':1,'model_calls':0,'raster_frames':15,
            'public_exchanges':len(wire),'business_calls':len(cases),'full_window_ms':closed['complete_slot_ns']/1e6,
            'public_bytes':{k.upper():sum(row[k]['bytes'] for row in wire) for k in ('tx','rx')},
            'native_bytes':{k:(slot/f'worker_wire/{k}.bin').stat().st_size for k in ('TX','RX')},
            'harness_capture_ms':sum(x['closed_ns']-x['started_ns'] for x in timed)/1e6,
            'process_memory':{k:[{str(n):v for n,v in row.items() if n not in ('pid','path')}
                       for row in rows] for k,rows in (('MCP',(closed.get('memory') or {}).get('records',[])),
                                                       ('Blender',closed['closed'].get('memory',[])))},
            'verified_receipt_sha256':digest(slot/'RESULT.json')}


def main(root, out):
    assert root.name==BATCH
    audit_file=root/'postflight/FORMAL_AUDIT.json'
    audit=read(audit_file)
    assert audit['passed'] and audit['formal_Blender']==2 and audit['model_calls']==0
    history_file=root/'preflight/installed_regression_final/RESULT.json'
    history=read(history_file)
    assert history['passed'] and history['historical_78_successes_retained']==62 and history['processes']==196
    arms={a:arm(root,a,audit['arms'][a]) for a in 'AB'}
    a,b=(arms[k]['cases'] for k in 'AB')
    passed=(all(a[k]['status']=='unknown' and b[k]['status']=='complete' for k in WELD)
            and all(a[k]['status']==b[k]['status']=='complete' for k in (*SEAM,'VISIBLE'))
            and all(a[k]['status']==b[k]['status']=='unknown' for k in CLOSED)
            and all(x[k]['actual_frames']==x[k]['extra_samples_new']==0 for x in (a,b) for k in WARM))
    quality='IMPLEMENTATION_PASS_PENDING_BLIND' if passed else 'IMPLEMENTATION_QUALITY_FAIL'
    seal=read(root/'sealed/RAW_INDEX.json')
    def custody(arm):
        path='BASELINE_INSTALL_CUSTODY.json' if arm=='A' else 'INSTALL_CUSTODY.json'
        value=read(root/'preflight'/path)
        return {**{k:value[k] for k in ('candidate_commit','source_sha256','runtime_sources')},
                'wheel_sha256':value['wheel']['sha256']}
    result={'batch':BATCH,'execution':'READY','quality':quality,
            'formal':arms,'installs':{arm:custody(arm) for arm in 'AB'},
            'original_replays':{k:v for k,v in history.items() if k!='cases'},
            'input_pins':{k:digest(root/f) for k,f in (
                ('plan_sha256','preflight/ADMIN_PLAN.md'),('A_freeze_sha256','preflight/FROZEN_BASELINE.json'),
                ('B_freeze_sha256','preflight/FROZEN_CANDIDATE.json'),
                ('formal_score_sha256','postflight/FORMAL_AUDIT.json'),
                ('prior_replay_sha256','preflight/installed_regression_final/RESULT.json'))},
            'original_archive':{**seal['archive'],'member_count':seal['member_count'],
                                'index_sha256':digest(root/'sealed/RAW_INDEX.json')}}
    def px(row):
        return '/'.join(map(str,row['pixels'])) or '—'
    lines=[f'# {BATCH}','',f'工程验收 **{quality}**。同宿主各一真实冷 Blender，模型调用为零。','',
           '| 场景 | 实际帧源面像素 A → B | B 新增探测点 | 往返 ms A → B |',
           '| --- | --- | ---: | --- |']
    for label in EXPECTED:
        left,right=a[label],b[label]
        lines.append(f"| {label} | {px(left)} → {px(right)} | {right['extra_samples_new']} | {left['public_ms']:.3f} → {right['public_ms']:.3f} |")
    lines+=['','发布的正式证据由完整场景深度及源面回选验证。公布的像素数来自实际 PNG/NPZ 与源面归属。', '',
            '历史 78 项中保留 62 个成功和两个预算拒绝。安装回放另含四开口方位、主场景、旋转、厚盖、g09、真封闭及原拓扑对照。', '',
            f"整槽 {arms['A']['full_window_ms']/1e3:.3f} → {arms['B']['full_window_ms']/1e3:.3f} s，各 10 业务、12 公开交换、15 实构图。",
            '',f"本机原件 {seal['member_count']:,} 件，SHA-256 {seal['archive']['sha256']}。独立留出由规划侧复核。",'']
    with (out/'REPORT.md').open('x',encoding='utf8',newline='\n') as stream:
        stream.write('\n'.join(lines))
    with (out/'RESULT.json').open('x',encoding='utf8',newline='\n') as stream:
        json.dump(result,stream,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)
        stream.write('\n')
    assert read(out/'RESULT.json') == result
    print(json.dumps({'quality':quality,'welded':{k:{x:arms[x]['cases'][k]['pixels'] for x in 'AB'} for k in WELD},
                      'archive':result['original_archive']},ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=lambda p:Path(p).resolve(strict=True))
    p.add_argument('output', type=Path)
    args=p.parse_args()
    main(args.root,args.output)

