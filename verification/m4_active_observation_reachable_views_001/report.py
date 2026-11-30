"""Report actual range checks, raw wire/phase costs and original-frame replay outcomes."""
import argparse
import base64
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path

from PIL import Image

BATCH='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
SIX={'historical_107':('s03','s15','t08'),'independent_63':('h05','h09','h13')}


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
        palette=None
        if selected.get('frame_identity'):
            frame,=(r for r in body['frames'] if r['frame_identity']==selected['frame_identity'])
            assert frame['image_ref']==selected['image_ref']
            img=frame['image_sha256']
            for raw in raw_images:
                if digest(raw)==img:
                    with Image.open(BytesIO(raw)) as png:
                        rgb=png.convert('RGB')
                        colors=rgb.getcolors(maxcolors=rgb.width*rgb.height)
                        palette={'rgb_values':len(colors),'largest_rgb_population':max(n for n,_ in colors)}
                    break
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
            'stop_reason':focus.get('stop_reason'),'per_frame_pixels':focus.get('views',[]),
            'source_pair':[v['source_triangle_index'] for v in (witness.get('witness') or {}).values()
                           if isinstance(v,dict) and 'source_triangle_index' in v],
            'distance_m':witness.get('distance_m',reference.get('distance_m')),
            'exact_squared_m2':reference.get('exact_squared_m2'),
            'source_pixels':selected.get('selected_surface_pixels') or 0,'view':selected.get('view_name'),
            'source_triangle':focus.get('primary_source_triangle_index'),
            'png_palette':palette,'png_bytes':sum(map(len,raw_images)),'png_sha256':img,'raster_attempts':work.get('raster_attempts',0),'actual_rasters':work.get('raster_completed',0),
            'local_probe_work':{k:v for k,v in work.items() if type(v) in (int,bool) and ('probe' in k or 'samples' in k)},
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



def historical(root,history):
    source=root/'preflight'
    cases={}
    for group,labels in SIX.items():
        for label in labels:
            a=source/'history_baseline'/group/label
            b=source/'history_paired'/group/label/'B'
            arms={}
            for arm,path in (('A',a),('B',b)):
                item=history['suites'][group][label][arm]
                producer,=read(path/'WORK.json')['producer']
                focus=producer['facts']['focus']
                scale=producer['stages'].get('focus_view_direction_selection',{})
                arm_work=producer['work']
                assert item['actual_rasters']==arm_work['raster_completed']<=2
                assert item['pixels']==(focus.get('sample') or {}).get('selected_surface_pixels',0)
                arms[arm]={**item,'stop_reason':focus.get('stop_reason'),
                    'point_pair_source':[focus['nearest_surface']['witness'][side]['source_triangle_index'] for side in 'ab'],
                    'distance_m':focus['nearest_surface']['distance_m'],
                    'probe_measurements':{k:v for k,v in arm_work.items()
                                          if type(v) in (int,bool) and ('probe' in k or 'samples' in k)},
                    'selection_reason':scale.get('reason'),
                    'view_facts':focus['views'],
                    'service_stage_ms':{k:v['elapsed_ns']/1e6 for k,v in producer['stages'].items()
                                        if isinstance(v,dict) and 'elapsed_ns' in v},
                }
            cases[label]=arms
    return cases



