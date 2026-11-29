"""Summarize the original closed-slot and historical camera-allocation results."""
import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

BATCH = 'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
ORDER = ('r02','r02_WARM','r02_NO_IMAGE','ROTATED','CLOSED','THICK_COVER','SELF_OCCLUSION','VISIBLE')
MAIN = ('r02','ROTATED','THICK_COVER','VISIBLE')


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def optics(frame, focus):
    owner = focus['object']['object_index']
    triangle = focus['primary_source_triangle_index']
    png, npz = (Path(frame[k]) for k in ('image_path','arrays_path'))
    assert sha(png)==frame['image_sha256'] and sha(npz)==frame['arrays_sha256']
    with np.load(npz,allow_pickle=False) as data, Image.open(png) as picture:
        rgb,depth = data['color'],data['depth']
        assert np.array_equal(np.asarray(picture.convert('RGB')),rgb)
        surface = (data['owners']==owner)&(data['triangle_ids']==data['face_patch_offsets'][owner]+triangle)
        assert np.isfinite(depth[surface]).all()
    sample = focus['sample']
    pixels = int(surface.sum())
    assert frame['image_ref']==sample['image_ref'] and pixels==sample['selected_surface_pixels']
    pending=set(map(tuple,np.argwhere(surface)))
    sizes=[]
    edges=depth_edges=rgb_edges=maximum=threshold_edges=0
    h,w=surface.shape
    while pending:
        queue=deque([pending.pop()])
        component=0
        while queue:
            row,col=queue.popleft()
            component+=1
            for y,x in ((row-1,col),(row+1,col),(row,col-1),(row,col+1)):
                if not (0<=y<h and 0<=x<w):
                    continue
                if surface[y,x]:
                    if (y,x) in pending:
                        queue.append((y,x))
                        pending.remove((y,x))
                else:
                    edges+=1
                    delta=int(np.abs(rgb[row,col].astype(int)-rgb[y,x]).max())
                    maximum=max(maximum,delta)
                    rgb_edges+=delta>0
                    threshold_edges+=delta>=24
                    depth_edges+=int(depth[row,col]!=depth[y,x])
        sizes.append(component)
    assert sum(sizes)==pixels
    return {'pixels':pixels,'png_sha256':frame['image_sha256'],'components':sorted(sizes,reverse=True),
            'max_RGB_channel_difference':maximum,'edges':edges,'RGB_change_edges':rgb_edges,
            'depth_change_edges':depth_edges,'RGB_at_least_24':threshold_edges}


def trace(producer):
    stage=producer['stages'].get('focus_view_direction_selection',{})
    local=stage.get('rectangular_channel',{}).get('localized_probe',{})
    fg=local.get('foreground_feedback',{})
    batches=[{'camera':q['candidate'],'size':q['sample_range'][1]-q['sample_range'][0],
              'hits':q['candidate_hits'],'excluded':q['excluded_centres'],'total':q['total_samples'],
              'allocation_reason':q.get('allocation',{}).get('reason')}
             for q in fg.get('batches',[])]
    assert all(0<b['size']<=8 and b['total']<=64 for b in batches)
    choices=local.get('candidates',{})
    count=local.get('samples_checked',0)
    assert sum(len(c['samples']) for c in choices.values())==count<=64
    chosen=local.get('selected_candidate')
    assert chosen is None or choices[chosen]['hits']>=16
    edge_count=producer['work'].get('focus_occluder_edge_probe_samples',0)
    assert 0 <= edge_count <= 64-count
    return {'local_addresses':count,'edge_addresses':edge_count,'extra_addresses':count+edge_count,
            'uniform_addresses':producer['work'].get('focus_view_probe_samples',0),
            'chosen':chosen,'per_camera':{k:{'hits':v['hits'],'addresses':len(v['samples'])} for k,v in choices.items()},
            'batches':batches,'foreground_ns':fg.get('elapsed_ns'),'foreground_prepare_ns':fg.get('prepare_ns'),
            'foreground_probe_ns':fg.get('probe_ns')}


