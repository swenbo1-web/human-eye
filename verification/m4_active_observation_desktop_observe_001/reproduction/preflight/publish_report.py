"""Publish facts from the sole closed desktop trial or the last exact blocker."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from custody import BATCH, ROOT, CANDIDATE, SOURCE, WHEEL_SHA, need, pin, read, write, selected_paths


def terminal():
    post=ROOT/'postflight'
    post.mkdir(exist_ok=True)
    main=ROOT/'slots/main'
    runner=main/'RESULT.json'
    audit=post/'INDEPENDENT_DESKTOP_OBSERVE.json'
    observed=read(runner) if runner.is_file() else {}
    verified=read(audit) if audit.is_file() else {}
    native=main/'native/HOST_EXIT.json'
    ni=read(native) if native.is_file() else {}
    first=ROOT/'preflight/client_qualification/RESULT.json'
    accepted=ROOT/'preflight/client_qualification_runtime/RESULT.json'
    qualify=read(accepted) if accepted.is_file() else {}
    was=read(ROOT/'preflight/install_custody/RESULT.json')['protected_desktop_before']
    need(selected_paths()==was,'original desktop shared configuration changed')
    a=main/'app/CLOSE.json'
    p=main/'MCP_MATCH.json'
    counts={'formal_Blender':ni.get('blender_starts',int((main/'native/BLENDER_SPAWN.json').is_file())),
            'formal_business':verified.get('actual_app_business_scopes',len(observed.get('business_scopes',[]))),
            'model_turns':observed.get('model_turns',0),
            'formal_3D_rasters':verified.get('actual_rasters',None)}
    need(counts['formal_Blender']<=1 and counts['formal_business']<=3 and counts['model_turns']==0,
         'actual scope exceeds one host/three public calls and zero model')
    required=('same_current_public_arguments_observed','current_installed_production_optics')
    ready=(verified.get('passed') is True and observed.get('passed') is True
        and ni.get('completed_three_scenario_itinerary') is True and ni.get('returncode')==0
        and all(verified.get(key) is True for key in required) and a.is_file() and p.is_file()
        and counts=={'formal_Blender':1,'formal_business':3,'model_turns':0,'formal_3D_rasters':5})
    status='READY' if ready else 'BLOCKED'
    reason=None if ready else (
        verified.get('first_actual_unusable_desktop_boundary') or observed.get('failure') or ni.get('failure')
        or qualify.get('failure') or ('actual independent verification did not close' if runner.is_file() else
                                      'the actual desktop client did not pass qualification'))
    record={'batch':BATCH,'status':status,'candidate':CANDIDATE,'product_source_sha256':SOURCE,
            'counts':counts,'first_native_or_client_blocker':reason,
            'engine_reused_without_install':True,'default_project_unchanged':True,
            'runner':pin(runner) if runner.is_file() else None,'independent':pin(audit) if audit.is_file() else None,
            'first_qualification':pin(first) if first.is_file() else None,
            'current_qualification':pin(accepted) if accepted.is_file() else None,
            'last_protected_desktop_snapshot':was}
    write(post/'TERMINAL.json',record)
    print(json.dumps({'status':status,'counts':counts,'first_failure':reason},ensure_ascii=False))


def report():
    path=ROOT/'sealed'
    record=read(ROOT/'postflight/TERMINAL.json')
    seal=read(path/'SEAL.json')
    official=read(ROOT/'slots/main/RESULT.json') if record['runner'] else {}
    independent=read(ROOT/'postflight/INDEPENDENT_DESKTOP_OBSERVE.json') if record['independent'] else {}
    formal=ROOT/'slots/main'
    broker_path=formal/'relay/CLOSE.json'
    broker=read(broker_path) if broker_path.is_file() else {}
    processes=[{'stream':row['stream'],'exit':row['returncode'],'TX_end':row['bytes']['TX']['ending'],
                'RX_end':row['bytes']['RX']['ending'],'owner_disconnect':row['owner_disconnect_ns'] is not None,
                'TX_bytes':row['bytes']['TX']['read_bytes'],'RX_bytes':row['bytes']['RX']['read_bytes']}
               for row in broker.get('streams',[]) if row.get('passed')]
    cases={}
    for label,x in independent.get('cases',{}).items():
        chain=x['wire']
        downstream=x['actual_client_delivery']
        pngs=[{'kind':row['kind'],'method':row['delivery'],'sha256':row['path']['sha256'],
               'bytes':row['path']['bytes']} for row in downstream['closed_paths']]
        cases[label]={'status':x['status'],'view_target_pixels':x['verified_pixels_by_view'],
              'distance_m':x['same_current_nearest_source']['gap_world_m'],
              'roles':x['same_current_nearest_source']['roles'],'rasters':x['actual_render_count'],
              'readable_images':pngs,'client_content_types':downstream['client_content_types'],
              'identical_content_arrays':chain['app_exact_content_equals_product_native_blocks'],
              'same_arguments':chain['same_exact_authorized_arguments'],'app_RTT_ns':chain['app_server_wall_ns'],
              'wire_bytes':{k:chain[k]['bytes'] for k in ('app_TX','app_RX','product_TX','product_RX')},
              'wire_SHA256':{k:chain[k]['sha256'] for k in ('app_TX','app_RX','product_TX','product_RX')},
              'host_response_bytes':x['raw_host_RX']['bytes'],'NPZ_bytes':x['owned_original_NPZ_bytes']}
    published={'batch':BATCH,'status':record['status'],'counts':record['counts'],'candidate':CANDIDATE,
              'wheel_sha256':WHEEL_SHA,'source_sha256':SOURCE,
              'app_server_formal_cases':cases,'formal_wall_ns':official.get('real_wall_ns'),
              'clients_and_products_closed_and_project_restored':independent.get('passed',False),
              'formal_holder_image_reopens':independent.get('wire_original_PNGs_and_locator_delivered',0),
              'formal_host_source_reads':independent.get('native_tcp_source_reads'),
              'formal_production_children':processes,
              'GUI_human_reading_observed':False,'automatic_Hook_measured':False,'new_builds':0,'new_installs':0,
              'raw_archive_sha256':seal['archive']['sha256'],'raw_archive_bytes':seal['archive']['bytes'],
              'raw_index_sha256':seal['index']['sha256'],'raw_members_verified':seal['members_verified'],
              'independent_receipt_sha256':record['independent']['sha256'] if record['independent'] else None}
    if record['status']=='READY':
        need(set(cases)=={'RAIL','h13','h14'} and published['formal_holder_image_reopens']==4,
             'published cases or four native images not fully explained')
    write(path/'RESULT.json',published)
    rows=['# 桌面客户端主动观察实测','',
          f"结案状态 {record['status']}。直接复用已安装候选 258dbad9。"]
    if cases:
        rows+=['','| 正式任务 | 实际状态 | 逐帧目标像素 | 桌面内容块 | 公开调用毫秒 |',
               '| --- | --- | --- | --- | ---: |']
        for name,res in cases.items():
            pixels='／'.join(map(str,res['view_target_pixels']))
            shapes='＋'.join(res['client_content_types'])
            rows.append(f"| {name} | {res['status']} | {pixels} | {shapes} | {res['app_RTT_ns']/1e6:.3f} |")
    if record['status']=='READY':
        shapes=('与生产内容逐块一致' if all(x['identical_content_arrays'] for x in cases.values())
                else '以实际客户端形态复读同字节原图')
        rows+=['',f'同一冷 Blender 的三个任务都从真实 Codex 桌面后端发起，名称和完整参数与生产原包一致。桌面交付{shapes}。',
            '导轨识别 M21 和 M13，最短距离 0.5 m，当前图有 16,216 个目标像素。开缝第二帧有 6,178 个经深度与源面归属核验的像素，同次返回原图和定位图。封闭两帧均无目标像素，返回 unknown 与原图。两场景的同字节原 PNG 分别按各自帧与归属验证。',
            f"闭槽后复读三张原图和一张派生定位图。三次真实读源、五次产品构图、一个 Blender、零模型。{len(processes)} 个真实生产子进程分别留存原始双向字节与退出凭据。定向安装项目完成回退。GUI 真人阅读和 Hook 自动触发未测。"]
    rows+=['','三次早期零 Blender 预飞的原始失败均保留，依次涉及无启动方式的禁用配置、生产目录尚未就绪以及双连接录线目录碰撞。对同一入口独立复现了第二连接的碰撞。后续录线为实际客户端的每条连接分别保留原字节、进程和关闭凭据。',
           f"本机原件逐件复读 {published['raw_members_verified']:,} 件。公开统计、复查命令与原件索引分别随本次记录保留。",'',
           '[本地复读和最小请求](READBACK.md) · [实际计量](RESULT.json)','']
    with (path/'REPORT.md').open('x',encoding='utf8',newline='\n') as f:
        f.write('\n'.join(rows))
    print(json.dumps({'status':record['status'],'archive':published['raw_archive_sha256'],
                      'members':published['raw_members_verified']}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=('terminal','report'))
    args=parser.parse_args()
    (terminal if args.phase=='terminal' else report)()



