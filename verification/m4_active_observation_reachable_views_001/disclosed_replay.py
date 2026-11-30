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



def frozen_inputs(root):
    prior=root.parent/'M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
    sealed=prior/'sealed'
    admission=json.loads((root/'preflight/ADMIN_ADMISSION.json').read_bytes())
    scenarios={}
    rows=[]
    source_receipts={}
    def append(label, capture, args, recorded):
        assert label not in scenarios
        assert set(args)=={'query','task_instruction','include_image','response_detail'}
        assert args['query']=={'mode':'active_observation'} and args['include_image'] is True
        scenarios[label]=capture
        rows.append(dict(label=label,asset=label,arguments=args))
        frames=[b for b in recorded['content'] if b['type']=='image']
        import base64
        body=json.loads(recorded['content'][0]['text'])
        focus=body['facts'].get('focus',{})
        role=body['facts']['task_focus']
        source_receipts[label]={'observation':body['status'],'resolution':role['status'],'reason':role.get('reason'),
                                'pixels':(focus.get('sample') or {}).get('selected_surface_pixels',0),
                                'image_sha256':[sha256(base64.b64decode(b['data'],validate=True)).hexdigest() for b in frames]}
    def archive(bundle_name,index_name,expected_zip,expected_index,field):
        with (sealed/bundle_name).open('rb') as f:
            assert file_digest(f,'sha256').hexdigest()==expected_zip
        index=(sealed/index_name).read_bytes()
        assert sha256(index).hexdigest()==expected_index
        return ZipFile(sealed/bundle_name),json.loads(index)[field]
    def member(bundle,index,key):
        raw=bundle.read(key)
        record=index[key]
        assert sha256(raw).hexdigest()==record['sha256'] and len(raw)==record['bytes']
        assert raw==(prior/key).read_bytes()
        return json.loads(raw)
    z, idx=archive('ORIGINAL_RUNTIME.zip','RAW_INDEX.json',admission['sealed_engineering_sha256'],
                  '897a25f779a63dfaa640682a4644d04f8576ace347bc0818e65e51097aa3013f','members')
    with z:
        prefix='preflight/disclosed_replay/B'
        stock=member(z,idx,prefix+'/CAPTURE.json')['scenarios']
        requests=member(z,idx,prefix+'/REQUESTS.json')
        assert len(stock)==len(requests)==11
        for item in requests:
            label=item['label']
            req=member(z,idx,f'{prefix}/{label}/TX.bin')
            reply=member(z,idx,f'{prefix}/{label}/RX.bin')
            assert req['id']==reply['id'] and req['params']['arguments']==item['arguments']
            append(label,stock[item['asset']],item['arguments'],reply['result'])
    custody=admission['sealed_independent']
    z,idx=archive(custody['archive'],'INDEPENDENT_INDEX.json',custody['sha256'],custody['index_sha256'],'files')
    with z:
        for i in range(1,admission['prior_source_focus_holdouts']+1):
            name=f'k{i:02}'
            prefix=f'review/admin/candidate/{name}'
            cap=member(z,idx,f'{prefix}/CAPTURE.json')['scenarios']
            req=member(z,idx,f'{prefix}/task/TX.bin')
            reply=member(z,idx,f'{prefix}/task/RX.bin')
            assert req['id']==reply['id']
            capture,=cap.values()
            append('prior_'+name,capture,req['params']['arguments'],reply['result'])
    return dict(scenarios=scenarios),rows,source_receipts


def wrapper(root,arm,install):
    scope=root/'preflight/disclosed_replay'/arm
    captures,rows,old=frozen_inputs(root)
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
    import base64
    captions={}
    for row in rows:
        name=row['label']
        rx=json.loads((scope/name/'RX.bin').read_bytes())['result']
        reply=json.loads(rx['content'][0]['text'])
        task=reply['facts']['task_focus']
        focus=reply['facts'].get('focus',{})
        selected=focus.get('sample') or {}
        images=[sha256(base64.b64decode(b['data'],validate=True)).hexdigest()
                for b in rx['content'] if b['type']=='image']
        invariant={'observation':reply['status'],'resolution':task['status'],'reason':task.get('reason'),
                   'pixels':selected.get('selected_surface_pixels',0),'image_sha256':images}
        assert invariant==old[name], (name,invariant,old[name])
        captions[name]={'status':task['status'],'reason':task.get('reason'),'observation':reply['status'],
                        'pixels':selected.get('selected_surface_pixels',0),'reads':cases[name]['host_reads'],
                        'rasters':cases[name]['actual_rasters'],
                        'work':reply.get('work',{}).get('task_focus',{})}
    emit(scope/'OBSERVED.json',{'passed':True,'received_tasks':captions,'source_sha256':install['source_sha256'],
                                 'actual_business_calls':len(captions),'formal_Blender':0,'model_calls':0})
    print(arm,json.dumps(captions,ensure_ascii=False),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='child':
        raise SystemExit(child(Path(sys.argv[2]),Path(sys.argv[3])))
    root=Path(sys.argv[1]).resolve(strict=True)
    arm=sys.argv[2]
    assert root.name=='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001' and arm in ('A','B')
    custody=(root.parent/'M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001/preflight/INSTALL_CUSTODY.json'
             if arm=='A' else root/'preflight/INSTALL_CUSTODY.json')
    wrapper(root,arm,json.loads(custody.read_bytes()))
