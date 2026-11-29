"""Summarize the original closed-slot and historical camera-allocation results."""
import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

BATCH = 'M4-NEAREST-FOCUS-TASK-GEOMETRY-001'
ORDER = ('e14','e14_WARM','e14_NO_IMAGE','e13','MOVED_IN','NEAR_CLEAR','FAR_BLOCKER','SELF_OCCLUSION','OVER_DENSE','THRESHOLD','VISIBLE','SEALED')
MAIN = ('e13','e14','NEAR_CLEAR','VISIBLE')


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
    return {'local_addresses':count,'uniform_addresses':producer['work'].get('focus_view_probe_samples',0),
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
        cases[name]={'displayed_faces':selection.get('displayed_face_count'),
                     'aperture_state':proposal.get('state'),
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
    history=read(root/'preflight/installed_regression/RESULT.json')
    assert history['passed'] and history['processes']==156
    done={a:summarize_arm(root,a,audit['arms'][a]['cases']) for a in 'AB'}
    arms={a:done[a][0] for a in 'AB'}
    results={name:{a:done[a][1][name] for a in 'AB'} for name in ORDER}
    assert all(row['rasters']==19 for row in arms.values())

    cases=history['cases']
    refs=history['historical_references']
    kept=[key for key,r in refs.items() if r['known_51']]
    old=[key for key,r in refs.items() if r['legacy_24']]
    prior14=[key for key,row in cases.items() if row['A']['group']=='last_revealed_14']
    assert len(kept)==51 and len(old)==24 and len(prior14)==14
    retained=sum(cases[key]['B']['status']=='complete' for key in kept)
    legacy=sum(cases[key]['B']['status']=='complete' for key in old)
    old14={arm:sum(cases[key][arm]['status']=='complete' for key in prior14) for arm in 'AB'}
    ctrl={k:{a:results[k][a]['status'] for a in 'AB'} for k in ORDER}
    recovered=ctrl['e14']=={'A':'unknown','B':'complete'}
    controls_ok=(all(ctrl[k]['B']=='unknown' for k in ('MOVED_IN','FAR_BLOCKER','SELF_OCCLUSION',
                 'OVER_DENSE','THRESHOLD','SEALED'))
                 and all(ctrl[k]['B']=='complete' for k in ('e13','NEAR_CLEAR','VISIBLE'))
                 and all(results[k][a]['rasters']==0 for k in ('e14_WARM','e14_NO_IMAGE') for a in 'AB'))
    failed=any((history['lost_historical_union'],history['false_positive'],history['new_tool_error'],
                not recovered,not controls_ok))
    quality='FAIL' if failed else 'IMPLEMENTATION_PASS_PENDING_BLIND'
    seal=read(root/'sealed/RAW_INDEX.json')
    installs={}
    for arm,name in [('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')]:
        value=read(root/'preflight'/name)
        installs[arm]={key:value[key] for key in ('candidate_commit','source_sha256','runtime_sources')}
        installs[arm]['wheel_sha256']=value['wheel']['sha256']
    digest={
        'plan_sha256':sha(root/'preflight/ADMIN_PLAN.md'),
        'formal_audit_sha256':sha(audit_file),
        'reproduction_sha256':sha(root/'preflight/density_reproduction/RESULT.json'),
        'regression_sha256':sha(root/'preflight/installed_regression/RESULT.json'),
        'address_index_sha256':sha(root/'postflight/PROBE_ADDRESS_INDEX.json'),
        'rehearsal_sha256':sha(root/'preflight/FREEZE_ADMISSION_PREFLIGHT.json'),
        'frozen_A_sha256':sha(root/'preflight/FROZEN_BASELINE.json'),
        'frozen_B_sha256':sha(root/'preflight/FROZEN_CANDIDATE.json'),
        'archive':dict(seal['archive'],members=seal['member_count'],index_sha256=sha(root/'sealed/RAW_INDEX.json'))}
    report={'batch':BATCH,'execution':'READY','quality':quality,'installs':installs,
            'live':{'Blender':2,'models':0,'replacements':0,'arms':arms,'cases':results,
                    'e14_recovered':recovered,'controls_ok':controls_ok},
            'archived_replay':{'requests':156,'cases':len(cases),'known51_retained':retained,'legacy24_retained':legacy,
                               'preceding14_known_reachable':11,'preceding14_actual_successes':old14,
                               'lost_historical_union':history['lost_historical_union'],'recovered':history['recovered'],
                               'false_positive':history['false_positive'],'new_tool_error':history['new_tool_error'],
                               'denominators':history['denominators'],
                               'rows':{k:{arm:{f:row[arm][f] for f in ('group','status','pixels','error','actual_rasters',
                                   'raster_attempts','local_probes','response_bytes','service_ns','process_window_ns',
                                   'native_png_bytes','same_first_scene_pose_and_arrays','exact_historical_pose_png_arrays')}
                                      for arm in 'AB'} for k,row in cases.items()}},
            'provenance':digest}
    lines=[f'# {BATCH}','',
           f'产品隔离实施验收 **{quality}**。同宿主每臂 12 次公开业务、14 次交换、19 次实构图，Blender 与工具进程正常关闭。','',
           '| 用例 | 实际帧目标像素 A → B | 额外点 A → B | B 开口搜索状态 | 公开往返 ms A → B |',
           '| --- | ---: | ---: | --- | ---: |']
    pixels=lambda row:'/'.join(map(str,row['pixels'])) or '—'
    for key in ORDER:
        a,b=(results[key][arm] for arm in 'AB')
        lines.append(f"| {key} | {pixels(a)} → {pixels(b)} | {a['local_addresses']} → {b['local_addresses']} | "
                     f"{b['aperture_state'] or '—'} | {a['RTT_ns']/1e6:.3f} → {b['RTT_ns']/1e6:.3f} |")
    scoped=results['e14']['B']['proposal_certificate']
    lines+=['',f"e14 正式候选的开口搜索使用 {scoped.get('proposal_face_count', '—')} 面，完整当前显示仍有 "
            f"{scoped.get('displayed_face_count', '—')} 面。",'只在候选几何超原搜索面数时检查同代的对象范围。使用当前选中源面正向的严格背侧支持证明，保留目标、参照、跨过界面或不确定的网格。稀疏首深度、原图、点对和源面回选使用完整当前场景。','',
            f"78 个历史输入全部实际安装回放，共 156 次。旧成功保留 {retained}/51，其中原 24 保留 {legacy}/24。"
            f"14 个已揭晓输入中的 11 个可达用例从 {old14['A']}/11 到 {old14['B']}/11。",
            '']
    if history['lost_historical_union']:
        lines.append('回退 '+ '、'.join(history['lost_historical_union']) +'。')
    if history['new_tool_error'] or history['false_positive']:
        lines.append('新增错误或误报 '+ '、'.join(sorted(set(history['new_tool_error']+history['false_positive'])))+'。')
    lines+=['','| B 原图 | 目标像素 / 各连通分量 | RGB 变化边 / 全部边 | 最大 RGB 通道差 |',
            '| --- | ---: | ---: | ---: |']
    for case in MAIN:
        x=results[case]['B']['optics']
        if x:
            parts='、'.join(map(str,x['components']))
            lines.append(f"| {case} | {x['pixels']} / {parts} | {x['RGB_change_edges']} / {x['edges']} | {x['max_RGB_channel_difference']} |")
    def peak(arm,role):
        values=[x['peak_working_set_bytes'] for x in arms[arm]['process_memory'][role] if 'peak_working_set_bytes' in x]
        return f'{max(values)/2**20:.1f} MiB' if values else '未取到'
    lines+=['','完整 JSON 编码、复读、正常回执及上一轮截断和失败回执已用同一冻结门预飞。模型调用为零。新盲测和真实密集资产迁移由规划侧独立复核。','',
            f"完整槽窗 {arms['A']['slot_ns']/1e9:.3f} → {arms['B']['slot_ns']/1e9:.3f} 秒，公开 RX "
            f"{arms['A']['RX_bytes']:,} → {arms['B']['RX_bytes']:,} B。"
            f"MCP 峰值工作集 {peak('A','MCP')} → {peak('B','MCP')}，Blender {peak('A','Blender')} → {peak('B','Blender')}。",'',
            f"ZIP 封存 {seal['member_count']:,} 件，SHA-256 {seal['archive']['sha256']}。",'']
    with (out/'REPORT.md').open('x',encoding='utf8',newline='\n') as stream:
        stream.write('\n'.join(lines))
    with (out/'RESULT.json').open('x',encoding='utf8',newline='\n') as stream:
        stream.write(json.dumps(report,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'quality':quality,'e14_recovered':recovered,'controls_ok':controls_ok,
                      'retained':retained,'prior14':old14,'archive':digest['archive'],
                      'slots':{a:arms[a]['slot_ns'] for a in 'AB'}}))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    summarize(args.root,args.output)
