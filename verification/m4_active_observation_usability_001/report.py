"""Summarize the closed native and public production observation evidence."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path

EASY=('EASY_DEFAULT','EASY_AUTO','EASY_SOURCE','EASY_NORMAL','EASY_TASK_REF','EASY_NEAREST')
TASK=('p05s','p05w','ROTATED_OPEN','CLOSED')
RECOVERED=TASK[:2]


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return sha256(data).hexdigest()


def bound(record):
    path=Path(record['path']).resolve(strict=True)
    data=path.read_bytes()
    assert len(data)==record['bytes'] and sha(data)==record['sha256']
    return path,data


def measure(slot, *, software=False):
    result=read(slot/'RESULT.json')
    assert result['passed'] and result['blender_started'] is not software and result['replay_only'] is software
    assert result['actual_business_calls']==21 and result['public_wire_calls']==25 and result['model']==0
    host=read(slot/'HOST_EXIT.json')
    assert host['returncode']==0 and host['read_only_close']['raw_host_geometry_unchanged']
    closures={k:read(slot/k/'CLOSED.json') for k in ('ordinary','probed')}
    assert all(v['process_exit']==0 and v['closed_from_public_eof'] for v in closures.values())
    wire=read(slot/'WIRE_INDEX.json')
    cases, originals={},{}
    for row in wire:
        request=json.loads(bound(row['tx'])[1])
        response=json.loads(bound(row['rx'])[1])
        assert request['id']==response['id']==row['id']
        if row['method']!='tools/call':
            continue
        blocks=response.get('result',{}).get('content',[])
        body=json.loads(blocks[0]['text']) if blocks else response.get('error',{})
        images=[base64.b64decode(b['data'],validate=True) for b in blocks if b['type']=='image']
        assert len(images)==row['image_blocks']
        focus=body.get('facts',{}).get('focus',{})
        sample=focus.get('sample') or {}
        frame=None
        if sample.get('frame_identity') is not None:
            frame,=(f for f in body['frames'] if f['frame_identity']==sample['frame_identity'])
            assert len(images)==1 and sha(images[0])==frame['image_sha256']
            originals[row['id']]=(images[0],frame['frame_identity'],frame['image_ref'])
        work=body.get('work',{})
        fresh=work.get('raster_attempts',body.get('image_delivery',{}).get('new_raster_attempts',0))
        probes=work.get('focus_localized_probe_samples',0)+work.get('focus_occluder_edge_probe_samples',0)
        assert (not focus or 0<=fresh<=2) and 0<=probes<=64
        cases[row['label']]={'status':body.get('status','error'),'observation_status':body.get('observation_status'),
              'reason':body.get('error',focus.get('stop_reason')),'pixels':sample.get('selected_surface_pixels'),
              'view':sample.get('view_name'),'new_rasters':fresh,'new_local_probes':probes,
              'basic_probes':work.get('focus_view_probe_samples',0),
              'new_continuation_probes':work.get('focus_occluder_continuation_probe_samples',0),
              'PNG_sha256':frame and frame['image_sha256'],'source_triangle':focus.get('primary_source_triangle_index'),
              'distance_m':(focus.get('nearest_surface') or {}).get('distance_m'),
              'RTT_ms':(row['closed_ns']-row['started_ns'])/1e6,'tx_bytes':row['tx']['bytes'],'rx_bytes':row['rx']['bytes'],
              'stages_ms':{k:v['elapsed_ns']/1e6 for k,v in body.get('stages',{}).items()
                           if isinstance(v,dict) and 'elapsed_ns' in v}}
    assert tuple(cases)==tuple(result['actual_business_labels'])
    reopens=read(slot/'IMAGE_REOPEN.json')
    for row in reopens:
        path,raw=bound(row['png'])
        assert path.is_relative_to(slot.resolve())
        assert (raw,row['frame_identity'],row['image_ref'])==originals[row['public_rpc_id']]
        assert row['closed_slot_reopened_ns']>=max(v['closed_ns'] for v in closures.values())
    assert len(reopens)==result['originals_reopened']==6
    assert len(read(slot/'DISCOVERY_BINDINGS.json'))==5
    trace=read(slot/'private_returns/PROFILE_CLOSE.json')
    assert not trace['failures']
    mem=lambda x:{k:x[k] for k in ('peak_working_set_bytes','private_bytes') if k in x}
    return {'cases':cases,'business':21,'public_exchanges':25,'wall_s':result['complete_slot_ns']/1e9,
            'rasters':sum(v['new_rasters'] for v in cases.values()),'closed_original_pngs':len(reopens),
            'public_bytes':{k:sum(v[k]['bytes'] for v in wire) for k in ('tx','rx')},
            'tcp_bytes':{k:sum(f.stat().st_size for f in (slot/'host_wire').glob(f'*/{k}.bin')) for k in ('TX','RX')},
            'tcp_exchanges':len(list((slot/'host_wire').glob('*/RX.bin'))),
            'passive_copy_ms':trace['elapsed_writes_ns']/1e6,
            'memory':{**{k:mem(v['peak']) for k,v in closures.items()},'Blender':mem(host['peak_before_close'])}}


def render(root,out, *, recovery=False):
    ap=root/'postflight/FORMAL_AUDIT.json'
    assert read(ap)['passed']
    hp=root/'preflight/installed_regression_final/RESULT.json'
    h=read(hp)
    assert h['passed'] and h['processes']==200 and h['p05_recovered']
    s=read(root/'sealed/RAW_INDEX.json')
    groups={arm:measure(root/('slots_recovery' if recovery else 'slots')/arm) for arm in 'AB'}
    a,b=(groups[arm]['cases'] for arm in 'AB')
    assert all(v['rasters']==13 for v in groups.values())
    assert all(a[k]['status']=='unknown' and a[k]['pixels']==0 and b[k]['status']=='complete' and b[k]['pixels']>=16
               for k in RECOVERED)
    assert a['ROTATED_OPEN']['PNG_sha256']==b['ROTATED_OPEN']['PNG_sha256']
    assert a['CLOSED']['status']==b['CLOSED']['status']=='unknown' and a['CLOSED']['pixels']==b['CLOSED']['pixels']==0
    for c in (a,b):
        assert c['EASY_DEFAULT']['observation_status']=='no_supported_regions'
        assert all(c[k]['status']=='complete' and c[k]['new_rasters']==1 and c[k]['view']=='SCENE' for k in EASY[1:])
        assert c['EASY_INVALID']['reason']=='object_not_found' and c['EASY_RECOVERY']['status']=='predicted'
        assert c['p05w_STALE_REF']['reason']=='source_region_ref_document_epoch_changed'
        assert c['p05s_REF_CURRENT']['status']=='complete'
        assert all(c[k]['new_rasters']==0 for k in ('p05s_WARM','p05s_NO_IMAGE','p05s_REF_CURRENT','EASY_RECOVERY'))
    installs={}
    for arm,name in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')):
        d=read(root/'preflight'/name)
        p=read(root/'preflight/packaged_cli/verified'/arm/'RESULT.json')
        assert p['passed'] and p['source_sha256']==d['source_sha256']
        installs[arm]={'commit':d['candidate_commit'],'source_sha256':d['source_sha256'],'sources':d['runtime_sources'],
                       'wheel_sha256':d['wheel']['sha256'],'wheel':Path(d['wheel']['path']).name,'console_verified':True}
    archive={**s['archive'],'member_count':s['member_count'],'index_sha256':sha((root/'sealed/RAW_INDEX.json').read_bytes())}
    value={'execution':'READY','quality':'IMPLEMENTATION_PASS_PENDING_BLIND','installs':installs,
           'formal':groups,'Blender':2,'model_calls':0,'history':{k:v for k,v in h.items() if k!='cases'},
           'archive':archive,'formal_audit_sha256':sha(ap.read_bytes()),
           'initial_pre_ready_blender_failures':int(recovery),'total_native_starts':2+int(recovery)}
    lines=['# M4 主动观察使用验收','',
           '实施验收通过，独立留出待复核。每臂一个真实冷 Blender、25 条公开交互、21 次业务、13 次实际构图。','',
           '| 默认安装下实际调用 | 结果 |','| --- | --- |',
           '| 概览与目录 | 易例没有支持的矩形区域，概览返回 unknown / no_supported_regions；目录返回当前对象 ID |',
           '| 自动、指定源面、指定法向、含参照任务区、整件最近表面 | 五次分别取得原视角 SCENE 图并首眼停止 |',
           '| 回读、拒绝与恢复 | 各六张原图闭槽同 SHA；暖读、显式无图及当前区域引用续测零新图；未知对象与旧代引用拒绝后均可继续 |','',
           '| 开口与遮挡 | 目标像素 A → B | B 总追加探测 | 公开往返 A → B（ms） |',
           '| --- | ---: | ---: | ---: |']
    for k in TASK:
        lines.append(f"| {k} | {a[k]['pixels']} → {b[k]['pixels']} | {b[k]['new_local_probes']} | {a[k]['RTT_ms']:.3f} → {b[k]['RTT_ms']:.3f} |")
    lines+=['','实际生产入口和同一原回包的被动内部记录合并用于取景因果见证。插件几何与原图交付已测试，模型自然消费和桌面默认安装单列为未测。','',
            f"整槽 {groups['A']['wall_s']:.3f} → {groups['B']['wall_s']:.3f} s，耗时含独立进程启动和关闭。",
            f"200 条实装回归保留历史 62 成功、2 个预算拒绝。原件 {archive['member_count']:,} 件，ZIP SHA-256 {archive['sha256']}。",'',
            '[安装与调用实例](INSTALL_AND_USE.md)','']
    if recovery:
        lines.extend(['','保留首次基线启动失败。Blender 内嵌解释器缺 Pillow，验收宿主误导入包初始化，握手前退出。由冻结计划许可的一次窄修只改变验收接线，正式恢复 A/B 使用同一候选 wheel。'])
    with (out/'RESULT.json').open('x',encoding='utf8',newline='\n') as f:
        json.dump(value,f,indent=2,allow_nan=False,ensure_ascii=False,sort_keys=True)
        f.write('\n')
    assert read(out/'RESULT.json')==value
    with (out/'REPORT.md').open('x',encoding='utf8',newline='\n') as f:
        f.write('\n'.join(lines))
    print(json.dumps({'passed':True,'archive':archive,'outcomes':{k:b[k]['pixels'] for k in TASK}}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('out',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('--recovery',action='store_true')
    a=p.parse_args()
    render(a.root,a.out,recovery=a.recovery)

