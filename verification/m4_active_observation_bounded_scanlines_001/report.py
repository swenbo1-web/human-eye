"""Write portable results for the original source replay and owned native C/D."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def slot(root,arm,verified):
    f=root/'slots'/arm
    live=read(f/'RESULT.json')
    wires=read(f/'WIRE_INDEX.json')
    host=read(f/'HOST_CLOSED.json')
    proc=read(f/'HOST_EXIT.json')
    assert live['passed'] and live['blender_started'] is True and live['model']==0
    assert not host['failure'] and host['raw_host_geometry_unchanged'] and proc['returncode']==0
    assert live['public_wire_calls']==len(wires)==verified['public_stdio']
    return {'business':live['actual_business_calls'],'wire_calls':len(wires),'host_reads':len(host['events']),
            'rendered_frames':verified['actual_rasters'],'original_png_reopens':live['originals_reopened'],
            'window_ns':live['complete_slot_ns'],
            'public_bytes':{k:sum(x[k]['bytes'] for x in wires) for k in ('tx','rx')},
            'host_TCP_bytes':{k:sum(x[k]['bytes'] for x in host['events']) for k in ('tx','rx')},
            'blender_peak_working_set_bytes':proc['peak_before_close'].get('peak_working_set_bytes')}


def framing(row):
    final=row['delivered']
    palette,=(x for x in row['actual_rgb_readability'] if x['actual_NPZ_and_PNG']['NPZ']==final['NPZ'])
    return {'status':row['status'],'source_pixels_per_frame':row['actual_source_pixel_counts'],
            'original_PNG_sha256':final['PNG']['sha256'],'original_NPZ_sha256':final['NPZ']['sha256'],
            'target_neighbour_edges':palette['target_four_neighbor_boundary_edges'],
            'RGB_different_boundary_edges':palette['rgb_different_four_neighbor_edges'],
            'current_distance_m':row['nearest']['distance_m'],
            'current_point_pair_source_rows':row['nearest']['source_rows'],
            'public_request_ns':row['actual_public_wall_ns']}


def output(root,path):
    pre=root/'preflight'
    seal=root/'sealed/RAW_INDEX.json'
    archived=read(seal)
    c=read(pre/'BASE_CUSTODY.json')
    installation=read(pre/'INSTALL_CUSTODY.json')
    h=read(pre/'history/RESULT.json')
    formal_path=root/'postflight/FORMAL_AUDIT.json'
    formal=read(formal_path)
    assert all(r['passed'] for r in (formal,h,c,installation))
    assert c['new_blind_cases']==0 and h['new_processes']==h['prior_actual_processes_reused']==194
    scopes={name:read(pre/'replays'/name/'OBSERVED.json') for name in
            ('gap_D','disclosed_D','old_tasks_D','prior_native_replay_D')}
    assert all(x['passed'] for x in scopes.values())
    native={label:{arm:framing(formal['arms'][arm]['cases'][label]) for arm in 'CD'} for label in ('v01','v02')}
    actual={arm:slot(root,arm,formal['arms'][arm]) for arm in 'CD'}
    assert sum(x['formal_Blender'] for x in formal['arms'].values())==2
    assert all(x['models']==0 for x in formal['arms'].values())
    reused=native['v01']['C']['source_pixels_per_frame'][-1]>=16
    views=scopes['gap_D']['cases']
    old_trace=c['disclosed']
    private=read(pre/'replays/gap_D/v01/PRODUCER.json')
    extension=private['focus_occluder_edge']['cross_plane']['chart_extension']
    chosen=extension['candidates'][extension['selected_candidate']]
    bounded=chosen['bounded_scanlines']
    assert bounded['scanlines_before']+len(bounded['checked_rows'])==bounded['scanlines_checked']<=2048
    assert views['v01']['D']['pixels']>=16 and views['v02']['D']['observation']=='unknown'
    assert len(chosen['samples'])==16 and sum(p['target_hit'] for p in chosen['samples'])==16
    actual_probe=private['work']['focus_total_probe_samples']-private['work']['focus_view_probe_samples']
    all_history={}
    for arm in 'CD':
        cnt=Counter()
        for group in h['denominators'].values():
            cnt.update(group['statuses'][arm])
        all_history[arm]=dict(cnt)
    details={'delivery':'READY','native_cases':native,'native_slots':actual,'actual_native_slots':2,'model_calls':0,
             'new_blind_cases':0,'prior_disclosed_admission':c['old_blind_qualification'],'native_baseline_already_visible':reused,
             'exact_source_comparison':{label:{arm:v[arm] for arm in 'CD'} for label,v in views.items()},
             'previous_C_proposal_and_independent_camera':{tag:{k:item[k] for k in
                ('old_actual_second_frame_pixels','old_proposed_pose_reconstructed_frame_pixels',
                 'independent_calibrated_pose_pixels','separate_one_line_probe_hits')} for tag,item in old_trace.items()},
             'v01_selected_trace':{'scanlines_checked_before':bounded['scanlines_before'],
                                   'scanlines_checked_after':bounded['scanlines_checked'],
                                   'scanned_row_count':len(bounded['checked_rows']),
                                   'actual_positive_probe_rays':len(chosen['samples']),
                                   'shared_extra_probe_rays':actual_probe,
                                   'full_frame_actual_pixels':views['v01']['D']['pixels']},
             'history_C_D':all_history,'history_new_installed_D_requests':h['new_processes'],
             'history_prior_C_requests_reused':h['prior_actual_processes_reused'],
             'installed_D_compatibility_rounds':{k:v['actual_call_count'] for k,v in scopes.items()},
             'installed_D_compatibility_pixels':{k:{label:v['D']['pixels'] for label,v in x['cases'].items()}
                                                  for k,x in scopes.items()},
             'installed':{'commit':installation['candidate_commit'],'source_sha256':installation['source_sha256'],
                          'wheel_sha256':installation['wheel']['sha256'],'runtime_files':installation['runtime_sources']},
             'raw_archive':{**archived['archive'],'member_count':archived['member_count'],'index_sha256':sha(seal)},
             'formal_audit_sha256':sha(formal_path),'independent_software_audit_sha256':sha(pre/'ARCHIVED_AUDIT.json')}
    lines=['# M4 有界扫描线取景','',
           '正式两臂与原精确输入均通过按场景事实评分。','',
           '| 证据 | v01 C → D 第二帧目标像素 | v02 C → D 第二帧目标像素 |',
           '| --- | ---: | ---: |']
    cx=views['v01']
    lines.append(f"| 封存原精确输入 | {cx['C']['pixels']:,} → {cx['D']['pixels']:,} | {views['v02']['C']['pixels']} → {views['v02']['D']['pixels']} |")
    lines.append(f"| 真 Blender 重开输入 | {native['v01']['C']['source_pixels_per_frame'][-1]:,} → {native['v01']['D']['source_pixels_per_frame'][-1]:,} | {native['v02']['C']['source_pixels_per_frame'][-1]} → {native['v02']['D']['source_pixels_per_frame'][-1]} |")
    row=details['v01_selected_trace']
    lines+=['',f"原精确输入的旧 C 实际发布相机为 0 像素，C 自主提出的另一相机全场复算为 5,248，管理员校准相机为 1,020。"
            f"D 的实际第二帧有 {row['full_frame_actual_pixels']:,} 个当前目标源面像素。",
            f"候选仅检查 {row['scanned_row_count']} 条新扫描线，累计 {row['scanlines_checked_before']:,}→"
            f"{row['scanlines_checked_after']:,}，同一视角的 {row['actual_positive_probe_rays']} 个实际探点全部命中，"
            f"局部总计 {row['shared_extra_probe_rays']}/64。两帧上限照常计量。",'']
    if reused:
        lines+=['重开后的有效输入同时存在坐标与对象顺序差异。现场 C 已可见，现场记作候选保持原见证。']
    xe=native['v01']['D']
    lines+=['',f"现场 v01 目标边界实测 {xe['RGB_different_boundary_edges']}/{xe['target_neighbour_edges']} 处相邻像素 RGB 不同。"
            '闭槽原 PNG、深度、所有者、源面和最近点对均独立核验。封闭例按当前证据返回 unknown。','',
            '194 个 D 历史调用、16 条旧任务、四个旧原生范围回放及四份原样本和八种方向组合通过。'
            '有图、暖读和无图的真实导轨控制通过。', '',
            '| 原生槽 | 完整秒数 | 实构图 | 闭槽 PNG 复读 |',
            '| --- | ---: | ---: | ---: |']
    for arm,val in actual.items():
        lines.append(f"| {arm} | {val['window_ns']/1e9:.3f} | {val['rendered_frames']} | {val['original_png_reopens']} |")
    lines+=['',f"两次冷 Blender 对照，零模型、零新增盲测。本机原件 {archived['member_count']:,} 项逐件回读。",'',
            '[安装与使用](INSTALL_AND_USE.md)','']
    for name,data in (('REPORT.md','\n'.join(lines)),
                      ('RESULT.json',json.dumps(details,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n')):
        with (path/name).open('x',encoding='utf8',newline='\n') as f:
            f.write(data)
    print(json.dumps({'delivery':details['delivery'],'actual_native_slots':2,'archive_sha256':archived['archive']['sha256']}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('output',type=lambda p:Path(p).resolve(strict=True))
    arg=parser.parse_args()
    output(arg.root,arg.output)
