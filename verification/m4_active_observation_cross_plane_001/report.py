"""Summarize closed production CLI and physically validated native capture evidence."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'
TASK=('q02s','q02w','q03s','q03w','q05s','q05w','CLOSED')
MISSED_BEFORE=('q02s','q02w','q03w','q05s','q05w')
OLD_GAPS=('s03','s15','t08')


def read(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return sha256(raw).hexdigest()


def original(pin):
    path=Path(pin['path']).resolve(strict=True)
    raw=path.read_bytes()
    assert len(raw)==pin['bytes'] and sha(raw)==pin['sha256']
    return raw


def details(directory, *, replay=False):
    rc=read(directory/'RESULT.json')
    assert rc['passed'] and rc['blender_started'] is not replay and rc['replay_only'] is replay and rc['model']==0
    close=read(directory/'HOST_EXIT.json')
    assert close['returncode']==0 and close['read_only_close']['raw_host_geometry_unchanged']
    clients={p:read(directory/p/'CLOSED.json') for p in ('ordinary','probed')}
    assert all(q['process_exit']==0 and q['closed_from_public_eof'] and not q['trailing_bytes'] for q in clients.values())
    packets=read(directory/'WIRE_INDEX.json')
    assert len(packets)==rc['public_wire_calls']
    rows,images={},{}
    for packet in packets:
        tx=json.loads(original(packet['tx']))
        rx=json.loads(original(packet['rx']))
        assert tx['id']==rx['id']==packet['id']
        if tx['method']!='tools/call':
            continue
        name=packet['label']
        contents=rx.get('result',{}).get('content',[])
        body=json.loads(contents[0]['text']) if contents else rx['error']
        blobs=[base64.b64decode(v['data'],validate=True) for v in contents if v['type']=='image']
        assert len(blobs)==packet['image_blocks']
        focus=body.get('facts',{}).get('focus',{})
        sample=focus.get('sample') or {}
        raw_png=None
        if sample.get('frame_identity'):
            frame,=(v for v in body['frames'] if v['frame_identity']==sample['frame_identity'])
            assert len(blobs)==1 and sha(blobs[0])==frame['image_sha256']
            raw_png=frame['image_sha256']
            images[packet['id']]=(sha(blobs[0]),frame['frame_identity'],frame['image_ref'])
        work=body.get('work',{})
        attempted=work.get('raster_attempts',body.get('image_delivery',{}).get('new_raster_attempts',0))
        total=work.get('focus_localized_probe_samples',0)+work.get('focus_occluder_edge_probe_samples',0)
        assert total<=64 and (not focus or attempted<=2)
        rows[name]={'status':body.get('status','error'),'observation_status':body.get('observation_status'),
            'reason':body.get('error',focus.get('stop_reason')),'new_rasters':attempted,'native_png_blocks':len(blobs),
            'pixels':sample.get('selected_surface_pixels'),'view':sample.get('view_name'),
            'triangle':focus.get('primary_source_triangle_index'),'PNG_sha256':raw_png,
            'pixel':{k:v for k,v in (sample.get('sampled_pixel') or {}).items()
                     if k in ('row','column','source_triangle_index')},
            'nearest_distance_m':(focus.get('nearest_surface') or {}).get('distance_m'),
            'local_probes':total,'cross_plane_probes':work.get('focus_occluder_cross_plane_probe_samples',0),
            'basic_probes':work.get('focus_view_probe_samples',0),
            'public_ms':(packet['closed_ns']-packet['started_ns'])/1e6,
            'working_stages_ms':{k:v['elapsed_ns']/1e6 for k,v in body.get('stages',{}).items()
                if isinstance(v,dict) and 'elapsed_ns' in v}}
    assert tuple(rows)==tuple(rc['actual_business_labels']) and len(rows)==rc['actual_business_calls']
    reopens=read(directory/'IMAGE_REOPEN.json')
    assert len(reopens)==rc['originals_reopened']
    for row in reopens:
        assert (sha(original(row['png'])),row['frame_identity'],row['image_ref'])==images[row['public_rpc_id']]
        assert row['closed_slot_reopened_ns']>=max(c['closed_ns'] for c in clients.values())
    profile=read(directory/'private_returns/PROFILE_CLOSE.json')
    assert not profile['failures']
    return {'business':len(rows),'public_calls':len(packets),'actual_rasters':sum(r['new_rasters'] for r in rows.values()),
            'closed_PNGs':len(reopens),'complete_seconds':rc['complete_slot_ns']/1e9,'requests':rows,
            'wire_bytes':{k:sum(x[k]['bytes'] for x in packets) for k in ('tx','rx')},
            'host_bytes':{k:sum(p.stat().st_size for p in (directory/'host_wire').glob(f'*/{k}.bin')) for k in ('TX','RX')},
            'trace_copy_ms':profile['elapsed_writes_ns']/1e6,
            'blender_peak_working_set_bytes':close['peak_before_close'].get('peak_working_set_bytes')}


def report(root,output):
    formal=read(root/'postflight/FORMAL_AUDIT.json')
    assert formal['passed'] and formal['formal_Blender']==2 and formal['model_calls']==0
    replay=read(root/'preflight/installed_regression_final/RESULT.json')
    assert replay['passed'] and replay['processes']==214 and replay['original_successes_retained']==62
    groups={a:details(root/'slots'/a) for a in 'AB'}
    a,b=(groups[x]['requests'] for x in 'AB')
    for rows in (a,b):
        assert rows['RAIL_DIRECTORY']['status']=='complete'
        assert rows['RAIL_NEAREST']['status']=='complete' and rows['RAIL_NEAREST']['new_rasters']==1
        assert rows['RAIL_NEAREST']['pixels']>=16
        assert all(rows[k]['new_rasters']==0 for k in ('RAIL_WARM','RAIL_NO_IMAGE','RAIL_REF_CURRENT'))
        assert rows['RAIL_REF_CURRENT']['status']=='complete'
        assert rows['RAIL_STALE_REF']['reason']=='source_region_ref_document_epoch_changed'
        assert rows['EASY_RECOVERY']['status'] in ('complete','predicted')
        assert rows['CLOSED']['status']=='unknown' and rows['CLOSED']['pixels']==0
    assert a['RAIL_NEAREST']['PNG_sha256']==b['RAIL_NEAREST']['PNG_sha256']
    assert a['q03s']['PNG_sha256']==b['q03s']['PNG_sha256']
    solved=[k for k in MISSED_BEFORE if b[k]['status']=='complete' and b[k]['pixels']>=16]
    native_gains=[k for k in solved if a[k]['status']=='unknown']
    all_live=len(solved)==len(MISSED_BEFORE)
    archived=(replay['crossing_recovered']==len(MISSED_BEFORE))
    quality='ENGINEERING_PASS_WITH_NATIVE_REPRESENTATION_BOUNDARY' if all_live and archived else 'CROSS_PLANE_PARTIAL'
    seals=read(root/'sealed/RAW_INDEX.json')
    docs={'batch':BATCH,'delivery':'READY','quality':quality,'native_recovered_labels':native_gains,
          'candidate_native_solved':solved,'actual_native_A_failures':sum(a[k]['status']=='unknown' for k in MISSED_BEFORE),
          'archived_known_recoveries':replay['crossing_recovered'],'native':groups,'Blender_completed':2,'model_calls':0,
          'history':{k:v for k,v in replay.items() if k!='cases'},'archive':{**seals['archive'],'member_count':seals['member_count']},
          'formal_audit_sha256':sha((root/'postflight/FORMAL_AUDIT.json').read_bytes())}
    for akey,name in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')):
        custody=read(root/'preflight'/name)
        probe=read(root/'preflight/packaged_cli/verified'/akey/'RESULT.json')
        assert probe['passed'] and custody['source_sha256']==probe['source_sha256']
        docs.setdefault('installations',{})[akey]={
            'commit':custody['candidate_commit'],'source_sha256':custody['source_sha256'],
            'wheel_sha256':custody['wheel']['sha256'],'console_verified':True,'wheel':Path(custody['wheel']['path']).name}
    heading=['# M4 跨平面遮挡和普通导轨验收','',
             f'候选处理了精确旧输入中的 {replay["crossing_recovered"]}/5。真实 Blender 中候选采到 {len(solved)}/5，现场 {len(native_gains)} 个原失败恢复。','',
             '| 已揭示输入 | 精确旧输入 A→B 目标像素 | 原生同资产 A→B 目标像素 | B 全部额外探测 |',
             '| --- | ---: | ---: | ---: |']
    for name in TASK:
        archived_name='q07w' if name=='CLOSED' else name
        old=replay['controls'][archived_name]
        heading.append(f"| {name} | {old['A']} → {old['B']} | {a[name]['pixels']} → {b[name]['pixels']} | {b[name]['local_probes']} |")
    heading+=['',f"真实既有导轨从当前目录选择目标与参照，首眼原图获 {b['RAIL_NEAREST']['pixels']:,} 个目标源面像素。两臂原图同摘要且闭槽可读。当前引用、暖读、无图、过期拒绝后恢复均按原回包验证。调用方提供目标与参照选择依据。",'',
              '精确旧输入的软件复现和 Blender 原生 A/B 分开计数。原生保存存在数值表示差异，原生 A 已取得证据的例子不归为候选新增。','',
              f"每臂业务 {groups['A']['business']} / {groups['B']['business']}，实际构图 {groups['A']['actual_rasters']} / {groups['B']['actual_rasters']}。完整槽 {groups['A']['complete_seconds']:.3f} → {groups['B']['complete_seconds']:.3f} 秒，时间只作诊断。",'',
              '214 份实装回归保留原 100 标签和历史 62 成功、两个预算拒绝。历史可达漏见逐项列于结果。模型、桌面默认与独立留出另计。','',
              f"本机原件 {seals['member_count']:,} 件。ZIP SHA-256 {seals['archive']['sha256']}。",'',
              '[安装与调用说明](INSTALL_AND_USE.md)','']
    for file,data in (('REPORT.md','\n'.join(heading)),('RESULT.json',json.dumps(docs,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n')):
        with (output/file).open('x',encoding='utf8',newline='\n') as out:
            out.write(data)
    print(json.dumps({'quality':quality,'native_recoveries':native_gains,'candidate_native_solved':solved,
                      'archived_solved':replay['crossing_recovered'],'rail_pixels':b['RAIL_NEAREST']['pixels'],'archive':docs['archive']}))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('output',type=lambda x:Path(x).resolve(strict=True))
    a=p.parse_args()
    assert a.root.name==BATCH
    report(a.root,a.output)