def summarize_arm(root,label,scores):
    slot=root/'slots'/label
    receipt=read(slot/'RESULT.json')
    assert receipt['passed'] and receipt['worker_exit']==receipt['closed']['blender_exit']==0
    scopes=read(slot/'SCOPES.json')
    moves=[read(slot/'scenarios'/x['scenario']/'SWITCH.json') for x in scopes['scenarios'][1:]]
    moves.append(read(slot/'RESTORE.json'))
    scoped=[x for row in scopes['scenarios'] for x in (row['before'],row['after'])]+[scopes['restore']]
    wire=[json.loads(line) for line in (slot/'wire/INDEX.jsonl').read_bytes().splitlines()]
    assert tuple(x['label'] for x in wire[2:])==ORDER and len(wire)==receipt['confirmed_wire_exchanges']==len(ORDER)+2
    cases={}
    for exchange in wire[2:]:
        name=exchange['label']
        folder=slot/'cases'/name
        p,w,frames=(read(folder/f) for f in ('PRODUCER.json','WORK.json','FRAMES.json'))
        score=scores[name]
        count=len(frames)
        assert count==len(w['raster_calls'])==score['actual_rasters']<=2
        assert all(f['completed'] for f in w['raster_calls']) and p['status']==score['status']
        pixels=[f['sample']['selected_surface_pixels'] for f in frames]
        if count:
            assert pixels==[f['winning_source_pixels'] for f in score['constructed_frames']]
        picture=None
        focus=p['facts']['focus']
        if p['status']=='complete' and count:
            frame,=(f['frame'] for f in frames if f['frame']['image_ref']==focus['sample']['image_ref'])
            picture=optics(frame,focus)
        selection=p['stages'].get('focus_view_direction_selection',{})
        proposal=selection.get('aperture',{})
        certificate=p.get('focus_proposal_geometry',{})
        edge=p.get('focus_occluder_edge',{})
        edge_work={k:v for k,v in p['work'].items() if 'occluder_edge' in k and type(v) in (int,bool,str)}
        cases[name]={'displayed_faces':selection.get('displayed_face_count'),
                     'aperture_state':proposal.get('state'),
                     'edge_state':edge.get('state'),'edge_reused':bool(edge and not selection),
                     'edge_work':edge_work,
                     'aperture_scanned_faces':proposal.get('scanned_faces',proposal.get('faces_scanned')),
                     'proposal_work':{k:v for k,v in p['work'].items() if 'proposal' in k},
                     'proposal_certificate_reused':bool(certificate and not selection),
                     'proposal_certificate':{k:certificate[k] for k in ('state','face_limit','displayed_face_count',
                                     'proposal_face_count','elapsed_ns') if k in certificate and (selection or k!='elapsed_ns')},
                     'status':p['status'],'pixels':pixels,'rasters':count,'optics':picture,
                     'stop_reason':score['stop_reason'],'dispatch_ns':w['service_returned_ns']-w['service_started_ns'],
                     'RTT_ns':exchange['received_ns']-exchange['sent_ns'],'TX_bytes':exchange['tx']['bytes'],
                     'RX_bytes':exchange['rx']['bytes'],
                     'raster_ns':sum(x['closed_ns']-x['started_ns'] for x in w['raster_calls']),
                     'stages_ns':{k:v['elapsed_ns'] for k,v in p['stages'].items() if isinstance(v,dict) and 'elapsed_ns' in v},
                     **trace(p)}
    clocks={'slot_ns':receipt['complete_slot_ns'],'business':len(cases),'exchanges':len(wire),
            'rasters':sum(x['rasters'] for x in cases.values()),'worker_exit':receipt['worker_exit'],
            'native_TX_bytes':(slot/'worker_wire/TX.bin').stat().st_size,
            'native_RX_bytes':(slot/'worker_wire/RX.bin').stat().st_size,
            'blender_exit':receipt['closed']['blender_exit'],'models':receipt['model_consumers'],
            'TX_bytes':sum(x['tx']['bytes'] for x in wire),'RX_bytes':sum(x['rx']['bytes'] for x in wire),
            'fixture_switch_ns':sum(x['received_ns']-x['sent_ns'] for x in moves),
            'fixture_capture_ns':sum(x['closed_ns']-x['started_ns'] for x in scoped),
            'process_memory':{name:[{k:v for k,v in record.items() if k!='pid'} for record in rows]
                              for name,rows in (('MCP',(receipt.get('memory') or {}).get('records',[])),
                                                ('Blender',receipt['closed'].get('memory',[])))}}
    return clocks,cases


