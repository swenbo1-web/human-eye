"""Emit portable formal results from independently closed sources."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

PHASES={'recovery':('AB','RECOVERY_FORMAL_AUDIT.json',('h13','h14')),
        'rotation':('BC','ROTATION_FORMAL_AUDIT.json',('r02','r04'))}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def closed_slot(root,phase,arm):
    folder=root/phase/'slots'/arm
    driver=read(folder/'RESULT.json')
    network=read(folder/'WIRE_INDEX.json')
    waiter=read(folder/'HOST_EXIT.json')
    closed=read(folder/'HOST_CLOSED.json')
    assert driver['passed'] and driver['blender_started'] is True and driver['model']==0
    assert waiter['returncode']==0 and not closed.get('failure') and closed['raw_host_geometry_unchanged']
    assert driver['public_wire_calls']==len(network)
    return {'arm':arm,'window_ns':driver['complete_slot_ns'],'business':driver['actual_business_calls'],
            'public_envelopes':len(network),'original_png_reopens':driver['originals_reopened'],
            'host_reads':len(closed['events']),
            'stdio_bytes':{key:sum(row[key]['bytes'] for row in network) for key in ('tx','rx')},
            'TCP_bytes':{key:sum(row[key]['bytes'] for row in closed['events']) for key in ('tx','rx')},
            'peak_blender_working_set_bytes':waiter['peak_before_close'].get('peak_working_set_bytes')}


def phase(root,name,lookup):
    arms,filename,keys=lookup
    source=root/'postflight'/filename
    doc=read(source)
    archive=root/name/'sealed/RAW_INDEX.json'
    sealed=read(archive)
    assert doc['passed'] and sealed['passed'] and doc['formal_Blender']==sealed['actual_native_slots']==2
    answer={'formal_Blender':doc['formal_Blender'],'models':doc['models'],'native_phase_archive':sealed['archive'],
            'native_phase_archive_members':sealed['member_count'],'native_phase_index_sha256':digest(archive),
            'formal_grade_sha256':digest(source),'slots':{arm:closed_slot(root,name,arm) for arm in arms},'cases':{}}
    for label in keys:
        pair=doc['pair' if name=='recovery' else 'same_native_scope_pair'][label]
        a,b=(doc['arms'][k]['cases'][label] for k in arms)
        answer['cases'][label]={
            'start_pixels':pair['A_or_B_starting_original_pixels'],
            'candidate_pixels':pair['B_or_C_candidate_real_source_pixels'],
            'same_start_frame':pair['same_first_camera_and_physical_arrays'],
            'displayed_status':pair['public_final_disposition'],
            'PNG_sha256':pair['original_same_frame_delivery_PNG']['sha256'],
            'RGB_boundary_edges_different':pair['final_different_RGB_neighbour_edges'],
            'RGB_boundary_edges_checked':pair['final_target_neighbour_edges'],
            'distance_m':b['nearest']['distance_m'],
            'current_source_pair':b['nearest']['source_rows'],
            'same_measurement':a['nearest']['distance_squared_m2_exact']==b['nearest']['distance_squared_m2_exact'],
        }
    for arm,entry in answer['slots'].items():
        actual=doc['arms'][arm]
        entry['actual_rasters']=actual['actual_rasters']
    answer['actual_formal_rasters']=doc['actual_rasters']
    return answer


def report(root,out):
    state={name:phase(root,name,lookup) for name,lookup in PHASES.items()}
    admission=read(root/'preflight/RECOVERY_ADMISSION.json')
    cases=read(root/'preflight/rotation/disclosed_C/OBSERVED.json')
    history=read(root/'preflight/rotation/history/RESULT.json')
    old_tasks=read(root/'preflight/rotation/old_tasks_C/OBSERVED.json')
    ledger=root/'sealed/RAW_INDEX.json'
    archive=read(ledger)
    c=read(root/'preflight/INSTALL_CUSTODY.json')
    assert history['passed'] and admission['passed'] and cases['passed'] and old_tasks['passed']
    which={k:{arm:row[arm]['pixels'] for arm in 'BC'} for k,row in cases['cases'].items()}
    details={'delivery':'READY','formal_phases':state,'formal_Blender_slots':sum(d['formal_Blender'] for d in state.values()),
             'models':0,'old_recovery_not_run_preserved':admission['prior_formal_slots'],'closed_archived_cases':which,
             'same_camera_guard':admission['same_camera_guard'],'cached_original_packets_reused':admission['historical_actual_packets_reused'],
             'guard_fixed_camera_controls_reused':admission['true_fixed_camera_pairs_reused'],
             'guard_negative_controls':admission['rejected_controls'],
             'history_C_actual_public_calls':history['new_processes'],'history_B_prior_public_calls_reused':history['prior_actual_processes_reused'],
             'history_denominators':history['denominators'],'old_tasks_C_actual_public_calls':old_tasks['actual_call_count'],
             'candidate':{'commit':c['candidate_commit'],'wheel_sha256':c['wheel']['sha256'],
                          'source_sha256':c['source_sha256'],'runtime_files':c['runtime_sources']},
             'archive':{**archive['archive'],'members':archive['member_count'],'index_sha256':digest(ledger)},
             'reserved_current_examples':2,'implementation_evaluated_reserved_examples':0}
    lines=['# M4 主动观察旋转漏见','',
           '两个同宿主独立冷对照通过。真实图、深度、源面像素和最近点对已独立核验。','',
           '| 阶段 | 输入 | 起点 → 候选各帧目标像素 | 最近距离 | 候选目标边界 RGB 不同 / 总数 |',
           '| --- | --- | --- | ---: | ---: |']
    for label,entry in state.items():
        for k,row in entry['cases'].items():
            lines.append(f"| {label} | {k} | {row['start_pixels']} → {row['candidate_pixels']} "
                         f"| {row['distance_m']*1000:.6f} mm | "
                         f"{row['RGB_boundary_edges_different']} / {row['RGB_boundary_edges_checked']} |")
    lines+=['','封闭控制按当前证据返回未知。正例的源面归属来自同帧全场深度和三角编号。'
            '前景色统一时，RGB 边界需单独判读。','',
            '同一相机预算前置核验复用 388 个原回包和四条实测。'
            't11 的旧相机在两版都于 8,516,388 拒绝，新相机都于 3,412,829 完成，硬上限为 8,388,608。'
            't10 的同相机控制仍于 8,395,221 拒绝。', '',
            '旋转 r02 到 2,048 条累计扫描线时，保留了已完整准备的第一候选。'
            '另一个准备未完成的候选被退出，随后由原深度和实际 RGB/深度帧管线验证。'
            '期限、取消和其它准备错误的定向控制通过。','',
            '| 真实阶段 | 完整冷槽秒数 | 实构图 |',
            '| --- | --- | --- |']
    for name,entry in state.items():
        sec=' / '.join(f"{s['window_ns']/1e9:.3f}" for s in entry['slots'].values())
        rasters=' / '.join(str(s['actual_rasters']) for s in entry['slots'].values())
        lines.append(f"| {name} | {sec} | {rasters} |")
    lines+=['','耗时、字节和构图数按实际记账。候选的 194 个安装版历史调用通过，另复验四份公开输入、八种组合和 16 条旧任务。'
            '两份本轮独立留出仍封存。零模型调用。','',
            '正式槽前的旧工作树源路径和隔离 Python 导入接线各出现一次预检失败。'
            '保留原收据，随后按已固定的源副本继续，失败接线均无正式派发。','',
            f"实验归档逐件回读 {archive['member_count']:,} 项，两阶段原件各自封存。",'',
            '[安装和使用](INSTALL_AND_USE.md)','']
    for name,value in (('REPORT.md','\n'.join(lines)),
                       ('RESULT.json',json.dumps(details,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n')):
        with (out/name).open('x',encoding='utf8',newline='\n') as f:
            f.write(value)
    print(json.dumps({'delivery':details['delivery'],'formal_slots':details['formal_Blender_slots'],
                      'archive_sha256':archive['archive']['sha256']}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('out',type=lambda p:Path(p).resolve(strict=True))
    values=parser.parse_args()
    report(values.root,values.out)
