"""Replay current saved-source evidence through the actual product stdio entry."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import file_digest, sha256
import json
from pathlib import Path
import subprocess
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from admission import source_inputs, raw_hash, source_six, read
from wire_check import verify_locator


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





def case_content(reply):
    import base64
    body=json.loads(reply['content'][0]['text'])
    auxiliary=body.get('focus_locator')
    skip=auxiliary['native_content_block_index'] if auxiliary else None
    pictures=[sha256(base64.b64decode(b['data'],validate=True)).hexdigest()
              for i,b in enumerate(reply['content']) if b['type']=='image' and i!=skip]
    focus=body.get('facts',{}).get('focus',{})
    role=body.get('facts',{}).get('task_focus') or {}
    return {'observation':body['status'],'resolution':role.get('status'),'reason':role.get('reason'),
            'pixels':(focus.get('sample') or {}).get('selected_surface_pixels',0),'image_sha256':pictures}


def frozen_inputs(root,cohort):
    a,eng,ind,_=source_inputs(root)
    scenarios={}
    rows=[]
    prior={}
    def append(label,capture,args,reply):
        assert label not in scenarios and args['query']['mode']=='active_observation'
        assert args.get('include_image',True) is True
        scenarios[label]=capture
        rows.append(dict(label=label,asset=label,arguments=args))
        prior[label]=case_content(reply)
    def reopen(case_name,actual,storage):
        record,=(x for x in eng.json(actual+'/WIRE_INDEX.json') if x['label']==case_name)
        tx=eng.json(Path(record['tx']['path']).relative_to(eng.root).as_posix())
        rx=eng.json(Path(record['rx']['path']).relative_to(eng.root).as_posix())
        pin=json.loads((eng.root/storage).read_bytes())
        stockpin=pin['stock']
        data=Path(stockpin['path']).read_bytes()
        assert raw_hash(data)==stockpin['sha256'] and len(data)==stockpin['bytes']
        capture_mark=json.loads(data)['scenarios'][case_name]['raw']
        raw=Path(capture_mark['path']).read_bytes()
        assert raw_hash(raw)==capture_mark['sha256'] and len(raw)==capture_mark['bytes']
        return json.loads(raw),tx['params']['arguments'],rx['result']
    def exact_prior(label,group):
        prefix='preflight/replays/'+group
        stock=eng.json(prefix+'/CAPTURE.json')['scenarios']
        item,=(r for r in eng.json(prefix+'/REQUESTS.json') if r['label']==label)
        tx=eng.json(f'{prefix}/{label}/TX.bin')
        assert tx['params']['arguments']==item['arguments']
        return stock[item['asset']],item['arguments'],eng.json(f'{prefix}/{label}/RX.bin')['result']
    try:
        if cohort=='archived_E':
            source_six(a,eng,ind)
            for label in ('h13','h14'):
                base=f'review/admin/ordinary/{label}'
                capture,=ind.json(base+'/CAPTURE.json')['scenarios'].values()
                tx=ind.json(base+'/task/TX.bin')
                assert set(tx['params']['arguments'])=={'query','task_instruction'}
                append(label,capture,tx['params']['arguments'],ind.json(base+'/task/RX.bin')['result'])
            for label,group in (('r02','prior_native_replay_D'),('r04','prior_native_replay_D'),
                                ('v01','gap_D'),('v02','gap_D')):
                append(label,*exact_prior(label,group))
            for label,group,new_label in (('t08','historical_107','t08_multi_source'),
                                          ('q03w','independent_63','q03w_self')):
                origin=f'preflight/history/{group}/{label}/D'
                tx=json.loads(eng.raw(origin+'/TX.bin').splitlines()[1])
                rx=json.loads(eng.raw(origin+'/RX.bin').splitlines()[1])
                append(new_label,eng.json(origin+'/CAPTURE.json'),tx['params']['arguments'],rx['result'])
            append('v01_clear',*reopen('v01','preflight/production_replay_qualification/D',
                                      'preflight/fixture/ASSET_BINDING.json'))
        else:
            assert cohort in ('disclosed_E','old_tasks_E')
            group='disclosed_D' if cohort=='disclosed_E' else 'old_tasks_D'
            prefix='preflight/replays/'+group
            for row in eng.json(prefix+'/REQUESTS.json'):
                append(row['label'],*exact_prior(row['label'],group))
    finally:
        eng.bundle.close()
        ind.bundle.close()
    return dict(scenarios=scenarios),rows,prior


def wrapper(root,cohort,install):
    scope=root/'preflight/replays'/cohort
    captures,rows,old=frozen_inputs(root,cohort)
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


    outcomes={}
    for row in rows:
        name=row['label']
        wire=json.loads((scope/name/'RX.bin').read_bytes())
        reply=wire['result']
        public=json.loads(reply['content'][0]['text'])
        card=case_content(reply)
        previous=old[name]
        assert card==previous,(name,card,previous)
        captured=scope/name/'PRODUCER.json'
        if captured.is_file():
            producer=read(captured)
            originals={fr['image_ref']:Path(fr['image_path']).read_bytes() for fr in producer.get('frames',[])}
            optics=verify_locator(scope,wire,producer,public,originals)
        else:
            assert not any(x['type']=='image' for x in reply['content'])
            optics={'original_images':0,'original_bytes':0,'locator_images':0,'locator_bytes':0}
        if name in ('h13','r02','v01'):
            assert optics['locator_images']==1,(name,optics)
        if name in ('h14','r04','v02','v01_clear'):
            assert optics['locator_images']==0,(name,optics)
        outcomes[name]={'D':previous,'E':card,'delivery':optics,**cases[name]}
        assert cases[name]['actual_rasters']<=2
    emit(scope/'OBSERVED.json',{'passed':True,'cases':outcomes,'actual_call_count':len(outcomes),
                                 'source_sha256':install['source_sha256'],'formal_Blender':0,'model_calls':0})
    print(json.dumps({'passed':True,'cohort':cohort,'actual_calls':len(outcomes),
        'locator_counts':{k:v['delivery']['locator_images'] for k,v in outcomes.items()}},ensure_ascii=False),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='child':
        raise SystemExit(child(Path(sys.argv[2]),Path(sys.argv[3])))

    root=Path(sys.argv[1]).resolve(strict=True)
    cohort=sys.argv[2]
    assert root.name=='M4-ACTIVE-OBSERVATION-VISIBLE-FOCUS-001' and cohort in ('archived_E','disclosed_E','old_tasks_E')
    wrapper(root,cohort,json.loads((root/'preflight/INSTALL_CUSTODY.json').read_bytes()))
