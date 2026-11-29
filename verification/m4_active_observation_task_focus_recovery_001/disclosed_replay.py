"""Replay current saved-source evidence through the actual product stdio entry."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile


def encode(data):
    return (json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf8')


def emit(path,value):
    with path.open('xb') as f:
        f.write(value if isinstance(value,bytes) else encode(value))


def child(runtime,scope):
    sys.path.insert(0,str(runtime))
    from human_eye_plugin import attention_raster, live_spatial_mcp, observation_focus, production_server
    from human_eye_plugin.live_service import LiveSpatialService

    raw=(scope/'CAPTURE.json').read_bytes()
    captures=json.loads(raw)
    rows=json.loads((scope/'REQUESTS.json').read_bytes())
    labels=[]
    active=None
    loaded=Path(observation_focus.__file__).resolve(strict=True)
    raster=Path(attention_raster.__file__).resolve(strict=True)
    public=Path(live_spatial_mcp.__file__).resolve(strict=True)
    assert loaded.is_relative_to(runtime.resolve(strict=True))
    assert raster.is_relative_to(runtime.resolve(strict=True))
    assert public.is_relative_to(runtime.resolve(strict=True))

    class CurrentSource:
        ended=False
        calls=0

        def capture_scene(self):
            assert not self.ended
            self.calls+=1
            return deepcopy(captures['scenarios'][active['asset']])

        def close(self):
            self.ended=True

    host=CurrentSource()
    config=scope/'config.json'
    observations=[]
    rasters=[]
    constructed=[]

    def replay_construct(actual_config):
        assert Path(actual_config).resolve(strict=True)==config.resolve(strict=True)
        service=LiveSpatialService(actual_config,host=host,production_mode=True)
        read=service._observe_active_observation
        old_record=service.record_event

        def observed(*args,**kw):
            label=active['label']
            count=len(rasters)
            start=time.perf_counter_ns()
            answer=read(*args,**kw)
            elapsed=time.perf_counter_ns()-start
            for frame in answer.get('constructed_frames',[]):
                for field in ('image_path','arrays_path'):
                    path=Path(frame[field]).resolve(strict=True)
                    assert path.is_relative_to(scope.resolve(strict=True)) and path.stat().st_size>0
            emit(scope/label/'PRODUCER.json',answer)
            observations.append(label)
            constructed.append(dict(label=label,in_service_ns=elapsed,actual_rasters=len(rasters)-count,
                                    raster_events=rasters[count:]))
            return answer

        def record(event,**payload):
            if event=='active_observation_render_attempt':
                rasters.append(dict(view=payload['view_name'],at_ns=time.perf_counter_ns()))
            return old_record(event,**payload)

        service._observe_active_observation=observed
        service.record_event=record
        return service

    # Use the real CLI option parser, resolver, dispatcher, stream writer and
    # EOF path. Only the live Blender host is replaced by the captured source.
    handle=live_spatial_mcp.LiveSpatialMCPServer.handle_jsonrpc_message
    def tracked(server, message):
        nonlocal active
        if message.get('method')!='tools/call':
            return handle(server,message)
        active=rows[len(labels)]
        labels.append(active['label'])
        start_rasters=len(rasters)
        start_reads=host.calls
        start=time.perf_counter_ns()
        try:
            assert message['params']['arguments']==active['arguments']
            return handle(server,message)
        finally:
            emit(scope/active['label']/'DISPATCH.json',dict(actual_rasters=len(rasters)-start_rasters,
                 host_reads=host.calls-start_reads, dispatch_ns=time.perf_counter_ns()-start))
    live_spatial_mcp.LiveSpatialMCPServer.handle_jsonrpc_message=tracked
    production_server.construct_live_service=replay_construct
    exit_code=production_server.main(['--config',str(config)])
    assert exit_code==0 and host.ended and labels==[r['label'] for r in rows]
    emit(scope/'CHILD_CLOSE.json',dict(passed=True,events=constructed,host_reads=host.calls,
            source_host_closed=host.ended,model_calls=0,formal_Blender=0,capture_sha256=sha256(raw).hexdigest(),
            runtime_source=dict(path=str(loaded),sha256=sha256(loaded.read_bytes()).hexdigest()),
            runtime_raster_source=dict(path=str(raster),sha256=sha256(raster.read_bytes()).hexdigest()),
            runtime_mcp_source=dict(path=str(public),sha256=sha256(public.read_bytes()).hexdigest())))
    return exit_code


def archived(prior, kind):
    register={
        'ordinary':('ORIGINAL_RUNTIME','RAW_INDEX','65f073a9149d4ef064c3563584055a067b84b2e886bc7a7e6365e6dca8329e3a',
                    '6b12e95156f967699790e0cc4a49b4890ef96a4f73b10d7f9f0d6a830f05080a'),
        'independent':('INDEPENDENT_RUNTIME','INDEPENDENT_INDEX','82b93f28c1bcf1c9ece946e9e7984580af33049e521e6139914d25dda9aa23a3',
                       'aefa12ac39c0315f914e9a724ca7e2a7e798401be7e4ecb3f8e4b3eeba5658f1')
    }
    bundle,index,bsha,isha=register[kind]
    frozen=prior/'sealed'
    original=frozen/(bundle+'.zip')
    with original.open('rb') as f:
        assert file_digest(f,'sha256').hexdigest()==bsha
    members=(frozen/(index+'.json')).read_bytes()
    assert sha256(members).hexdigest()==isha
    return ZipFile(original),json.loads(members)['members']


def member(bundle,manifest,prior,key):
    raw=bundle.read(key)
    auth=manifest[key]
    assert len(raw)==auth['bytes'] and sha256(raw).hexdigest()==auth['sha256']
    assert raw==(prior/key).read_bytes()
    return raw


def frozen_inputs(root):
    pre=root/'preflight'
    prior=root.parent/'M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001'
    admission=json.loads((pre/'ADMIN_ADMISSION.json').read_bytes())
    inputs=root/'review/disclosed_inputs'
    index=json.loads((inputs/'INDEX.json').read_bytes())
    assert index==admission['disclosed_cases']
    scenarios={}
    rows=[]

    def append(label,value):
        req=value['arguments']
        assert set(req)=={'query','task_instruction','include_image','response_detail'}
        assert req['query']=={'mode':'active_observation'} and req['include_image'] is True
        assert label not in scenarios
        scenarios[label]=value['capture']
        rows.append(dict(label=label,asset=label,arguments=req))

    bundle,manifest=archived(prior,'ordinary')
    with bundle:
        matrix=json.loads(member(bundle,manifest,prior,'preflight/TASK_MATRIX.json'))
        stock=json.loads(member(bundle,manifest,prior,'preflight/fixture/STOCK_CAPTURE_INDEX.json'))['scenarios']
        source={}
        for name,row in stock.items():
            # The registered raw capture can live in an earlier batch. In
            # either case it is byte-bound by the archived stock index.
            pin=row['raw']
            buf=Path(pin['path']).read_bytes()
            assert sha256(buf).hexdigest()==pin['sha256'] and len(buf)==pin['bytes']
            source[name]=json.loads(buf)
        for label,row in matrix['cases'].items():
            append(label,dict(arguments=row['arguments'],capture=source[row['asset']]))
    independent,manifest=archived(prior,'independent')
    with independent:
        for label in ('role02','role03','role04'):
            original=f'review/admin/blind_runs/{label}'
            data=json.loads(member(independent,manifest,prior,f'{original}/CAPTURE.json'))
            tx=json.loads(member(independent,manifest,prior,f'{original}/{label}/TX.bin'))
            append(label,dict(capture=data['scenarios']['frozen'],arguments=tx['params']['arguments']))
    for label,item in index.items():
        buf=(inputs/item['file']).read_bytes()
        assert sha256(buf).hexdigest()==item['sha256']
        append(label,json.loads(buf))
    assert len(rows)==11
    return dict(scenarios=scenarios),rows


def wrapper(root,arm,install):
    scope=root/'preflight/disclosed_replay'/arm
    captures,rows=frozen_inputs(root)
    scope.mkdir(parents=True,exist_ok=True)
    assert not any(scope.iterdir()), 'replay_attempt_would_replace_existing_wire'
    runtime=Path(install['installation']['path']).resolve(strict=True)
    capture=encode(captures)
    args=encode(rows)
    emit(scope/'CAPTURE.json',capture)
    emit(scope/'REQUESTS.json',args)
    emit(scope/'config.json',dict(schema_version='1.0',enabled=True,project_root=str(runtime),request_budget_s=30,
                  state_file='state.json',audit_file='audit.jsonl'))
    (scope/'STARTUP').mkdir()
    for row in rows:
        (scope/row['label']).mkdir()
    common=dict(protocolVersion='2025-03-26',capabilities={},
                clientInfo=dict(name='human-eye-task-focus-natural-stock-replay',version='1'))
    startup=[('STARTUP/initialize','initialize',common),('STARTUP/tools_list','tools/list',{})]
    body=[(row['label'],'tools/call',dict(name='human_eye_scene_observe',arguments=row['arguments'])) for row in rows]
    command=[sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),'child',str(runtime),str(scope)]
    begin=time.perf_counter_ns()
    with (scope/'PROCESS_STDERR.bin').open('xb') as stderr:
        proc=subprocess.Popen(command,cwd=scope,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr)
        clocks={}
        responses=[]
        try:
            with ThreadPoolExecutor(max_workers=1) as reader:
                try:
                    for i,(label,method,params) in enumerate(startup+body,1):
                        tx=encode(dict(jsonrpc='2.0',id=i,method=method,params=params))
                        stem=scope/label
                        tx_path=(stem.parent/(stem.name+'_TX.bin')) if i<=2 else stem/'TX.bin'
                        rx_path=(stem.parent/(stem.name+'_RX.bin')) if i<=2 else stem/'RX.bin'
                        emit(tx_path,tx)
                        start=time.perf_counter_ns()
                        proc.stdin.write(tx)
                        proc.stdin.flush()
                        rx=reader.submit(proc.stdout.readline).result(timeout=60)
                        elapsed=time.perf_counter_ns()-start
                        responses.append(rx)
                        emit(rx_path,rx)
                        answer=json.loads(rx)
                        assert answer['id']==i and 'error' not in answer
                        clocks[label]=dict(elapsed_ns=elapsed,request_bytes=len(tx),response_bytes=len(rx))
                    proc.stdin.close()
                    code=proc.wait(timeout=30)
                    trailing=proc.stdout.read()
                    assert trailing==b'' and code==0
                except BaseException:
                    if proc.poll() is None:
                        proc.kill()
                    raise
        except BaseException:
            if proc.poll() is None:
                proc.kill()
            code=proc.wait(timeout=30)
            emit(scope/'RESULT.json',dict(passed=False,closed_process_exit=code,cases=clocks,
                        process_ns=time.perf_counter_ns()-begin,model_calls=0,formal_Blender=0))
            raise
        finally:
            emit(scope/'PROCESS_STDOUT.bin',b''.join(responses))
    closed=json.loads((scope/'CHILD_CLOSE.json').read_bytes())
    initialize=json.loads((scope/'STARTUP/initialize_RX.bin').read_bytes())
    identity=initialize['result']['_meta']['human_eye']
    assert identity['source_kind']=='installed_distribution' and identity['source_sha256']==install['source_sha256']
    continued={row['label']:row for row in closed.pop('events')}
    cases={row['label']:dict(**clocks[row['label']],
        **{k:v for k,v in continued.get(row['label'],{}).items() if k!='actual_rasters'},
        **json.loads((scope/row['label']/'DISPATCH.json').read_bytes())) for row in rows}
    emit(scope/'RESULT.json',dict(**closed,cases=cases,public_envelopes=len(clocks),
            request_sha256=sha256(args).hexdigest(),process_ns=time.perf_counter_ns()-begin,closed_process_exit=code))
    captions={}
    for row in rows:
        name=row['label']
        rx=json.loads((scope/name/'RX.bin').read_bytes())['result']
        reply=json.loads(rx['content'][0]['text'])
        task=reply['facts']['task_focus']
        focus=reply['facts'].get('focus',{})
        selected=focus.get('sample') or {}
        captions[name]={'status':task['status'],'reason':task.get('reason'),'observation':reply['status'],
                        'pixels':selected.get('selected_surface_pixels',0),'reads':cases[name]['host_reads'],
                        'rasters':cases[name]['actual_rasters'],
                        'work':reply.get('work',{}).get('task_focus',{})}
    if arm=='A':
        assert captions['role01']['reason']=='unsupported_instruction' and captions['role01']['reads']==0
        for label in ('floor_with_tessellated_l_plate','floor_with_tessellated_ring'):
            assert captions[label]['reason']=='projected_footprint_budget' and captions[label]['work']['footprint_clip_checks']==8192
            assert captions[label]['rasters']==captions[label]['work']['surface_pair_count']==0
    else:
        for label in ('role01','floor_with_tessellated_l_plate','floor_with_tessellated_ring'):
            assert captions[label]['status']=='resolved' and captions[label]['pixels']>=16
    emit(scope/'OBSERVED.json',{'passed':True,'received_tasks':captions,'source_sha256':install['source_sha256'],
                                 'actual_business_calls':len(captions),'formal_Blender':0,'model_calls':0})
    print(arm,json.dumps(captions,ensure_ascii=False),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='child':
        raise SystemExit(child(Path(sys.argv[2]),Path(sys.argv[3])))
    root=Path(sys.argv[1]).resolve(strict=True)
    arm=sys.argv[2]
    assert root.name=='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001' and arm in ('A','B')
    custody=(root.parent/'M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001/preflight/INSTALL_CUSTODY.json'
             if arm=='A' else root/'preflight/INSTALL_CUSTODY.json')
    wrapper(root,arm,json.loads(custody.read_bytes()))
