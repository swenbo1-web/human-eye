"""Summarize frozen public natural tasks, explicit old controls and real slot costs."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001'
ASSETS=('rail','assembly')
OLD_REJECTION='active_observation accepts visual observation without instruction, pair, goal or scene_delta'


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
            assert len(raw_images)==1 and digest(raw_images[0])==frame['image_sha256']
            images[row['id']]=(frame['frame_identity'],frame['image_ref'],frame['image_sha256'])
            img=frame['image_sha256']
        target=task.get('focal',{}).get('selected') or {}
        reference=task.get('reference',{}).get('selected') or {}
        witness=focus.get('nearest_surface') or {}
        work=body.get('work',{})
        label=row['label']
        if label in planned:
            assert tx['params']['arguments']==planned[label]['arguments']
        time_ns=row['closed_ns']-row['started_ns']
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
            'png_bytes':sum(map(len,raw_images)),'png_sha256':img,'raster_attempts':work.get('raster_attempts',0),
            'role_work':{k:v for k,v in work.get('task_focus',{}).items() if type(v) in (int,bool)},
            'rpc_tx_bytes':row['tx']['bytes'],'rpc_rx_bytes':row['rx']['bytes'],'public_ms':time_ns/1e6,
            'host_reads':None if replay else sum(row['started_ns']<=event['started_ns']<=event['sent_ns']<=row['closed_ns']
                             for event in raw_host['events']),
            'stages_ms':{k:v['elapsed_ns']/1e6 for k,v in body.get('stages',{}).items()
                         if isinstance(v,dict) and 'elapsed_ns' in v},
        }
        assert rows[label]['raster_attempts']<=2
    for image in reopens:
        ref=image['png']
        assert (image['frame_identity'],image['image_ref'],digest(pinned(ref)))==images[image['public_rpc_id']]
    return {'business':len(rows),'public_envelopes':len(wires),'host_reads':len(raw_host['events']),
            'rasters':sum(v['raster_attempts'] for v in rows.values()),'postclose_png_reads':len(reopens),'cases':rows,
            'slot_s':receipt['complete_slot_ns']/1e9,
            'blender_peak_working_set_bytes':close['peak_before_close'].get('peak_working_set_bytes'),
            'mcp_wire_bytes':{key:sum(v[key]['bytes'] for v in wires) for key in ('tx','rx')},
            'host_wire_bytes':{key:sum(p.stat().st_size for p in (slot/'host_wire').glob(f'*/{key.upper()}.bin'))
                               for key in ('tx','rx')}}


def report(root,output):
    pre=root/'preflight'
    audit_file=root/'postflight/FORMAL_AUDIT.json'
    audit=read(audit_file)
    assert audit['passed']
    hist=read(pre/'history_paired/RESULT.json')
    assert hist['passed'] and hist['processes']==388
    tasks=read(pre/'TASK_MATRIX.json')['cases']
    register={g:{a:analyze(root/'slots'/f'{g}_{a}',tasks) for a in 'AB'} for g in ASSETS}
    natural={}
    for name,spec in tasks.items():
        group=register[spec['asset']]
        a,b=(group[arm]['cases'][name] for arm in 'AB')
        assert a['is_error'] and a['reason']==OLD_REJECTION and a['host_reads']==a['source_pixels']==0
        positive=spec['expected']['status']=='resolved'
        if positive:
            expected=spec['expected']
            assert b['state']=='complete' and b['source_pixels']>=16 and b['png_sha256']
            assert b['focal']==expected['target'] and b['reference'] in expected['winners']
            assert b['exact_squared_m2']==expected['distance_squared_m2']
            assert group['A']['cases'][name+'_EXPLICIT']['source_pixels']>=16
        else:
            assert b['state']=='unknown' and b['png_sha256'] is None and b['source_pixels']==0 and not b['reference']
            if spec['expected']['status']=='unmatched_reference':
                assert b['reason']=='unmatched_reference' and b['reference_candidate_count']==0
            else:
                assert not b['focal']
        natural[name]={'expected_resolution':spec['expected']['status'],'A':a,'B':b}
    raw=read(root/'sealed/RAW_INDEX.json')
    docs={'batch':BATCH,'delivery':'READY','quality':'TASK_TO_FOCUS_PASS','model_calls':0,'native_slots':4,
          'natural_cases':natural,'slots':register,
          'regression':{k:hist[k] for k in ('processes','denominators','gap_labels')},
          'sealed_archive':{**raw['archive'],'member_count':raw['member_count']},
          'audit_sha256':digest(audit_file.read_bytes()),'independent_holdout':{'count':4,'implementation_evaluated':0}}
    for key,name in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')):
        d=read(pre/name)
        docs.setdefault('installations',{})[key]={'commit':d['candidate_commit'],'source_sha256':d['source_sha256'],
             'runtime_sources':d['runtime_sources'],'wheel_sha256':d['wheel']['sha256'],'wheel':Path(d['wheel']['path']).name}
    lines=['# M4 从几何任务选择观察对象','',
           '工程验收通过。三个可解任务在真实 Blender 中依据原文字完成角色选择和取证，两个阴性保留具体失败原因。',
           '', '| 任务 | 候选目标与参照 | 最近表面距离 | 当前源面像素 |',
           '| --- | --- | ---: | ---: |']
    for name,row in natural.items():
        v=row['B']
        association=' → '.join((v['focal'],v['reference'])) if v['focal'] and v['reference'] else (v['focal_reason'] or v['reference_reason'] or v['reason'])
        gap=f"{v['distance_m']:.9g} m" if v['distance_m'] is not None else ''
        lines.append(f"| {name} | {association} | {gap} | {v['source_pixels']:,} |")
    lines+=['','旧版在连接宿主前拒绝五条任务字样。三个可解任务另有旧版显式定焦对照，保留实际原图和点对。',
            '导轨中外包为 2×2×0 m 的 L 形板实际占地 1.75 m²。按实际占地选择的另一块板为 448 m²。',
            '', '| 同宿主槽 | 冷 A/B 完整秒数 | 真实构图 A/B | 闭槽图复读 A/B |',
            '| --- | ---: | ---: | ---: |']
    for asset,g in register.items():
        a,b=g['A'],g['B']
        lines.append(f"| {asset} | {a['slot_s']:.3f} / {b['slot_s']:.3f} | {a['rasters']} / {b['rasters']} | "
                     f"{a['postclose_png_reads']} / {b['postclose_png_reads']} |")
    lines+=['','完整时间用于诊断实际流程。两臂的任务入口行为不同，构图和传输按原调用分别计量。',
            f"388 次隔离实装回放保留既有见证和预算拒绝。原六个已证可达的历史未知继续登记。"
            f"本机归档 {raw['member_count']:,} 件。零模型，四个独立盲例待管理员验收。",
            '', '[安装与使用](INSTALL_AND_USE.md)','']
    for name,body in (('REPORT.md','\n'.join(lines)),
                      ('RESULT.json',json.dumps(docs,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n')):
        with (output/name).open('x',encoding='utf8',newline='\n') as f: f.write(body)
    print(json.dumps({'quality':docs['quality'],'archive':docs['sealed_archive']},ensure_ascii=False))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('output',type=lambda p:Path(p).resolve(strict=True))
    q=cli.parse_args()
    assert q.root.name==BATCH
    report(q.root,q.output)

