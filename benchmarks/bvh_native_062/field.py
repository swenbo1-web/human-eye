"""Paired private Blender requests, exact images, service memory and EOF closure."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import ctypes
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent),str(HERE.parent/'bvh_ordered')]
from bvh_ordered.field import load, monitored
from run_bvh_live_051 import check, equivalent, installed, save, sha


class ProcessMemory(ctypes.Structure):
    _fields_=[('cb',ctypes.c_ulong),('faults',ctypes.c_ulong)]+[
        (k,ctypes.c_size_t) for k in ('peak_ws','ws','peak_paged','paged','peak_np','np',
                                      'page','peak_commit','private')]


def memory(handle):
    data=ProcessMemory()
    data.cb=ctypes.sizeof(data)
    check(ctypes.windll.psapi.GetProcessMemoryInfo(handle,ctypes.byref(data),data.cb),'service process memory counters')
    return {k:getattr(data,k) for k in ('ws','peak_ws','private','peak_commit')}


def loaded_kernel(handle):
    api=ctypes.windll.psapi
    modules=(ctypes.c_void_p*2048)()
    needed=ctypes.c_ulong()
    check(api.EnumProcessModules(handle,modules,ctypes.sizeof(modules),ctypes.byref(needed)) and
          needed.value<=ctypes.sizeof(modules),'loaded image inventory')
    path=ctypes.create_unicode_buffer(2048)
    for item in modules[:needed.value//ctypes.sizeof(ctypes.c_void_p)]:
        size=api.GetModuleFileNameExW(handle,ctypes.c_void_p(item),path,len(path))
        check(0<size<len(path),'loaded image path')
        if path.value.lower().endswith('\\_human_eye_kernels.pyd'):
            return str(Path(path.value).resolve())
    return None


def service(release,host,folder,query,image):
    entry,binding=installed(release)
    folder.mkdir()
    config=folder/'connector.json'
    identity=binding['identity']
    save(config,dict(schema_version='1.0',enabled=True,observe_on_prompt=False,
        project_root=binding['site_packages'],request_budget_s=30.,state_file=str(folder/'state.json'),
        audit_file=str(folder/'audit.jsonl'),expected_identity=dict(build_id=identity['build_id'],
        mode='live',source_kind='installed_distribution'),blender=dict(host=host.host,port=host.port,timeout_s=30.)))
    times,mem,answers,images={},{},{},{}
    with (folder/'stderr.txt').open('wb') as err, ThreadPoolExecutor(max_workers=1) as reader:
        launch=perf_counter_ns()
        proc=subprocess.Popen([binding['dependency_python'],'-I','-B',str(entry),'serve','--config',str(config)],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=err)
        worker=None
        seq=0
        def send(obj):
            proc.stdin.write(json.dumps(obj,separators=(',',':')).encode()+b'\n')
            proc.stdin.flush()
        def call(method,params):
            nonlocal seq
            seq+=1
            start=perf_counter_ns()
            send(dict(jsonrpc='2.0',id=seq,method=method,params=params))
            raw=reader.submit(proc.stdout.readline).result(timeout=62)
            end=perf_counter_ns()
            response=json.loads(raw)
            check(response.get('id')==seq and 'result' in response,'stdio response')
            return response['result'],end-start,end
        try:
            init,_,_=call('initialize',dict(protocolVersion='2025-03-26',capabilities={},
                                           clientInfo=dict(name='native062',version='1')))
            meta=init['_meta']['human_eye']
            check(all(meta.get(k)==v for k,v in identity.items()) and meta['source_file_count']==len(binding['source_files']),
                  'running installed identity')
            send(dict(jsonrpc='2.0',method='notifications/initialized'))
            catalog,_,_=call('tools/list',{})
            check(any(t['name']=='human_eye_scene_observe' for t in catalog['tools']),'tool catalog')
            startup=json.loads((folder/'audit.jsonl').read_bytes().splitlines()[0])
            check(startup['event']=='request_trace' and startup['trace']['operation']=='startup.service_construct',
                  'worker startup event')
            pid=startup['pid']
            open_process=ctypes.windll.kernel32.OpenProcess
            open_process.restype=ctypes.c_void_p
            worker=ctypes.c_void_p(open_process(0x100000|0x400|0x10,False,pid))
            check(worker.value,'open the actual engine process')
            mem['ready']=memory(worker)
            for label in ('first','repeat'):
                result,elapsed,end=call('tools/call',dict(name='human_eye_scene_observe',arguments=dict(
                    session_id='native062',query=query,include_image=image,response_detail='full')))
                times[label]=elapsed
                if label=='first':
                    times['launch_to_first']=end-launch
                mem[label]=memory(worker)
                check(not result.get('isError'),repr(result)[:420])
                body=json.loads(result['content'][0]['text'])
                save(folder/(label+'.json'),body)
                check(body['status']=='complete' and body['result_kind']==query['mode'],'complete response: '+str(body)[:380])
                answers[label]=body
                images[label]=[hashlib.sha256(base64.b64decode(item['data'],validate=True)).hexdigest()
                               for item in result['content'] if item['type']=='image']
                check(bool(images[label])==image,'requested image delivery')
            module=loaded_kernel(worker)
            if module:
                check(Path(module)==(release/'native'/'_human_eye_kernels.pyd').resolve(),'expected native image')
            if image or query['mode']=='surface_nearest':
                check(bool(module)==(release/'native'/'_human_eye_kernels.pyd').is_file(),'native dispatch in service')
        finally:
            begin=perf_counter_ns()
            proc.stdin.close()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            finally:
                proc.stdout.close()
                if worker:
                    exited=ctypes.windll.kernel32.WaitForSingleObject(worker,2000)
                    ctypes.windll.kernel32.CloseHandle(worker)
                    check(exited==0,'engine worker exit')
            times['close']=perf_counter_ns()-begin
            check(proc.returncode==0,'normal service exit')
    audit=[json.loads(row) for row in (folder/'audit.jsonl').read_bytes().splitlines()]
    work=[v['task_work'] for v in audit if v['event']=='observe' and 'task_work' in v]
    if not image:
        check(len(work)==2 and work[0]['kernel_calls']>0 and work[1]['kernel_calls']==0 and work[1]['result_cache_hit'],
              'fresh work and cached repeat')
    check(all(event.get('pid',pid)==pid for event in audit),'consistent audited engine PID')
    return dict(ns=times,mem=mem,images=images,module=module,calls=[v.get('kernel_calls') for v in work],
                pid=pid,launcher_pid=proc.pid),answers


def prepare(root, previous):
    base=load(previous/'PLAN.json')
    heavy=load(previous/'heavy/PLAN.json')
    new=load(root/'INSTALL.json')
    assets=dict(base['scenes'],G508=heavy['scenes']['G508'],Dense=dict(
        asset='D:/he_m4_target_002/assets_01/main.blend',
        asset_sha256='2d7c48f01665588bd7cfc93280ea50b559f4dc08196738c504ea56c88c75a164'))
    plan=dict(arms=dict(base=base['arms']['python']['release'],cpp=new['release']),
              scenes={n:assets[n] for n in ('G508','Dense','G60','Assembly')},
              rounds=8,order='AB/BA alternating; neutral service reads before each timed pair',
              primary='paired first-request median >=5% and >=6/8 windows faster on G508 and Dense separately',
              controls='report first/repeat/launch/EOF and per-process peak working set/private commit; compare all outputs',
              **{k:base[k] for k in ('blender','blender_sha256','helper','helper_sha256')})
    if not (root/'PLAN.json').exists(): save(root/'PLAN.json',plan)
    check(load(root/'PLAN.json')==plan,'frozen field plan')


def run(root,names,limit,independent=False):
    plan=load(root/'PLAN.json')
    check(all(sha(Path(plan[k]))==plan[k+'_sha256'] for k in ('helper','blender')),'field program pins')
    spec=importlib.util.spec_from_file_location('field_native',plan['helper'])
    helper=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    for i in range(min(limit,plan['rounds'])):
        for name in names[i%len(names):]+names[:i%len(names)]:
            case=plan['scenes'][name]
            asset=Path(case['asset'])
            check(sha(asset)==case['asset_sha256'],'fixture hash')
            image=name=='Dense'
            query=(dict(mode='active_observation') if image else
                   dict(mode='surface_nearest',objects=[dict(name=case['focal'])]) if name=='G508' else
                   dict(mode='surface_scan',threshold_m=.005))
            folder=root/('independent' if independent else 'field')/name/str(i+1)
            folder.mkdir(parents=True,exist_ok=True)
            accepted=folder/'accepted.json'
            attempt=0
            while not accepted.exists():
                attempt+=1
                slot=folder/f'try_{attempt:02d}'
                if slot.exists(): continue
                slot.mkdir()
                order=['base','cpp'] if i%2==0 else ['cpp','base']
                measures,bodies={},{}
                with monitored(root,slot) as occupancy:
                    for group in ([[k] for k in order] if independent else [order]):
                        native_dir=slot/('native_'+group[0] if independent else 'native')
                        host=helper.NativeSession.start(blender=Path(plan['blender']),asset=asset,workspace=native_dir,
                            condition='P',deadline_ns=perf_counter_ns()+180_000_000_000,max_calls=28,
                            expected_asset_sha256=case['asset_sha256'])
                        try:
                            if not independent:
                                service(Path(plan['arms']['base']),host,slot/'conditioning',query,image)
                            for key in group:
                                measures[key],bodies[key]=service(Path(plan['arms'][key]),host,slot/key,query,image)
                        finally:
                            closed=host.close()
                            check(closed['process_reaped'] and closed['exit_code']==0 and not closed['error'] and
                                  closed['source_file_unchanged'] and closed['protected_files_unchanged'],'Blender closure')
                for label in ('first','repeat'):
                    a,b=bodies['base'][label],bodies['cpp'][label]
                    if image:
                        check(measures['base']['images'][label]==measures['cpp']['images'][label],'PNG pixels')
                        compare_frames(a,b)
                    else:
                        if independent:
                            for body in (a,b):
                                body['binding']={k:v for k,v in body['binding'].items()
                                    if k not in ('scene_revision','scene_fingerprint','document_epoch')}
                        equivalent(a,b,nearest=name=='G508')
                        check(a['coverage']==b['coverage'],'exact coverage')
                save(slot/'result.json',dict(measures=measures,order=order,asset=case['asset_sha256']))
                if not any(s['external'] for s in occupancy):
                    save(accepted,dict(attempt=slot.name,sha256=sha(slot/'result.json')))
                    print(name,i+1,[(k,round(v['ns']['first']/1e6,2)) for k,v in measures.items()],flush=True)


def compare_frames(a,b):
    check(len(a['frames'])==len(b['frames'])>0,'frame count')
    for left,right in zip(a['frames'],b['frames']):
        for key in ('view_name','image_sha256','arrays_sha256'):
            check(left[key]==right[key],'frame evidence '+key)


def functional(root):
    source=load(root/'PLAN.json')
    dest=root/'functional'
    dest.mkdir(exist_ok=True)
    plan={k:source[k] for k in ('blender','blender_sha256','helper','helper_sha256')}
    plan.update(arms={name:{'release':source['arms'][arm]} for name,arm in [('base','base'),('candidate','cpp')]},
                contract_rounds=dict(light=2,ranking_and_relations=1,region=1,scan=1))
    save(dest/'PLAN.json',plan)
    subprocess.run([sys.executable,'-I','-B',str(HERE.parent/'bvh_ordered/scan_contracts.py'),str(dest)],check=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--previous',type=Path,required=True)
    parser.add_argument('--cases',nargs='+',default=['G508','Dense','G60','Assembly'])
    parser.add_argument('--rounds',type=int,default=8)
    parser.add_argument('--independent',action='store_true',help='fresh Blender and service for each arm')
    parser.add_argument('--functional',action='store_true')
    args=parser.parse_args()
    prepare(args.root,args.previous)
    if args.functional:
        functional(args.root)
        sys.exit(0)
    if args.independent:
        path=args.root/'INDEPENDENT_PLAN.json'
        design=dict(rounds=8,order='AB/BA, separate fresh Blender with no prior service or capture in either arm',
                    primary='same two >=5% median/6 of 8 first-request gates; report all four controls and memory',
                    reason='shared-host conditioning with the baseline gave different first capture costs')
        if not path.exists(): save(path,design)
        check(load(path)==design,'frozen independent-host confirmation')
    run(args.root,args.cases,args.rounds,args.independent)
