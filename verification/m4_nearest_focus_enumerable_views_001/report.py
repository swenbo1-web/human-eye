"""Summarize the original closed-slot and historical camera-allocation results."""
import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

BATCH = 'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001'
ORDER = ('a06','a06_WARM','a06_NO_IMAGE','t18','t13','t09','a12','THRESHOLD','ENUMERABLE_BLOCKED','VISIBLE','SEALED')
MAIN = ('a06','t18','t13','t09','a12')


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
        cases[name]={'status':p['status'],'pixels':pixels,'rasters':count,'optics':picture,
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
    assert history['passed'] and history['processes']==128
    done={a:summarize_arm(root,a,audit['arms'][a]['cases']) for a in 'AB'}
    arms={a:done[a][0] for a in 'AB'}
    results={name:{a:done[a][1][name] for a in 'AB'} for name in ORDER}
    assert all(row['rasters']==17 for row in arms.values())

    cases=history['cases']
    refs=history['historical_references']
    retained=[key for key,r in refs.items() if r['legacy_24']]
    prior_union=[key for key,r in refs.items() if any(r[field]=='complete' for field in ('early_status','direct_status'))]
    assert len(retained)==24 and len(prior_union)==51
    known={key:[k for k,row in cases.items() if row['A']['group']==group and row['A']['visible_truth']]
           for key,group in [('older18','historical_18'),('prior16','last_independent_16')]}
    assert len(known['older18'])==15 and len(known['prior16'])==14
    found={group:{arm:sum(cases[k][arm]['status']=='complete' for k in labels) for arm in 'AB'}
           for group,labels in known.items()}
    legacy_found=sum(cases[key]['B']['status']=='complete' for key in retained)
    union_found=sum(cases[key]['B']['status']=='complete' for key in prior_union)
    recovered=[k for k in MAIN if results[k]['A']['status']!='complete' and results[k]['B']['status']=='complete']
    lost=[k for k in MAIN if results[k]['A']['status']=='complete' and results[k]['B']['status']!='complete']
    t18_pngs=[results['t18'][arm]['optics'] for arm in 'AB']
    t18_original_kept=all(t18_pngs) and t18_pngs[0]['png_sha256']==t18_pngs[1]['png_sha256']
    core_hits={k:results[k]['B']['status']=='complete' for k in ('a06','t18')}
    controls={k:{a:results[k][a]['status'] for a in 'AB'} for k in ('THRESHOLD','ENUMERABLE_BLOCKED','VISIBLE','SEALED')}
    correct_control=all(controls[k]==dict.fromkeys('AB','complete' if k=='VISIBLE' else 'unknown') for k in controls)
    failure=any((history['lost_historical_union'], history['false_positive'], history['new_tool_error'],
                 lost, not all(core_hits.values()), not t18_original_kept, not correct_control))
    quality='FAIL' if failure else 'IMPLEMENTATION_PASS_PENDING_BLIND'
    raw=read(root/'sealed/RAW_INDEX.json')
    products={}
    for arm,name in [('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')]:
        value=read(root/'preflight'/name)
        products[arm]={k:value[k] for k in ('candidate_commit','source_sha256','runtime_sources')}
        products[arm]['wheel_sha256']=value['wheel']['sha256']
    report={
        'batch':BATCH,'execution':'READY','quality':quality,'products':products,
        'live':{'Blender':2,'models':0,'replacements':0,'arms':arms,'cases':results,
                'recovered':recovered,'lost':lost,'t18_original_png_kept':t18_original_kept,
                'required_cases':core_hits,'correct_controls':correct_control},
        'archived_replay':{'requests':128,'cases':len(cases),'kept_of_24':legacy_found,
                           'union_kept':union_found,'union_denominator':len(prior_union),
                           'known_reachable':{k:len(value) for k,value in known.items()},
                           'actual_found':found,'denominators':history['denominators'],
                           'lost_historical_union':history['lost_historical_union'],'recovered':history['recovered'],
                           'false_positive':history['false_positive'],'new_tool_error':history['new_tool_error'],
                           'historical_references':refs,
                           'rows':{k:{arm:{f:row[arm][f] for f in ('group','status','pixels','error','actual_rasters',
                                    'raster_attempts','local_probes','response_bytes','service_ns','process_window_ns',
                                    'native_png_bytes','exact_historical_pose_png_arrays')} for arm in 'AB'} for k,row in cases.items()}},
        'provenance':{'plan_sha256':sha(root/'preflight/ADMIN_PLAN.md'),'formal_audit_sha256':sha(audit_file),
                      'regression_sha256':sha(root/'preflight/installed_regression/RESULT.json'),
                      'address_index_sha256':sha(root/'postflight/PROBE_ADDRESS_INDEX.json'),
                      'frozen_A_sha256':sha(root/'preflight/FROZEN_BASELINE.json'),
                      'frozen_B_sha256':sha(root/'preflight/FROZEN_CANDIDATE.json'),
                      'archive':dict(raw['archive'],members=raw['member_count'],index_sha256=sha(root/'sealed/RAW_INDEX.json'))},
    }
    lines=[f'# {BATCH}', '',
           f'同宿主两独立冷 Blender 正常关闭，实施判定 **{quality}**。每臂 11 次业务、13 次公开交换、17 次实构图，模型调用为零。',
           '', '| 用例 | 实际原帧目标像素 A → B | 额外点 A → B | 公开往返 ms A → B |',
           '| --- | ---: | ---: | ---: |']
    pixels=lambda row:'/'.join(map(str,row['pixels'])) or '—'
    for key in ORDER:
        a,b=(results[key][arm] for arm in 'AB')
        lines.append(f"| {key} | {pixels(a)} → {pixels(b)} | {a['local_addresses']} → {b['local_addresses']} | "
                     f"{a['RTT_ns']/1e6:.3f} → {b['RTT_ns']/1e6:.3f} |")
    lines+=['','小范围优先根据当前同角真实命中、已核前景扣除、剩余地址和共享预算判定。实际命中不足 16 的情况返回未知。',
            '', f'上一轮 48 个固定样本与 16 个独立样本全部实装回放，共 128 次。原 24 个已成功样本保留 {legacy_found}/24。'
            f'以两种历史调度任一成功作为要求，保留 {union_found}/{len(prior_union)}。',
            f"t18 同宿主候选原 PNG 字节 {'一致' if t18_original_kept else '有差异'}。",
            f"上轮独立组的已证可达结果 {found['prior16']['A']}/14 → {found['prior16']['B']}/14，"
            f"更早的 18 组中 {found['older18']['A']}/15 → {found['older18']['B']}/15。",
            '']
    if history['lost_historical_union']:
        lines.append('退化用例 '+ '、'.join(history['lost_historical_union']) +'。')
    if history['new_tool_error'] or history['false_positive']:
        lines.append('新增错误或误报 '+ '、'.join(sorted(set(history['new_tool_error']+history['false_positive']))) +'。')
    lines+=['', '| B 实帧 | 目标像素 / 四邻域各分量 | RGB 变化边 / 全部边 | 最大 RGB 通道差 |',
             '| --- | ---: | ---: | ---: |']
    for case in MAIN:
        x=results[case]['B']['optics']
        if x:
            components='、'.join(map(str,x['components']))
            lines.append(f"| {case} | {x['pixels']} / {components} | {x['RGB_change_edges']} / {x['edges']} | {x['max_RGB_channel_difference']} |")
    def peak(arm,process):
        readings=[x['peak_working_set_bytes'] for x in arms[arm]['process_memory'][process] if 'peak_working_set_bytes' in x]
        return f'{max(readings)/2**20:.1f} MiB' if readings else '未取到'
    lines+=['','源三角、最近点、实际像素和原图归属复核，颜色对比单独统计。逐批地址和深度原件留本机。独立新留出由规划侧另行复核。',
            '', f"整槽 {arms['A']['slot_ns']/1e9:.3f} → {arms['B']['slot_ns']/1e9:.3f} 秒，公开 RX "
            f"{arms['A']['RX_bytes']:,} → {arms['B']['RX_bytes']:,} B，"
            f"MCP 峰值工作集 {peak('A','MCP')} → {peak('B','MCP')}，Blender {peak('A','Blender')} → {peak('B','Blender')}。",
            '', f"封存 {raw['member_count']:,} 件，ZIP SHA-256 {raw['archive']['sha256']}。", '']
    with (out/'REPORT.md').open('x',encoding='utf8',newline='\n') as stream:
        stream.write('\n'.join(lines))
    with (out/'RESULT.json').open('x',encoding='utf8',newline='\n') as stream:
        stream.write(json.dumps(report,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'quality':quality,'slots':{a:arms[a]['slot_ns'] for a in 'AB'},'recovered':recovered,
                      'legacy':legacy_found,'historical_union':union_found,'lost':history['lost_historical_union'],
                      't18_original':t18_original_kept,'archive':report['provenance']['archive']}))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    summarize(args.root,args.output)
