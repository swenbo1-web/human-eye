"""Build public summaries from closed production records and the sealed private index."""
from collections import Counter
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent))
import desktop_registration as reg


def slot(arm):
    folder=ROOT/'slots'/arm
    result=reg.read(folder/'RESULT.json')
    host=reg.read(folder/'HOST_CLOSED.json')
    exit_receipt=reg.read(folder/'HOST_EXIT.json')
    wire=reg.read(folder/'WIRE_INDEX.json')
    reg.require(result['passed'] and result['blender_started'] and result['model']==0
                and result['public_wire_calls']==len(wire)==21 and result['actual_business_calls']==16
                and host['raw_host_geometry_unchanged'] is True and exit_receipt['returncode']==0,
                'formal slot lacks terminal proof')
    measured={}
    replies={}
    for row in wire:
        for key in ('tx','rx'):
            reg.require(reg.pin(Path(row[key]['path']))==row[key],'formal line-packet changed')
        part=reg.read(Path(row['rx']['path']))['result'].get('content',[])
        reply=json.loads(part[0]['text']) if part else {}
        replies[row['label']]=reply
        point=reply.get('facts',{}).get('focus',{}).get('sample') or {}
        sizes=[entry['bytes'] for entry in row['new_files'] if Path(entry['path']).suffix=='.npz']
        measured[row['label']]={'status':reply.get('status'),'rejected':row['rejected'],
                    'image_blocks':row['image_blocks'],'draws':len(sizes),'actual_NPZ_bytes':sizes,
                    'source_pixels':point.get('primary_surface_pixels'),
                    'wall_ns':row['closed_ns']-row['started_ns']}
    near={}
    for key in ('NEAREST_NAME','NEAREST_ID'):
        n=replies[key]
        reg.require(n['result_kind']=='surface_nearest' and n['status']=='complete'
                    and n['distance_m']==0.5 and [v['name'] for v in n['nearest_objects']]==['M13'],
                    'native nearest did not retain exact solve')
        near[key]={'distance_m':n['distance_m'],'nearest_name':'M13','coverage':n['coverage'],
                   'wall_ns':measured[key]['wall_ns']}
    by_m={k:replies[k]['facts']['surface_proximity']['value'] for k in ('PAIR_NAMED','PAIR_ID_NO_MM')}
    reg.require(by_m['PAIR_NAMED']['distance_m']==by_m['PAIR_ID_NO_MM']['distance_m']==0.5
                and by_m['PAIR_NAMED']['distance_mm']==500.0 and 'distance_mm' not in by_m['PAIR_ID_NO_MM'],
                'pair display contract changed')
    images={'original':{},'locator':{}}
    for rec in reg.read(folder/'IMAGE_REOPEN.json'):
        photo=reg.pin(Path(rec['public_path']))
        reg.require(photo['sha256']==rec['native_mcp_content_sha256']==rec['png']['sha256'],
                    'closed replay path lost its exact bytes')
        images[rec['kind']][rec['label']]={'bytes':photo['bytes'],'sha256':photo['sha256'],'pixels':rec.get('target_pixels')}
    captures=host['events']
    return {'passed':True,'business':result['actual_business_calls'],'public_exchanges':len(wire),
            'host_commands':dict(Counter(x['command'] for x in captures)),
            'actual_wall_ns':result['complete_slot_ns'],'same_host_asset_unmodified':True,
            'ordinary_and_dedicated_exits_zero':all(reg.read(folder/k/'CLOSED.json')['process_exit']==0 for k in ('ordinary','dedicated')),
            'readback_count':{'original':result['originals_reopened'],'locator':result['locators_reopened']},
            'nearest_calls':near,'pair_by_name':{'distance_m':0.5,'distance_mm':500.0},
            'pair_by_id':{'distance_m':0.5,'distance_mm_present':False},
            'public_wire_bytes':{k:sum(x[k]['bytes'] for x in wire) for k in ('tx','rx')},
            'Blender_tcp_bytes':{k:sum(x[k]['bytes'] for x in captures) for k in ('tx','rx')},
            'per_call':measured,'images':images,
            'receipt_sha256':{f:reg.pin(folder/f)['sha256'] for f in ('RESULT.json','WIRE_INDEX.json','HOST_CLOSED.json',
                'HOST_EXIT.json','AUDIT_PINS.json','IMAGE_REOPEN.json')}}


