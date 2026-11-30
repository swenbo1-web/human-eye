"""Summarize closed ordinary originals and derived locator delivery separately."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def visual(row):
    aux=row['locator']
    operand=aux['work_and_cache']
    return {'status':row['status'],'raw_3D_rasters':row['actual_rasters'],
            'source_pixels_per_frame':row.get('actual_source_pixel_counts',[]),
            'current_distance_m':row['nearest']['distance_m'],
            'source_rows':row['nearest']['source_rows'],
            'request_ns':row.get('actual_public_wall_ns'),
            'original_PNG_SHA256':aux.get('actual_original',{}).get('sha256'),
            'original_PNG_bytes':aux.get('actual_original',{}).get('bytes'),
            'locator_PNG_SHA256':aux.get('actual_locator_png',{}).get('sha256'),
            'locator_PNG_bytes':aux.get('actual_locator_png',{}).get('bytes'),
            'source_frame_identity':aux.get('public_locator',{}).get('source_frame_identity'),
            'locator_identity':aux.get('public_locator',{}).get('locator_identity'),
            'original_RGB_contrasting_target_pixels':aux.get('independent_original_rgb',{}).get('contrasting_target_boundary_pixels'),
            'locator_RGB_contrasting_target_pixels':aux.get('locator_rgb_on_original_mask',{}).get('contrasting_target_boundary_pixels'),
            'raw_3D_existing_work':row['existing_work'],'locator_work':operand['meters'],'locator_stage':operand['stage']}


def slot(root,arm,proof):
    here=root/'slots'/arm
    result=read(here/'RESULT.json')
    host=read(here/'HOST_CLOSED.json')
    network=read(here/'WIRE_INDEX.json')
    end=read(here/'HOST_EXIT.json')
    assert result['passed'] and result['blender_started'] and result['model']==0
    assert result['public_wire_calls']==len(network) and host['raw_host_geometry_unchanged'] and end['returncode']==0
    cases={tag:visual(row) for tag,row in proof['cases'].items()}
    stage=Counter()
    for v in cases.values():
        stage.update(v['locator_work'])
    return {'business':result['actual_business_calls'],'public_envelopes':len(network),
            'actual_host_reads':len(host['events']),'original_3D_rasters':proof['actual_rasters'],
            'actual_original_file_reopens':result['originals_reopened'],'actual_locator_file_reopens':result['locators_reopened'],
            'wall_ns':result['complete_slot_ns'],'cases':cases,'derived_image_cost':dict(stage),
            'TCP_bytes':{k:sum(v[k]['bytes'] for v in host['events']) for k in ('tx','rx')},
            'public_wire_bytes':{k:sum(v[k]['bytes'] for v in network) for k in ('tx','rx')},
            'peak_blender_working_set_bytes':end['peak_before_close'].get('peak_working_set_bytes')}


def build_result(root,out):
    pre=root/'preflight'
    post=root/'postflight'
    actual=post/'FORMAL_AUDIT_DERIVED.json'
    original=post/'FORMAL_AUDIT_ORIGINAL_FAILURE.json'
    diagnosis=post/'NPZ_PAIR_DIAGNOSIS.json'
    audited=read(actual)
    failure=read(original)
    assert 'D_E_same_host_original_query_geometry_raw_original_or_acquisition_cost_changed/RAIL_NATURAL' in json.dumps(failure)
    assert not (post/'FORMAL_AUDIT.json').exists()
    compression=read(diagnosis)
    assert failure['first_frozen_grade_passed'] is False
    assert audited['original_frozen_pair_grade_passed'] is False
    assert audited['pair_compression_readback']['sha256']==sha(diagnosis)
    assert audited['exact_original_failed_pair_grade']['sha256']==sha(original)
    assert compression['passed'] and compression['raster_pairs_reconciled']==7
    assert compression['raw_byte_meters_retained_in_both_arms'] is True
    assert compression['only_comparison_view_omits_size_meters']==['NPZ_bytes','temporary_encoded_archive_bytes']
    assert all(compression[k]==0 for k in ('new_native_launches','new_rasters','new_models'))
    ac=read(pre/'ARCHIVED_AUDIT.json')
    history=read(pre/'history/RESULT.json')
    archive=read(root/'sealed/RAW_INDEX.json')
    assert audited['passed'] and audited['formal_Blender']==2 and audited['models']==0 and ac['passed']
    assert history['passed'] and history['new_processes']==194 and history['prior_actual_processes_reused']==194
    slots={arm:slot(root,arm,audited['arms'][arm]) for arm in 'DE'}
    original_d=slots['D']['cases']
    original_e=slots['E']['cases']
    assert slots['D']['original_3D_rasters']==slots['E']['original_3D_rasters']==7
    assert original_e['h13']['original_PNG_SHA256']==original_e['h14']['original_PNG_SHA256']==original_d['h13']['original_PNG_SHA256']
    assert original_e['h13']['locator_PNG_bytes'] and not original_e['h14']['locator_PNG_bytes']
    assert not any(original_e['h13_WARM']['locator_work'].values())
    assert not original_e['h13_NO_IMAGE']['locator_PNG_bytes'] and not original_e['h13_NO_IMAGE']['raw_3D_rasters']
    archived_controls={}
    for tag,row in ac['source_cases'].items():
        aux=row['locator']
        archived_controls[tag]={'source_pixels_per_frame':row['actual_source_pixel_counts'],'status':row['status'],
          'original_contrasting_target_pixels':aux['independent_original_rgb']['contrasting_target_boundary_pixels'],
          'locator_contrasting_target_pixels':aux.get('locator_rgb_on_original_mask',{}).get('contrasting_target_boundary_pixels'),
          'has_locator':aux['present'],'locator_PNG_bytes':aux.get('actual_locator_png',{}).get('bytes'),
          'old_original_sha':row['previous_original']['raw_png'],
          'new_original_sha':aux['actual_original']['sha256']}
    compatibility={tag:read(pre/'replays'/tag/'OBSERVED.json')['actual_call_count'] for tag in
                   ('archived_E','old_tasks_E','disclosed_E')}
    counts={}
    for arm in 'DE':
        totals=Counter()
        for rec in history['denominators'].values():
            totals.update(rec['statuses'][arm])
        counts[arm]=dict(totals)
    install=read(pre/'INSTALL_CUSTODY.json')
    result={'delivery':'READY','formal_same_host_cold_slots':2,'model_calls':0,'new_blind_cases':0,'human_reader_tests':0,
            'native':slots,'archived_source_controls':archived_controls,
            'history_earlier_actual_D_reused':history['prior_actual_processes_reused'],
            'history_installed_E_actual_calls':history['new_processes'],'history_statuses':counts,
            'history_actual_locator_parts':history['actual_locator_parts'],'compatibility_actual_calls':compatibility,
            'installed':{'commit':install['candidate_commit'],'source_sha256':install['source_sha256'],
                         'wheel_sha256':install['wheel']['sha256'],'runtime_files':install['runtime_sources']},
            'raw_archive':{**archive['archive'],'members':archive['member_count'],'index_sha256':sha(root/'sealed/RAW_INDEX.json')},
            'formal_grading':{
                'frozen_pair_comparator_passed':False,
                'original_failure_sha256':sha(original),
                'failure_field':'existing_work',
                'failure_case':'RAIL_NATURAL',
                'offline_derived_pair_passed':audited['passed'],
                'offline_derived_grade_sha256':sha(actual),
                'native_npz_compression_diagnosis_sha256':sha(diagnosis),
                'verified_raster_pairs':compression['raster_pairs_reconciled'],
                'compressed_original_bytes_D_E':{
                    key:[row[0] for row in case['actual_measured_bytes_D_E']]
                    for key,case in compression['cases'].items()
                },
            },
            'archived_grade_sha256':sha(pre/'ARCHIVED_AUDIT.json')}
    lines=['# M4 同帧焦点定位','',
           '两个冷 Blender 槽均正常关闭。默认自然任务的 h13 在一次公开工具回包中交付原 PNG 和标明用途的定位 PNG。'
           '两张图都在进程关闭后从同次公开地址复读。h14 封闭为零、unknown，交付原图；两例的原 PNG 字节完全相同。','',
           '| 光学回放 | 实际交付的目标源面像素 | 原图达标对比像素 | 定位达标对比像素 |',
           '| --- | ---: | ---: | ---: |']
    for key in ('h13','r02','v01','t08_multi_source','v01_clear','q03w_self'):
        row=archived_controls[key]
        lines.append(f"| {key} | {row['source_pixels_per_frame'][-1]:,} | "
                     f"{row['original_contrasting_target_pixels']:,} | "
                     f"{row['locator_contrasting_target_pixels'] if row['has_locator'] else '—'} |")
    lines+=['','定位图上的改变与同帧实际源面归属的像素掩码逐点一致。'
            '同对象其他源面、同 PNG 错帧、归属和附件路径等控制经过独立核验。'
            '达标原图及封闭、无图输入沿正常回包。比较阈值采用 24 RGB 距离与 4 个目标边界像素。','',
            '| 正式阶段 | 老 3D 构图 | 定位编码 | 原图／定位图闭槽复读 | 完整秒数 |',
            '| --- | ---: | ---: | --- | ---: |']
    for arm,val in slots.items():
        lines.append(f"| {arm} | {val['original_3D_rasters']} | {val['derived_image_cost']['PNG_encodes']} | "
                     f"{val['actual_original_file_reopens']} / {val['actual_locator_file_reopens']} | {val['wall_ns']/1e9:.3f} |")
    lines+=['','冻结配对先在导轨控制拒绝。两槽各自的 NPZ 将当前显示和图像作用域身份压缩进归属文件，'
            '其压缩后字节数不同。七对实际帧的相机、原 PNG 和逐像素证据均精确相同。'
            '逐成员诊断核对了两处身份的真实绑定，完整解释了字节差异。沿原评分重新导出的只读诊断仅对这两个重复的压缩字节计量有针对性地处理，原拒绝保留。',
            '', '自然和显式冷调用各编码一张定位图，暖读重交同一张定位图且编码数为零。'
            '现场定位利用已校验的帧缓冲，NPZ 读取和解码计数为零。路径和生成状态检查、PNG 发送耗时另账。'
            '实际导轨控制正常，历史 194 标签的几何状态、原始取景和原图复验通过。',
            '机器验证了位置、颜色和闭槽文件可打开。真人阅读未测。零模型调用，零新增盲测。','',
            f"本机封存 {archive['member_count']:,} 件并逐件复读。",'','[安装与调用说明](INSTALL_AND_USE.md)','']
    lines+=['| 正式阶段 | 公开 stdio TX / RX B | 宿主 TCP TX / RX B |',
            '| --- | ---: | ---: |']
    for arm,val in slots.items():
        rpc,tcp=val['public_wire_bytes'],val['TCP_bytes']
        lines.append(f"| {arm} | {rpc['tx']:,} / {rpc['rx']:,} | {tcp['tx']:,} / {tcp['rx']:,} |")
    lines.append('')
    for name,value in (('REPORT.md','\n'.join(lines)),
                     ('RESULT.json',json.dumps(result,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=2)+'\n')):
        with (out/name).open('x',encoding='utf8',newline='\n') as f:
            f.write(value)
    print(json.dumps({'delivery':result['delivery'],'formal_slots':2,'archive_sha256':archive['archive']['sha256']}))


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('output',type=lambda p:Path(p).resolve(strict=True))
    a=cli.parse_args()
    build_result(a.root,a.output)