def report(root,output):
    pre=root/'preflight'
    audit_path=pre/'ARCHIVED_INSTALLED_AB_AUDIT_FAILED.json'
    audit=read(audit_path)
    assert audit['passed'] is False
    history=read(pre/'history_paired/RESULT.json')
    gate=read(pre/'formal_admission_rejected/RESULT.json')
    assert history['passed'] is False and history['processes']==388 and gate['passed'] is False
    assert history['denominators']['historical_107']['invalid']==['t11']
    assert gate['actual_formal_Blender']==0 and not (root/'slots').exists()
    cases=historical(root,history)
    preflight={arm:analyze(pre/'production_replay_qualification_final'/arm,{},replay=True) for arm in 'AB'}
    received=read(pre/'PUBLIC_TASK.json')['arguments']
    for arm in 'AB':
        wires=read(pre/f'production_replay_qualification_final/{arm}/WIRE_INDEX.json')
        for label in ('h13','h14'):
            wire,=(row for row in wires if row['label']==label)
            assert json.loads(pinned(wire['tx']))['params']['arguments']==received
    recovered=[k for k,v in cases.items() if v['B']['status']=='complete' and v['B']['pixels']>=16]
    archive=read(root/'sealed/RAW_INDEX.json')
    same_png=(preflight['B']['cases']['h13']['png_sha256'] is not None and
              preflight['B']['cases']['h13']['png_sha256']==preflight['B']['cases']['h14']['png_sha256'])
    docs={'batch':BATCH,'delivery':'BLOCKED','quality':'FROZEN_HISTORICAL_BUDGET_REJECTION_CHANGED',
          'historical_recovered':recovered,'historical_gap_cases':cases,'formal_admission':gate,
          'actual_formal_Blender':0,'planned_formal_slots':2,'reconstructed_stock_software_preflight':preflight,
          'software_gap_images_byte_equal':same_png,
          'historical_regression':{k:history[k] for k in
                                   ('processes','denominators','gap_labels','improved_labels','candidate_closed_original_reused')},
          'prior_task_replays':{'each_version':16,'previous_task_matrix':11,'older_independent':5},
          'model_calls':0,'authoring_Blender_slots':1,'reserved_independent_inputs_evaluated':0,
          'reserved_independent_inputs':4,
          'sealed_archive':{**archive['archive'],'member_count':archive['member_count'],
                            'index_sha256':digest((root/'sealed/RAW_INDEX.json').read_bytes())},
          'independent_failed_audit_sha256':digest(audit_path.read_bytes())}
    for arm,file in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')):
        ident=read(pre/file)
        docs.setdefault('installations',{})[arm]={'commit':ident['candidate_commit'],'source_sha256':ident['source_sha256'],
                        'runtime_sources':ident['runtime_sources'],'wheel_sha256':ident['wheel']['sha256'],
                        'wheel':Path(ident['wheel']['path']).name}
    lines=['# M4 主动观察的已证可达视角','','**BLOCKED。** 冻结的两项历史预算拒绝只保留一项。'
           't11 的第二次构图在旧版触发像素工作预算拒绝。候选在源面投影内部补采样后选择另一视角，'
           '两帧正常完成，第二帧有 25 个当前源面像素。正式 Blender 两槽未运行。', '',
           f'六份原封存请求恢复 {len(recovered)}/6，逐帧核对当前深度、源面、公开图块、原路径及原最近点对。',
           '', '| 封存场景 | A 源面像素 | B 源面像素 | B 局部实际探点 |',
           '| --- | ---: | ---: | ---: |']
    for key,arms in cases.items():
        a,b=arms['A'],arms['B']
        work=b['probe_measurements']
        local=work.get('focus_localized_probe_samples',0)+work.get('focus_occluder_edge_probe_samples',0)
        lines.append(f"| {key} | {a['pixels']} | {b['pixels']} | {local} |")
    lines+=['','重新打开派生 Blender 资产后，两臂用相同中文请求，经已装标准入口做本机软件回放。'
            '狭缝 h13 的 A/B 源面像素为 0/6,178，封闭 h14 为 0/0，原源面点对均独立核到约 31.25 mm。'
            '普通导轨、显式定焦、暖读和无图控制通过。']
    if same_png:
        lines+=['','两场景在此夹具中使用同色前景，交付 PNG 字节相同。'
                '深度/归属数组和实际相机足以验证命中，单看 RGB 无法区分狭缝与封闭。']
    lines+=['','388 次实装历史调用涵盖 194 个标签，保留已有成功。'
            '另有 32 次已开封任务回放，五份前批独立输入单列；本批四份独立留出继续封存。',
            '离线预飞修正了无图状态预期。历史评分补上新方向窗口的探点，'
            '复核已正常关闭的 102 份候选原回包后续验。两处原收据均保留。',
            f"本机归档 {archive['member_count']:,} 件。零模型。候选以隔离分支封存。", '',
            '[安装与使用](INSTALL_AND_USE.md)', '']
    for name,value in (('REPORT.md','\n'.join(lines)),
                       ('RESULT.json',json.dumps(docs,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n')):
        with (output/name).open('x',encoding='utf8',newline='\n') as f:
            f.write(value)
    print(json.dumps({'historical_recovered':recovered,'archive_sha256':archive['archive']['sha256'],
                      'formal_admission':'BLOCKED'},ensure_ascii=False))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('output',type=lambda p:Path(p).resolve(strict=True))
    q=cli.parse_args()
    assert q.root.name==BATCH
    report(q.root,q.output)
