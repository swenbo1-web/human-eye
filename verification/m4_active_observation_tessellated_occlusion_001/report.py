"""Summarize closed production CLI and physically validated native capture evidence."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
TASK=('coarse','within','over','v04','hole_open','hole_filled','hidden_panel','closed_self')
KNOWN_OPEN=('coarse','within','over','v04','hole_open','hidden_panel')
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
                if isinstance(value,dict) and any(word in key for word in ('tessell','simplif','planar','contour')):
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
    audit_path=root/'postflight/FORMAL_AUDIT.json'
    formal=read(audit_path)
    regression=read(root/'preflight/installed_regression_final/RESULT.json')
    assert regression['processes']==374 and regression['Blender']==regression['models']==0
    assert formal['formal_Blender']==2 and formal['model_calls']==0
    native={arm:details(root/'slots'/arm) for arm in 'AB'}
    a,b=(native[arm]['requests'] for arm in 'AB')

    def witnessed(row):
        return row['status']=='complete' and (row['pixels'] or 0)>=16 and bool(row['PNG_sha256'])

    recovered=[k for k in KNOWN_OPEN if not witnessed(a[k]) and witnessed(b[k])]
    retained=[k for k in KNOWN_OPEN if witnessed(a[k]) and witnessed(b[k])]
    unconfirmed=[k for k in KNOWN_OPEN if not witnessed(b[k])]
    wrong_closed=[k for k in NEGATIVES if b[k]['status']!='unknown' or b[k]['pixels']]
    scoped={key:{'A':row['A'],'B':row['B'],'B_work':row['B_work']}
            for key,row in regression['suites']['surface_4'].items()}
    rail=all(rows['RAIL_DIRECTORY']['status']=='complete' and witnessed(rows['RAIL_NEAREST'])
             and rows['RAIL_NEAREST']['new_rasters']==1
             and rows['RAIL_REF_CURRENT']['status']=='complete'
             and rows['RAIL_STALE_REF']['reason']=='source_region_ref_document_epoch_changed'
             and rows['EASY_RECOVERY']['status'] in ('complete','predicted')
             and not any(rows[k]['new_rasters'] for k in ('RAIL_WARM','RAIL_NO_IMAGE','RAIL_REF_CURRENT'))
             for rows in (a,b)) and a['RAIL_NEAREST']['PNG_sha256']==b['RAIL_NEAREST']['PNG_sha256']
    optics=read(root/'preflight/tessellated_calibration/RESULT.json')
    aperture={'open_fixed_camera_pixels':optics['source0_mask_pixels']['hole_open'],
              'filled_fixed_camera_pixels':optics['source0_mask_pixels']['hole_filled'],
              'self_filled_fixed_camera_pixels':optics['source0_mask_pixels']['closed_self'],
              'actual_nearer_fill':{label:{k:proof[k] for k in ('compared_real_pixel_count',
                       'positive_depth_difference_m_min','all_open_target_rays_replaced_by_actual_fill_rows')}
                                  for label,proof in optics['matched_open_filled_rays'].items()},
              'candidate_auto_pixels':b['hole_open']['pixels'],
              'candidate_auto_angular_stop':b['hole_open']['angular_search'].get('state')}
    optics_valid=(optics['passed'] and aperture['open_fixed_camera_pixels']>=16
                  and aperture['filled_fixed_camera_pixels']==aperture['self_filled_fixed_camera_pixels']==0
                  and all(item['all_open_target_rays_replaced_by_actual_fill_rows']
                          and item['compared_real_pixel_count']==aperture['open_fixed_camera_pixels']
                          and item['positive_depth_difference_m_min']>0
                          for item in aperture['actual_nearer_fill'].values()))
    primary_confirmed=not (set(unconfirmed)-{'hole_open'})
    honest_open_limit=(not unconfirmed or (unconfirmed==['hole_open'] and b['hole_open']['status']=='unknown'
                     and aperture['candidate_auto_angular_stop'] in ('face_limit','cell_check_limit','cell_limit')))
    accepted=(formal['passed'] and regression['passed'] and rail and primary_confirmed and honest_open_limit
              and optics_valid and not wrong_closed)
    quality='ENGINEERING_NOT_PASSED'
    if accepted:
        quality='TESSELLATION_PASS_OPEN_APERTURE_REMAINS' if unconfirmed else 'ENGINEERING_PASS'
    seals=read(root/'sealed/RAW_INDEX.json')
    docs={
        'batch':BATCH,'delivery':'READY','quality':quality,'aperture_control':aperture,
        'native_recovered_labels':recovered,'native_retained_labels':retained,'candidate_native_misses':unconfirmed,
        'wrong_closed_controls':wrong_closed,'ordinary_rail_passed':rail,'native':native,'Blender_completed':2,'model_calls':0,
        'regressions':{'denominators':regression['denominators'],'processes':regression['processes'],
                       'remaining_gaps':regression['remaining_gaps'],'same_panel_four':scoped},
        'archive':{**seals['archive'],'member_count':seals['member_count']},
        'formal_audit_sha256':sha(audit_path.read_bytes()),
        'independent_new_blind_inputs':{'total':4,'implementation_opened':0,'evaluated_here':0},
    }
    for side,name in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')):
        d=read(root/'preflight'/name)
        c=read(root/'preflight/packaged_cli/verified'/side/'RESULT.json')
        assert c['passed'] and d['source_sha256']==c['source_sha256']
        docs.setdefault('installations',{})[side]={'commit':d['candidate_commit'],'source_sha256':d['source_sha256'],
                'wheel_sha256':d['wheel']['sha256'],'console_verified':True,'wheel':Path(d['wheel']['path']).name}
    lines=['# M4 平面细分与主动观察验收','',
           f"同板细分修复验收{'通过' if accepted else '未通过'}。同宿主两个独立冷 Blender，现场新增 {len(recovered)} 项。",
           '', '| 场景 | 封存实装 A → B 像素 | 真实 Blender A → B 像素 | 候选细查 | 追加点 |',
           '| --- | ---: | ---: | ---: | ---: |']
    for label in TASK:
        old=scoped.get(label)
        raw=f"{old['A']['pixels']} → {old['B']['pixels']}" if old else '新对照'
        search=b[label]['angular_search']
        lines.append(f"| {label} | {raw} | {a[label]['pixels'] or 0} → {b[label]['pixels'] or 0} | "
                     f"{search.get('faces_scanned','未触发')} | {b[label]['local_probes']} |")
    lines+=['', '旧 375 面场景用完 4,096 次方向单元检查，旧 376／800 面场景分别在 513／937 个可参与原面处触及面数上限。'
           '候选只将证明成立的同平面覆盖用于取景，原像素仍以完整场景、实际相机、当前对象和原三角复核。']
    if optics_valid:
        lines+=['',f"固定同一实际相机下，开孔为 {aperture['open_fixed_camera_pixels']:,} 个目标像素，填孔及同体填孔均为零。"
             '原开孔的每条目标射线都被实际更近的填面替换。']
    if 'hole_open' in unconfirmed:
        lines+=['',f"自动发现这个真实开孔仍返回未知（{aperture['candidate_auto_angular_stop']}）。"
             '粗筛截取后的环形轮廓不能通过现有凸环证明，仍按原三角求解。']
    if rail:
        lines+=['',f"常用导轨完成目录发现、主动观察、原图与源面追溯，首帧 {b['RAIL_NEAREST']['pixels']:,} 个目标像素。"
                 '闭槽复读、同代暖读、无图、换代拒绝和恢复均通过。']
    lines+=['','| 回归集合 | 固定标签 | 基线成功 | 候选成功 | 既有见证改用合法新图 |',
            '| --- | ---: | ---: | ---: | ---: |']
    for name,group in regression['denominators'].items():
        left,right=(group['statuses'][arm].get('complete',0) for arm in 'AB')
        lines.append(f"| {name} | {len(regression['suites'][name])} | {left} | {right} | {len(group['changed_original_witnesses'])} |")
    gaps=sorted(name for group in regression['remaining_gaps'].values() for name in group)
    if gaps:
        lines+=['','六个历史候选中的仍未知个案为 '+'、'.join(gaps)+'。取景停止原因和已有见证变化见 RESULT.json。']
    lines+=['',f"每臂 {native['A']['business']}/{native['B']['business']} 次业务，"
            f"实构图 {native['A']['actual_rasters']}/{native['B']['actual_rasters']}，完整窗口 "
            f"{native['A']['complete_seconds']:.3f} → {native['B']['complete_seconds']:.3f} 秒。",
            f"本机封存 {seals['member_count']:,} 件原件。四道独立盲验待复核，正式模型调用为零。",
            '', '[安装与调用说明](INSTALL_AND_USE.md)','']
    for name,body in (('REPORT.md','\n'.join(lines)),('RESULT.json',json.dumps(docs,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)+'\n')):
        with (output/name).open('x',encoding='utf8',newline='\n') as f:
            f.write(body)
    print(json.dumps({'quality':docs['quality'],'native_recovered':recovered,'native_retained':retained,
                     'archive':docs['archive'],'ordinary_rail':rail},ensure_ascii=False))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('output',type=lambda x:Path(x).resolve(strict=True))
    args=cli.parse_args()
    assert args.root.name==BATCH
    report(args.root,args.output)
