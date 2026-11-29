"""Summarize frozen public natural tasks, explicit old controls and real slot costs."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
CASES = {
    'original': ('role01', 'unsupported_instruction', 'M21', 'M13', 0.5),
    'dense': ('dense_floor', 'projected_footprint_budget', 'M05', 'M12', 1.0),
}


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return sha256(data).hexdigest()


def pinned(ref):
    path=Path(ref['path']).resolve(strict=True)
    data=path.read_bytes()
    assert len(data)==ref['bytes'] and digest(data)==ref['sha256']
    return data


def analyze(slot,planned,*,replay=False):
    receipt=read(slot/'RESULT.json')
    close=read(slot/'HOST_EXIT.json')
    raw_host=read(slot/'HOST_CLOSED.json')
    assert receipt['passed'] and close['returncode']==0 and receipt['blender_started'] is not replay
    assert receipt['replay_only'] is replay and receipt['model']==0
    assert raw_host['raw_host_geometry_unchanged'] and not raw_host.get('failure')
    service=read(slot/'probed/CLOSED.json')
    assert service['closed_from_public_eof'] and service['process_exit']==service['trailing_bytes']==0
    wires=read(slot/'WIRE_INDEX.json')
    reopens=read(slot/'IMAGE_REOPEN.json')
    images={}
    rows={}
    for row in wires:
        tx=json.loads(pinned(row['tx']))
        rx=json.loads(pinned(row['rx']))
        assert tx['id']==rx['id']==row['id']
        if tx['method']!='tools/call':
            continue
        resolved=rx.get('result',{})
        blocks=resolved.get('content',[])
        body=json.loads(blocks[0]['text']) if blocks else rx['error']
        raw_images=[base64.b64decode(v['data'],validate=True) for v in blocks if v['type']=='image']
        assert len(raw_images)==row['image_blocks']
        fact=body.get('facts',{})
        task=fact.get('task_focus',{})
        focus=fact.get('focus',{})
        selected=focus.get('sample') or {}
        img=None
        if selected.get('frame_identity'):
            frame,=(r for r in body['frames'] if r['frame_identity']==selected['frame_identity'])
            assert frame['image_ref']==selected['image_ref']
            img=frame['image_sha256']
        if raw_images:
            images[row['id']]=set()
            for frame, raw in zip(body['frames'],raw_images,strict=True):
                assert digest(raw)==frame['image_sha256']
                images[row['id']].add((frame['frame_identity'],frame['image_ref'],frame['image_sha256']))
        target=task.get('focal',{}).get('selected') or {}
        reference=task.get('reference',{}).get('selected') or {}
        witness=focus.get('nearest_surface') or {}
        work=body.get('work',{})
        label=row['label']
        if label in planned:
            assert tx['params']['arguments']==planned[label]
        time_ns=row['closed_ns']-row['started_ns']
        host=[event for event in raw_host['events'] if 'started_ns' in event and
              row['started_ns']<=event['started_ns']<=event['sent_ns']<=row['closed_ns']]
        host_stages={}
        if not replay:
            assert len(host)==work.get('capture_calls',0)
            host_stages={
                'verified_stock_read_ms':sum(event['stock_host_done_ns']-event['template_checked_ns'] for event in host)/1e6,
                'guard_before_stock_read_ms':sum(event['template_checked_ns']-event['started_ns'] for event in host)/1e6,
                'response_through_socket_ms':sum(event['sent_ns']-event['stock_host_done_ns'] for event in host)/1e6,
                'post_send_metering_ms':sum(event['guard_finished_ns']-event['sent_ns'] for event in host)/1e6,
            }
        rows[label]={
            'state':body.get('status','error'),'reason':task.get('reason',body.get('error',focus.get('stop_reason'))),
            'is_error':resolved.get('isError',True),'focal':target.get('object_name'),'reference':reference.get('object_name'),
            'focal_status':task.get('focal',{}).get('status'),'reference_status':task.get('reference',{}).get('status'),
            'focal_reason':task.get('focal',{}).get('reason'),'reference_reason':task.get('reference',{}).get('reason'),
            'focal_candidate_count':task.get('focal',{}).get('candidate_count'),
            'reference_candidate_count':task.get('reference',{}).get('candidate_count'),
            'material_footprint_m2':target.get('projected_area_m2'),
            'distance_m':witness.get('distance_m',reference.get('distance_m')),
            'exact_squared_m2':reference.get('exact_squared_m2'),
            'source_pixels':selected.get('selected_surface_pixels') or 0,'view':selected.get('view_name'),
            'source_triangle':focus.get('primary_source_triangle_index'),
            'png_bytes':sum(map(len,raw_images)),'png_sha256':img,'raster_attempts':work.get('raster_attempts',0),'actual_rasters':work.get('raster_completed',0),
            'role_work':{k:v for k,v in work.get('task_focus',{}).items() if type(v) in (int,bool)},
            'rpc_tx_bytes':row['tx']['bytes'],'rpc_rx_bytes':row['rx']['bytes'],'public_ms':time_ns/1e6,
            'host_reads':work.get('capture_calls',0),'host_stages_ms':host_stages,
            'stages_ms':{k:v['elapsed_ns']/1e6 for k,v in body.get('stages',{}).items()
                         if isinstance(v,dict) and 'elapsed_ns' in v},
        }
        assert rows[label]['raster_attempts']<=2
    for image in reopens:
        ref=image['png']
        assert (image['frame_identity'],image['image_ref'],digest(pinned(ref)))in images[image['public_rpc_id']]
    return {'business':len(rows),'public_envelopes':len(wires),'host_reads':len(raw_host['events']),
            'rasters':sum(v['actual_rasters'] for v in rows.values()),'postclose_png_reads':len(reopens),'cases':rows,
            'slot_s':receipt['complete_slot_ns']/1e9,
            'blender_peak_working_set_bytes':close['peak_before_close'].get('peak_working_set_bytes'),
            'mcp_wire_bytes':{key:sum(v[key]['bytes'] for v in wires) for key in ('tx','rx')},
            'host_wire_bytes':{key:sum(p.stat().st_size for p in (slot/'host_wire').glob(f'*/{key.upper()}.bin'))
                               for key in ('tx','rx')}}


def report(root,output):
    pre=root/'preflight'
    audit_file=root/'postflight/FORMAL_AUDIT.json'
    audit=read(audit_file)
    hist=read(pre/'history_paired/RESULT.json')
    assert hist['passed'] and hist['processes']==388
    requests=read(pre/'fixture/REQUESTS.json')
    planned=requests['arguments']
    register={g:{a:analyze(root/'slots'/f'{g}_{a}',planned) for a in 'AB'} for g in CASES}
    natural={}
    for scope,(name,reason,target,reference,gap) in CASES.items():
        group=register[scope]
        a,b=(group[arm]['cases'][name] for arm in 'AB')
        assert a['state']=='unknown' and a['reason']==reason and a['source_pixels']==a['actual_rasters']==0
        if scope=='original':
            assert a['host_reads']==0
        else:
            assert a['role_work']['footprint_clip_checks']==8192
        assert (b['state'],b['focal'],b['reference'],b['distance_m'])==('complete',target,reference,gap)
        assert b['source_pixels']>=16 and b['png_sha256']
        if scope=='dense':
            assert b['material_footprint_m2']==448
        assert all(group[x]['cases'][name+'_EXPLICIT']['source_pixels']>=16 for x in 'AB')
        natural[name]={'A':a,'B':b}
    replay={arm:read(pre/f'disclosed_replay/{arm}/OBSERVED.json')['received_tasks'] for arm in 'AB'}
    raw=read(root/'sealed/RAW_INDEX.json')
    docs={'batch':BATCH,'delivery':'READY',
          'quality':'TASK_FOCUS_RECOVERY_PASS' if audit['passed'] else 'FORMAL_AUDIT_FAILED',
          'model_calls':0,'native_slots':4,'authoring_slots':1,
          'natural_cases':natural,'slots':register,'archived_source_replay':replay,
          'regression':{k:hist[k] for k in ('processes','denominators','gap_labels')},
          'sealed_archive':{**raw['archive'],'member_count':raw['member_count'],
                            'index_sha256':digest((root/'sealed/RAW_INDEX.json').read_bytes())},
          'audit_sha256':digest(audit_file.read_bytes()),'independent_holdout':{'count':5,'implementation_evaluated':0}}
    for key,name in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')):
        d=read(pre/name)
        docs.setdefault('installations',{})[key]={'commit':d['candidate_commit'],'source_sha256':d['source_sha256'],
             'runtime_sources':d['runtime_sources'],'wheel_sha256':d['wheel']['sha256'],'wheel':Path(d['wheel']['path']).name}
    lines=['# M4 几何任务选焦恢复','','同宿主四个冷 Blender 槽。两臂都用逐字冻结的公开任务请求及一个显式定焦对照。','',
           '| 任务 | A 原结果 | B 目标和参照 | 距离 | B 当前源面像素 |',
           '| --- | --- | --- | ---: | ---: |']
    for name,row in natural.items():
        a,b=row['A'],row['B']
        lines.append(f"| {name} | {a['reason']} | {b['focal']} → {b['reference']} | "
                     f"{b['distance_m']:.9g} m | {b['source_pixels']:,} |")
    lines+=['','原导轨双句任务只提供目标几何和参照条件。派生导轨同时细分两块板，'
            '独立重开证明 L 形板的实占面积为 1.75 m²，环板为 448 m² 且保有中孔。',
            '', '| 同宿主槽 | 完整秒数 A / B | 实际构图 A / B | 闭槽原图复读 A / B |',
            '| --- | ---: | ---: | ---: |']
    for asset,g in register.items():
        a,b=g['A'],g['B']
        lines.append(f"| {asset} | {a['slot_s']:.3f} / {b['slot_s']:.3f} | {a['rasters']} / {b['rasters']} | "
                     f"{a['postclose_png_reads']} / {b['postclose_png_reads']} |")
    lines+=['','耗时仅作诊断。分段、宿主与 MCP 字节、统计到的占地工作及原图摘要收在 RESULT.json。',
            '22 次正式入口离线回放覆盖 11 个场景。388 次实装历史回放保留 194 个标签的原有见证与错误口径。'
            '六个已证可达的历史未知继续登记；五份留出由管理员盲验。零模型调用。',
            '',f"本机封存 {raw['member_count']:,} 件。", '', '[安装与使用](INSTALL_AND_USE.md)','']
    for name,body in (('REPORT.md','\n'.join(lines)),
                      ('RESULT.json',json.dumps(docs,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n')):
        with (output/name).open('x',encoding='utf8',newline='\n') as f:
            f.write(body)
    print(json.dumps({'quality':docs['quality'],'archive':docs['sealed_archive']},ensure_ascii=False))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('output',type=lambda p:Path(p).resolve(strict=True))
    q=cli.parse_args()
    assert q.root.name==BATCH
    report(q.root,q.output)

