"""Summarize closed production CLI and physically validated native capture evidence."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'
TASK=('coarse','boundary512','boundary513','dense','hidden_dense','dense_same_mesh','dense_blocked','dense_self_blocked')
KNOWN_OPEN=TASK[:6]
NEW_DENSE=('boundary513','dense','dense_same_mesh')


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
        geometry_scope={}
        angular_search={}
        proof_dir=directory/'private_returns'/f"{packet['id']:03d}"
        producer=proof_dir/'PRODUCER_1.json'
        if producer.exists():
            private=read(producer)
            cross=private.get('focus_occluder_edge',{}).get('cross_plane',{})
            scope=cross.get('geometry_scope',{})
            angular_search={key:cross[key] for key in ('input_faces','faces_scanned','state','final_cells',
                                                        'edge_local_samples','elapsed_ns') if key in cross}
            geometry_scope={key:value for key,value in scope.items()
                            if type(value) in (int,bool) and key not in ('started_ns','closed_ns')}
        rows[name]={'status':body.get('status','error'),'observation_status':body.get('observation_status'),
            'reason':body.get('error',focus.get('stop_reason')),'new_rasters':attempted,'native_png_blocks':len(blobs),
            'pixels':sample.get('selected_surface_pixels'),'view':sample.get('view_name'),
            'triangle':focus.get('primary_source_triangle_index'),'PNG_sha256':raw_png,
            'pixel':{k:v for k,v in (sample.get('sampled_pixel') or {}).items()
                     if k in ('row','column','source_triangle_index')},
            'nearest_distance_m':(focus.get('nearest_surface') or {}).get('distance_m'),
            'geometry_scope':geometry_scope,'angular_search':angular_search,'local_probes':total,
            'mcp_tx_bytes':packet['tx']['bytes'],'mcp_rx_bytes':packet['rx']['bytes'],'cross_plane_probes':work.get('focus_occluder_cross_plane_probe_samples',0),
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
    formal_path=root/'postflight/FORMAL_AUDIT.json'
    formal=read(formal_path)
    replay=read(root/'preflight/installed_regression_final/RESULT.json')
    assert replay['processes']==350 and replay['Blender']==replay['model_calls']==0
    assert formal['formal_Blender']==2 and formal['model_calls']==0
    groups={arm:details(root/'slots'/arm) for arm in 'AB'}
    a,b=(groups[x]['requests'] for x in 'AB')

    def has_witness(row):
        return row['status']=='complete' and (row['pixels'] or 0)>=16 and bool(row['PNG_sha256'])

    recovered=[k for k in KNOWN_OPEN if not has_witness(a[k]) and has_witness(b[k])]
    candidate_misses=[k for k in KNOWN_OPEN if not has_witness(b[k])]
    invalid_controls=[k for k in TASK[6:] if b[k]['status']!='unknown' or b[k]['pixels']]
    rail=all(rows['RAIL_DIRECTORY']['status']=='complete' and has_witness(rows['RAIL_NEAREST'])
             and rows['RAIL_NEAREST']['new_rasters']==1
             and rows['RAIL_REF_CURRENT']['status']=='complete'
             and rows['RAIL_STALE_REF']['reason']=='source_region_ref_document_epoch_changed'
             and rows['EASY_RECOVERY']['status'] in ('complete','predicted')
             and not any(rows[k]['new_rasters'] for k in ('RAIL_WARM','RAIL_NO_IMAGE','RAIL_REF_CURRENT'))
             for rows in (a,b)) and a['RAIL_NEAREST']['PNG_sha256']==b['RAIL_NEAREST']['PNG_sha256']
    quality=all((formal['passed'],replay['passed'],rail,not candidate_misses,not invalid_controls,
                 all(k in replay['density_recoveries'] for k in NEW_DENSE[:2])))
    seals=read(root/'sealed/RAW_INDEX.json')
    docs={
        'batch':BATCH,'delivery':'READY','quality':'ENGINEERING_PASS' if quality else 'ENGINEERING_NOT_PASSED',
        'native_recovered_labels':recovered,'candidate_native_misses':candidate_misses,'invalid_controls':invalid_controls,
        'ordinary_rail_passed':rail,'native':groups,'Blender_completed':2,'model_calls':0,
        'regressions':{k:replay[k] for k in ('denominators','processes','density','density_recoveries','remaining_gaps')},
        'archive':{**seals['archive'],'member_count':seals['member_count']},
        'formal_audit_sha256':sha(formal_path.read_bytes()),
        'independent_new_blind_inputs':{'total':8,'implementation_opened':0,'evaluated_here':0},
    }
    for side,file in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')):
        custody=read(root/'preflight'/file)
        probe=read(root/'preflight/packaged_cli/verified'/side/'RESULT.json')
        assert probe['passed'] and custody['source_sha256']==probe['source_sha256']
        docs.setdefault('installations',{})[side]={
            'commit':custody['candidate_commit'],'source_sha256':custody['source_sha256'],
            'wheel_sha256':custody['wheel']['sha256'],'console_verified':True,'wheel':Path(custody['wheel']['path']).name,
        }

    lines=['# M4 密集场景主动观察验收','',
           f"工程验收 {'通过' if quality else '未通过'}。两臂各一个独立真实冷 Blender。原生复现的新增取证为 {len(recovered)} 项。",'',
           '| 场景 | 原封存实装回放像素 A → B | 现场目标像素 A → B | 候选跨平面细查三角 | 候选追加点 |',
           '| --- | ---: | ---: | ---: | ---: |']
    for label in TASK:
        old=replay['density'].get(label)
        archived=f"{old['A']['pixels']} → {old['B']['pixels']}" if old else '新控制'
        obs=b[label]['angular_search']
        lines.append(f"| {label} | {archived} | {a[label]['pixels'] or 0} → {b[label]['pixels'] or 0} | "
                     f"{obs.get('faces_scanned','未触发')} | {b[label]['local_probes']} |")
    if rail:
        lines+=['',f"真实导轨从当前目录定位目标和参照，原图有 {b['RAIL_NEAREST']['pixels']:,} 个目标源面像素。两臂闭槽可读同一 PNG。暖读、无图、当前引用、换代拒绝后恢复均通过。"]
    lines+=['','| 已公开回归集 | 固定标签 | 基线成功 | 候选成功 | 旧成功下降 |',
            '| --- | ---: | ---: | ---: | ---: |']
    for name,row in replay['denominators'].items():
        lines.append(f"| {name} | {row['cases']} | {row['A_success']} | {row['B_success']} | {len(row['lost'])} |")
    gaps={name:row for cases in replay['remaining_gaps'].values() for name,row in cases.items()}
    if gaps:
        lines+=['','本轮仍未知的已知可达样本为 '+ '、'.join(sorted(gaps))+'。逐样本原停止理由见 RESULT.json。']
    lines+=['','取景候选仅在有严格几何证明时减少跨平面细查。稀疏首深度及最终成像继续使用完整显示场景。单独记录廉价扫描和细查工作，公开正文不含逐面证书。',
            '',f"业务请求 A/B 为 {groups['A']['business']}/{groups['B']['business']}，实构图为 "
            f"{groups['A']['actual_rasters']}/{groups['B']['actual_rasters']}。全槽 "
            f"{groups['A']['complete_seconds']:.3f} → {groups['B']['complete_seconds']:.3f} 秒。",'',
            f"本机 {seals['member_count']:,} 件原件逐字节校验。独立的 8 个盲验样本仍由管理员验收，新模型和桌面默认部署均为 0。",
            '', '[安装与调用说明](INSTALL_AND_USE.md)','']
    for name,text in (('REPORT.md','\n'.join(lines)),('RESULT.json',json.dumps(docs,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)+'\n')):
        with (output/name).open('x',encoding='utf8',newline='\n') as stream:
            stream.write(text)
    print(json.dumps({'quality':docs['quality'],'native_recovered':recovered,'rail':rail,'archive':docs['archive']}))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda value:Path(value).resolve(strict=True))
    cli.add_argument('output',type=lambda value:Path(value).resolve(strict=True))
    args=cli.parse_args()
    assert args.root.name==BATCH
    report(args.root,args.output)