def summarize(root,out):
    assert root.name==BATCH
    audit_file=root/'postflight/FORMAL_AUDIT.json'
    audit=read(audit_file)
    assert audit['passed'] and audit['formal_Blender']==2 and audit['model_calls']==0
    history=read(root/'preflight/installed_regression_final/RESULT.json')
    assert history['passed'] and history['processes']==160
    data={a:summarize_arm(root,a,audit['arms'][a]['cases']) for a in 'AB'}
    arms={a:data[a][0] for a in 'AB'}
    results={name:{a:data[a][1][name] for a in 'AB'} for name in ORDER}
    assert all(v['rasters']==11 for v in arms.values())
    cases=history['cases']
    refs=history['historical_references']
    group=[name for name,value in refs.items() if value['suite']=='historical_78']
    preserve=[name for name in group if refs[name]['known_62']]
    assert len(group)==78 and len(preserve)==62
    retained=sum(cases[k]['B']['status']=='complete' for k in preserve)
    ctrl={name:{a:results[name][a]['status'] for a in 'AB'} for name in ORDER}
    recovered=ctrl['r02']=={'A':'unknown','B':'complete'}
    warm_and_no_image=all(results[k][a]['rasters']==0 for k in ('r02_WARM','r02_NO_IMAGE') for a in 'AB')
    controls_ok=(all(ctrl[k]['B']=='complete' for k in ('THICK_COVER','ROTATED','VISIBLE'))
                 and all(ctrl[k]['B']=='unknown' for k in ('CLOSED','SELF_OCCLUSION')) and warm_and_no_image)
    failed=any((history['lost_historical_union'],history['false_positive'],history['new_tool_error'],
                not recovered,not controls_ok,cases['g09']['B']['status']!='complete'))
    quality='FAIL' if failed else 'IMPLEMENTATION_PASS_PENDING_BLIND'
    seal=read(root/'sealed/RAW_INDEX.json')
    installations={}
    for arm,name in [('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')]:
        v=read(root/'preflight'/name)
        installations[arm]={key:v[key] for key in ('candidate_commit','source_sha256','runtime_sources')}
        installations[arm]['wheel_sha256']=v['wheel']['sha256']
    provenance={key:sha(root/name) for key,name in (
        ('plan_sha256','preflight/ADMIN_PLAN.md'),('formal_audit_sha256','postflight/FORMAL_AUDIT.json'),
        ('s034_reproduction_sha256','preflight/s034_reproduction/RESULT.json'),
        ('regression_sha256','preflight/installed_regression_final/RESULT.json'),
        ('rehearsal_sha256','preflight/FREEZE_ADMISSION_PREFLIGHT.json'),
        ('frozen_A_sha256','preflight/FROZEN_BASELINE.json'),('frozen_B_sha256','preflight/FROZEN_CANDIDATE.json'))}
    provenance['archive']=dict(seal['archive'],members=seal['member_count'],index_sha256=sha(root/'sealed/RAW_INDEX.json'))
    report={'batch':BATCH,'execution':'READY','quality':quality,'installs':installations,
            'live':{'Blender':2,'models':0,'replacements':0,'arms':arms,'cases':results,
                    'r02_recovered':recovered,'controls_ok':controls_ok},
            'archived_replay':{'requests':160,'labels':len(cases),'historic_78_retained':retained,
                'extra_controls':{name:{a:cases[name][a]['pixels'] for a in 'AB'} for name in ('g09','r02')},
                'lost_historical_union':history['lost_historical_union'],'recovered':history['recovered'],
                'false_positive':history['false_positive'],'new_tool_error':history['new_tool_error'],
                'denominators':history['denominators'],
                'rows':{k:{a:{f:row[a][f] for f in ('group','status','pixels','error','actual_rasters',
                      'raster_attempts','local_probes','response_bytes','service_ns','process_window_ns',
                      'native_png_bytes','same_first_scene_pose_and_arrays','exact_historical_pose_png_arrays')}
                           for a in 'AB'} for k,row in cases.items()}},
            'provenance':provenance}
    lines=[f'# {BATCH}','',
           f'实施验收 **{quality}**。同宿主独占冷 Blender A/B 各 8 业务、10 条公开交换、11 次实际构图。两进程正常关闭，模型调用为零。','',
           '| 用例 | 实际帧目标像素 A → B | B 遮挡外沿状态 | 公开往返 ms A → B |','| --- | ---: | --- | ---: |']
    px=lambda row:'/'.join(map(str,row['pixels'])) or '—'
    for label in ORDER:
        a,b=(results[label][arm] for arm in 'AB')
        lines.append(f"| {label} | {px(a)} → {px(b)} | {b['edge_state'] or '—'} | {a['RTT_ns']/1e6:.3f} → {b['RTT_ns']/1e6:.3f} |")
    lines+=['','从实际首帧的遮挡源三角回查连通几何，按真实外沿提案。完整场景首深度、同源探测和最终原图分别验证。保留原基本采样、总额外 64 点及两帧上限。','',
            f'历史 78 项的既有成功保留 {retained}/62。额外复验 g09 与 r02，合计 160 次实装公开业务。']
    if history['lost_historical_union']:
        lines.append('实际证据退化 '+ '、'.join(history['lost_historical_union']) +'。')
    if history['new_tool_error'] or history['false_positive']:
        lines.append('新增误报或错误 '+ '、'.join(sorted(set(history['new_tool_error']+history['false_positive'])))+'。')
    lines+=['','| B 原帧 | 目标像素 / 四邻域分量 | RGB 变化边 / 全部边 | 最大 RGB 差 |','| --- | ---: | ---: | ---: |']
    for name in MAIN:
        row=results[name]['B']['optics']
        if row:
            parts='、'.join(map(str,row['components']))
            lines.append(f"| {name} | {row['pixels']} / {parts} | {row['RGB_change_edges']} / {row['edges']} | {row['max_RGB_channel_difference']} |")
    lines+=['','同帧源面可回选与 RGB 轮廓分别记录。采集、原工艺计算、选向、实际光栅及传输分账。独立新盲测由规划侧完成。','',
            f"整槽 {arms['A']['slot_ns']/1e9:.3f} → {arms['B']['slot_ns']/1e9:.3f} 秒，MCP RX "
            f"{arms['A']['RX_bytes']:,} → {arms['B']['RX_bytes']:,} B，Blender 原生 RX "
            f"{arms['A']['native_RX_bytes']:,} → {arms['B']['native_RX_bytes']:,} B。",
            '',f"本机 ZIP {seal['member_count']:,} 件，SHA-256 {seal['archive']['sha256']}。",'']
    with (out/'REPORT.md').open('x',encoding='utf8',newline='\n') as f:f.write('\n'.join(lines))
    with (out/'RESULT.json').open('x',encoding='utf8',newline='\n') as f:f.write(json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
    print(json.dumps({'quality':quality,'r02_recovered':recovered,'controls_ok':controls_ok,'historical_retained':retained,
                     'slots':{a:arms[a]['slot_ns'] for a in 'AB'},'archive':provenance['archive']}))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    summarize(args.root,args.output)