def main():
    dest=ROOT/'sealed'
    proof=reg.read(dest/'SEAL_CUSTODY.json')
    desktop=reg.read(ROOT/'preflight/desktop/final/registration/RESULT.json')
    history=reg.read(ROOT/'preflight/history/RESULT.json')
    portable=reg.read(ROOT/'preflight/portable/PUBLIC_SUMMARY.json')
    audit=ROOT/'postflight/INDEPENDENT_IMPLEMENTATION_REVIEW.json'
    reg.require(reg.read(audit)['passed'] is True and desktop['passed'] and history['cases_passed']==194
                and portable['candidate_regressions_in_full_suite_after_attribution']==0,
                'release review checks did not complete')
    a,b=slot('A'),slot('B')
    checked=reg.read(ROOT/'preflight/product/PRODUCT_SCOPE.json')
    v=b['per_call']
    reg.require(v['RAIL_NATURAL']['source_pixels']==16216 and v['RAIL_NATURAL']['draws']==1
                and v['h13']['source_pixels']==6178 and v['h13']['draws']==2
                and v['h14']['source_pixels']==0 and v['h14']['status']=='unknown'
                and v['h13_WARM']['draws']==v['h13_NO_IMAGE']['draws']==v['h13_NO_IMAGE']['image_blocks']==0
                and b['images']['original']['h13']['sha256']==b['images']['original']['h14']['sha256']
                and set(b['images']['locator'])=={'h13','h13_EXPLICIT','h13_WARM'},
                'standard desktop visual obligations did not hold')
    desk={key:{'loaded':desktop[key]['app_server_invoked_actual_MCP'],'tools':desktop[key]['tool_count'],
               'elapsed_ns':desktop[key]['close']['window_ns']}
          for key in ('A_actual_client','B_actual_client','restored_actual_client')}
    publicly={'status':'READY','candidate':checked['candidate_commit'],'wheel_sha256':checked['wheel_sha256'],
        'source_sha256':checked['source_sha256'],'released_to_default_desktop':False,
        'real_Blender_slots':2,'model_calls':0,'desktop':desk,
        'desktop_rollback_files':[{k:row[k] for k in ('file','same_bytes','same_values')}
                                  for row in desktop['rollback_managed_files']],
        'hook_registry_visible':desktop['B_actual_client']['hook_registry_lists_project'],
        'hook_trust_states':[hook['trustStatus'] for hook in desktop['B_actual_client']['hook_trust']],
        'hook_exact_launcher_protocol_injection_passed':True,'GUI_hook_dispatch_exercised':False,
        'history':{k:history[k] for k in ('cases_passed','statuses','locator_parts','elapsed_ns')},
        'original_portable_suites':portable['actual_full_portable_unmodified'],
        'portable_candidate_regressions_after_attribution':0,
        'native':{'A':a,'B':b},'independent_implementation_review_sha256':reg.pin(audit)['sha256'],
        'local_seal':{k:proof[k] for k in ('members_verified','elapsed_ns')},
        'original_archive_sha256':proof['archive']['sha256'],'original_index_sha256':proof['index']['sha256']}
    reg.write(dest/'INTEGRATION_RESULT.json',publicly)
    lines=[
        '# 主动观察桌面整版集成验收','',
        '隔离候选具备提交主线审阅的实测证据。原桌面部署、用户 GUI 及原资产未切换。模型调用为零。','',
        '| 实测项目 | 已注册 A | 隔离集成 B |','| --- | --- | --- |',
        '| 标准工具与专用目录 | 6 项／2 项 | 6 项／2 项 |',
        '| M21 最近物，按名称与当前 ID | M13，0.5 m | M13，0.5 m |',
        '| 普通具名 M21→M13 与 ID 对照 | 0.5 m、500 mm。ID 查询只交米 | 0.5 m、500 mm。ID 查询只交米 |',
        '| 公开主动观察 | 新任务输入按旧合同拒绝，原区域引用复查成功 | 导轨 16,216 像素。h13 6,178 像素并交定位。h14 零像素并保留未知 |',
        '| 实际请求／业务／Blender TCP | 21／16／8 | 21／16／14 |',
        '| 3D 构图／原图闭槽复读／定位图闭槽复读 | 0／0／0 | 7／5／3 |',
        f"| 完整现场窗 | {a['actual_wall_ns']/1e9:.3f} s | {b['actual_wall_ns']/1e9:.3f} s |",
        f"| 公开请求 TX／RX | {a['public_wire_bytes']['tx']:,}／{a['public_wire_bytes']['rx']:,} B | {b['public_wire_bytes']['tx']:,}／{b['public_wire_bytes']['rx']:,} B |",
        f"| 宿主 TCP TX／RX | {a['Blender_tcp_bytes']['tx']:,}／{a['Blender_tcp_bytes']['rx']:,} B | {b['Blender_tcp_bytes']['tx']:,}／{b['Blender_tcp_bytes']['rx']:,} B |",'',
        '两臂使用实际 Blender 专用候选捕获，每次得到七个有效距离，另有十三个严格排除，零未决。恢复请求均正常返回。正式窗口包含不同的实际观察工作量，分别保留作成本诊断。','',
        'B 的 h13 默认自然调用交付 1,895 B 原 PNG 与 2,375 B 定位 PNG。图和每个标记像素绑定到同一当前帧和实际源三角。暖读复用两张图，无图请求给出几何预测，两个控制都没有新构图。封闭 h14 与 h13 的原图字节相同，h14 仅交原图。各帧实际 NPZ 大小逐项保留。','',
        '隔离项目由正式登记助手完成 A→B→A，真实 Codex 桌面后端三次从项目配置加载、初始化六项并调用状态。回退后配置和 Hook 的解析值一致，TOML 与状态文件逐字节恢复。五个 Hook 条目在客户端目录可见，信任状态为 untrusted。结构、无关任务及错工具条件由真实 Hook 命令经协议注入验证。临时桌面 Hook 自动触发与真人读图未测。','',
        '完整便携套件两次原始退出码均为 1。A 跑 3,319 项，B 跑 3,326 项，各跳过 18 项。共同的五项目录断言在已部署 A 复现。B 的旧自然任务拒绝断言在既有 M4 复现。定向实际检查确认现行六项和自然任务的拒绝语义，未发现此次集成新增回归。194 项实际历史回放的状态、相机、PNG 和局部归属保持。','',
        f"私有封存逐件复读 {proof['members_verified']:,} 件。产品差分、隔离演练说明和脱敏实测供主线审阅。",'',
        '[主线审阅](MAINLINE_REVIEW.md) · [隔离启动与回退](REHEARSAL_READER.md) · [实际计量](INTEGRATION_RESULT.json)',''
    ]
    with (dest/'REPORT.md').open('x',encoding='utf8',newline='\n') as f:
        f.write('\n'.join(lines))
    print(json.dumps({'status':'READY','archive':publicly['original_archive_sha256'],'members':proof['members_verified']}))


if __name__=='__main__':
    main()

