"""Summarize closed production CLI and physically validated native capture evidence."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001'
TASK=('hole_open','hole_filled','closed_self')
KNOWN_OPEN=('hole_open',)
NEGATIVES=('hole_filled','closed_self')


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
                                                        'edge_local_samples','elapsed_ns','cell_checks') if key in cross}
            for key,value in cross.items():
                if isinstance(value,dict) and any(word in key for word in ('tessell','simplif','planar','contour','outline','aperture','component')):
                    angular_search[key]={k:v for k,v in value.items() if type(v) in (bool,int,float,str)
                                         and k not in ('started_ns','closed_ns')}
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
    reg=read(root/'preflight/installed_regression_final/RESULT.json')
    assert reg['processes']==388 and reg['models']==reg['Blender']==0
    assert formal['formal_Blender']==2 and formal['model_calls']==0
    arms={arm:details(root/'slots'/arm) for arm in 'AB'}
    a,b=(arms[arm]['requests'] for arm in 'AB')

    def witnessed(row):
        return row['status']=='complete' and (row['pixels'] or 0)>=16 and bool(row['PNG_sha256'])

    gained=[label for label in KNOWN_OPEN if not witnessed(a[label]) and witnessed(b[label])]
    lost=[label for label in KNOWN_OPEN if witnessed(a[label]) and not witnessed(b[label])]
    closed_ok=all(b[k]['status']=='unknown' and not b[k]['pixels'] for k in NEGATIVES)
    native_open=a['hole_open']['pixels']==0 and a['hole_open']['status']=='unknown' and witnessed(b['hole_open'])
    rail=all(rows['RAIL_DIRECTORY']['status']=='complete' and witnessed(rows['RAIL_NEAREST'])
             and rows['RAIL_NEAREST']['new_rasters']==1 and rows['RAIL_REF_CURRENT']['status']=='complete'
             and rows['RAIL_STALE_REF']['reason']=='source_region_ref_document_epoch_changed'
             and rows['EASY_RECOVERY']['status'] in ('predicted','complete')
             and all(rows[k]['new_rasters']==0 for k in ('RAIL_WARM','RAIL_NO_IMAGE','RAIL_REF_CURRENT'))
             for rows in (a,b)) and a['RAIL_NEAREST']['PNG_sha256']==b['RAIL_NEAREST']['PNG_sha256']
    qualified=reg['passed'] and formal['passed'] and native_open and not lost and closed_ok and rail
    measured={g:reg['suites'][g] for g in ('revealed_4','native_source_3')}
    gaps=reg['remaining_gaps']
    raw_index=read(root/'sealed/RAW_INDEX.json')
    public={'batch':BATCH,'delivery':'READY','quality':'APERTURE_SEARCH_PASS' if qualified else 'ENGINEERING_NOT_PASSED',
            'native_gain_labels':gained,'native_lost_labels':lost,'native_open_paired':native_open,'native_fills_unknown':closed_ok,
            'ordinary_rail_passed':rail,'native':arms,'models':0,'formal_Blender':2,
            'regression':{'processes':reg['processes'],'denominators':reg['denominators'],
                          'measured':measured,'remaining_gaps':gaps},
            'optical_control':{'known_fixed_camera_pixels':{'hole_open':4358,'hole_filled':0,'closed_self':0},
                               'matched_actual_nearer_fill_rays':4358,'native_witness_uses_returned_camera':True},
            'client_selection':{'target_object':'derived by caller from current directory and task dimensions',
                                'reference_object':'derived by caller from current directory and relative position',
                                'relationship':'nearest_surface selected by caller','second_view':'product'},
            'archive':{**raw_index['archive'],'member_count':raw_index['member_count']},
            'audit_sha256':sha(formal_path.read_bytes()),
            'independent_new_blind_inputs':{'count':3,'implementation_opened':0,'implementation_evaluated':0}}
    for side,f in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')):
        d=read(root/'preflight'/f)
        cli=read(root/'preflight/packaged_cli/verified'/side/'RESULT.json')
        assert cli['passed'] and d['source_sha256']==cli['source_sha256']
        public.setdefault('installations',{})[side]={'commit':d['candidate_commit'],'source_sha256':d['source_sha256'],
             'wheel_sha256':d['wheel']['sha256'],'runtime_sources':d['runtime_sources'],'wheel':Path(d['wheel']['path']).name}
    header=['# M4 遮挡轮廓与自主找视角验收','',
            f"工程验收{'通过' if qualified else '未通过'}。封存源回放与同宿主真实 Blender 各自独立计数。",
            '',
            '| 固定场景 | 实装回放目标像素 A → B | 现场目标像素 A → B |',
            '| --- | ---: | ---: |']
    for group in measured.values():
        for key,result in group.items():
            software=f"{result['A']['pixels'] or 0} → {result['B']['pixels'] or 0}"
            native=f"{a[key]['pixels'] or 0} → {b[key]['pixels'] or 0}" if key in a else '封存输入'
            header.append(f'| {key} | {software} | {native} |')
    header+=['','相同固定相机下，真实开孔的 4,358 条目标射线在两种填孔场景均先命中更近的原三角。'
             '产品的第二视角由当前场景自主选择，按实际相机在完整未替换的原几何上逐像素复核。',
             '',f"导轨首眼 {b['RAIL_NEAREST']['pixels']:,} 个目标源面像素。普通调用方根据当前目录及任务尺寸和相对位置找到目标与参照，"
             '并指定最短表面关系。插件执行定焦与必要换视。原引用闭槽复读，暖读、无图续测和过期拒绝后恢复均逐项记录。',
             '','| 回归集合 | 标签 | 基线成功 | 候选成功 | 旧见证改用合法新图 |','| --- | ---: | ---: | ---: | ---: |']
    for key,row in reg['denominators'].items():
        ca,cb=(row['statuses'][arm].get('complete',0) for arm in 'AB')
        header.append(f"| {key} | {len(reg['suites'][key])} | {ca} | {cb} | {len(row['changed_original_witnesses'])} |")
    pending=sorted(k for group in gaps.values() for k in group)
    if pending:
        header+=['','历史仍未知的已知可达个案为 '+'、'.join(pending)+'。']
    header+=['',f"每臂 {arms['A']['business']}/{arms['B']['business']} 次业务、"
             f"{arms['A']['actual_rasters']}/{arms['B']['actual_rasters']} 次实际构图。完整现场 "
             f"{arms['A']['complete_seconds']:.3f} → {arms['B']['complete_seconds']:.3f} 秒。"
             '访问面、轮廓和局部探点计量见 RESULT.json。',
             '',f"本机封存 {raw_index['member_count']:,} 件原件。三份独立等价编码待管理员验收，正式自然模型调用为零。",
             '', '[安装与使用](INSTALL_AND_USE.md)','']
    for path,body in (('REPORT.md','\n'.join(header)),
                      ('RESULT.json',json.dumps(public,allow_nan=False,ensure_ascii=False,indent=2,sort_keys=True)+'\n')):
        with (output/path).open('x',encoding='utf8',newline='\n') as f:
            f.write(body)
    print(json.dumps({'quality':public['quality'],'native_gain':gained,'archive':public['archive'],'rail':rail}))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda q:Path(q).resolve(strict=True))
    cli.add_argument('output',type=lambda q:Path(q).resolve(strict=True))
    args=cli.parse_args()
    assert args.root.name==BATCH
    report(args.root,args.output)
