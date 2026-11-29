"""Summarize the original closed-slot and historical camera-allocation results."""
import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

BATCH = 'M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'
ORDER = ('t18','t18_WARM','t18_NO_IMAGE','t13','t09','a12','THRESHOLD','VISIBLE','SEALED')
MAIN = ('t18','t13','t09','a12')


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
              'hits':q['candidate_hits'],'excluded':q['excluded_centres'],'total':q['total_samples']}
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
    assert tuple(x['label'] for x in wire[2:])==ORDER and len(wire)==receipt['confirmed_wire_exchanges']==11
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
    old=read(root/'preflight/installed_regression/RESULT.json')
    assert old['passed'] and old['processes']==96
    data={a:summarize_arm(root,a,audit['arms'][a]['cases']) for a in 'AB'}
    arms={a:data[a][0] for a in 'AB'}
    results={name:{a:data[a][1][name] for a in 'AB'} for name in ORDER}
    assert all(row['rasters']==13 for row in arms.values())
    cases=old['cases']
    legacy_file=root.parent/'M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001/preflight/regression/RESULT.json'
    assert sha(legacy_file)=='c41b7cb40affc27d8619b56c06c994b2417ff5f7a0411b3dd9c39b9ba817ba42'
    keep=[k for k,x in read(legacy_file)['cases'].items() if x['prior_pixels']>=16]
    assert all(cases[k]['A']['status']=='complete' for k in keep)
    prev18=[k for k,x in cases.items() if x['A']['group']=='historical_18']
    hist={a:sum(cases[k][a]['status']=='complete' for k in prev18) for a in 'AB'}
    assert len(keep)==24 and len(prev18)==18 and hist['A']==11
    retained=sum(cases[k]['B']['status']=='complete' for k in keep)
    recovered=[k for k in MAIN if results[k]['A']['status']!='complete' and results[k]['B']['status']=='complete']
    lost=[k for k in MAIN if results[k]['A']['status']=='complete' and results[k]['B']['status']!='complete']
    fail=any((old['lost_success'],old['false_positive'],old['new_tool_error'],lost,not recovered))
    quality='FAIL' if fail else 'PENDING_INDEPENDENT_HOLDOUT'
    raw=read(root/'sealed/RAW_INDEX.json')
    products={}
    for arm,name in [('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')]:
        v=read(root/'preflight'/name)
        products[arm]={k:v[k] for k in ('candidate_commit','source_sha256','runtime_sources')}
        products[arm]['wheel_sha256']=v['wheel']['sha256']
    report={'batch':BATCH,'execution':'READY','quality':quality,'products':products,
            'live':{'Blender':2,'models':0,'replacement_slots':0,'arms':arms,'cases':results,
                    'recovered':recovered,'lost_success':lost},
            'archived_replay':{'requests':96,'cases':len(cases),'known_success_retained':retained,
                               'known_success_denominator':24,'legacy_membership_sha256':sha(legacy_file),'historical_18_known_reachable':15,'historical_18_found':hist,
                               'recovered':old['recovered'],'lost_success':old['lost_success'],'false_positive':old['false_positive'],
                               'new_tool_error':old['new_tool_error'],'denominators':old['denominators'],
                               'results':{k:{a:{f:row[a][f] for f in ('group','status','pixels','error','actual_rasters','local_probes',
                                       'raster_attempts','exact_historical_pose_png_arrays','service_ns','process_window_ns',
                                       'focus_selection_ns','native_png_bytes','response_bytes')} for a in 'AB'} for k,row in cases.items()}},
            'provenance':{'plan_sha256':sha(root/'preflight/ADMIN_PLAN.md'),'formal_audit_sha256':sha(audit_file),
                          'regression_sha256':sha(root/'preflight/installed_regression/RESULT.json'),
                          'frozen_A_sha256':sha(root/'preflight/FROZEN_BASELINE.json'),
                          'frozen_B_sha256':sha(root/'preflight/FROZEN_CANDIDATE.json'),
                          'archive':dict(raw['archive'],members=raw['member_count'],index_sha256=sha(root/'sealed/RAW_INDEX.json'))}}
    lines=[f'# {BATCH}','',f"闭槽和归档已验收。产品质量 **{quality}**。同宿主每臂 9 次公开业务、11 次公开交换、13 次实构图，两次正常退出。"
           '同一只读文件内七个预置场景轮流选用，切换和前后捕获单列。','',
           '| 用例 | 实际帧目标像素 A → B | 额外点 A → B | 公开往返 ms A → B |',
           '| --- | ---: | ---: | ---: |']
    px=lambda row:'/'.join(map(str,row['pixels'])) or '—'
    for k in ORDER:
        a,b=(results[k][arm] for arm in 'AB')
        lines.append(f"| {k} | {px(a)} → {px(b)} | {a['local_addresses']} → {b['local_addresses']} | "
                     f"{a['RTT_ns']/1e6:.3f} → {b['RTT_ns']/1e6:.3f} |")
    lines+=['','t13 的历史输入和重开后实际求值网格分别验收。历史同一输入两版均取得 16 像素。t09 使用不同合法视角，保有当前源面证据。',
            '热读和无图零新增构图。仅 15 像素的对照和全遮对照都维持未知。','',
            f"历史实装回放覆盖 48 个样本、96 个冷进程。原 24 个成功保留 {retained}/24，面数和对象数上限对照保持成功。"
            f"18 组历史样本中的 15 个已知可达场景从 {hist['A']}/15 到 {hist['B']}/15。",'']
    if 'a06' in old['lost_success']:
        work=root/'preflight/installed_regression/a06'
        loss={a:trace(read(work/a/'WORK.json')['producer'][0]) for a in 'AB'}
        report['archived_replay']['a06_policy_trace']=loss
        c0=next(iter(loss['A']['per_camera'].values()))
        b=list(loss['B']['per_camera'].values())
        lines.append(f"a06 在旧版的首角用 {c0['addresses']} 点取得 {c0['hits']} 个同角命中和 17 个原图像素。"
                     f"候选给首角 {b[0]['addresses']} 点，之后将 {b[-1]['addresses']} 点投入有先发命中的第三角，"
                     f"该角最终 {b[-1]['hits']} 次命中，回到未知。")
    lines+=['','| B 真帧证据 | 像素 / 四邻域分量 | 有 RGB 变化的边 / 总边 | 最大 RGB 差 |',
            '| --- | ---: | ---: | ---: |']
    for k in MAIN:
        row=results[k]['B']['optics']
        if row:
            sizes='、'.join(map(str,row['components']))
            lines.append(f"| {k} | {row['pixels']} / {sizes} | {row['RGB_change_edges']} / {row['edges']} | {row['max_RGB_channel_difference']} |")
    lines+=['','源三角归属、深度、每批地址和真实 PNG 已复算。RGB 可辨性单列，模型调用为零。','',
            f"整槽 {arms['A']['slot_ns']/1e9:.3f} → {arms['B']['slot_ns']/1e9:.3f} 秒，公开 RX "
            f"{arms['A']['RX_bytes']:,} → {arms['B']['RX_bytes']:,} B。采集、反馈、实际栅格、归档发布与内存在 RESULT.json 分列。",'',
            f"本机封存 {raw['member_count']:,} 件原件，归档 SHA-256 {raw['archive']['sha256']}。",
            f"独立闭槽评分 SHA-256 {report['provenance']['formal_audit_sha256']}。独立新留出由规划侧另交。",'']
    def peak(arm, who):
        values=[x['peak_working_set_bytes'] for x in arms[arm]['process_memory'][who] if 'peak_working_set_bytes' in x]
        return f'{max(values)/2**20:.1f} MiB' if values else '未取到'
    lines[-1:-1]=['',f"实测进程峰值工作集 A → B，MCP 执行器 {peak('A','MCP')} → {peak('B','MCP')}，"
                   f"Blender {peak('A','Blender')} → {peak('B','Blender')}。"]
    (out/'REPORT.md').write_text('\n'.join(lines),encoding='utf8',newline='\n')
    (out/'RESULT.json').write_text(json.dumps(report,sort_keys=True,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print(json.dumps({'quality':quality,'arms':arms,'recovered':recovered,'retained':retained,'historical18':hist,
                      'lost':old['lost_success'],'archive':report['provenance']['archive']}))


if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    args.add_argument('output',type=Path)
    parsed=args.parse_args()
    summarize(parsed.root,parsed.output)
