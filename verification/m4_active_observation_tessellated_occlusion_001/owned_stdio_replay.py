"""Replay current saved-source evidence through the actual product stdio entry."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time


HERE=Path(__file__).resolve().parent
PREFLIGHT=HERE.parent
RUNS=HERE.parents[2]
WORKTREE=Path('D:/he_focus_e')
BASE=RUNS/'M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001/install/candidate-site'
LABELS=['coarse', 'within', 'over', 'v04', 'hole_open', 'hole_filled', 'hidden_panel', 'closed_self', 'EASY', 'RAIL']


def scenario_for(label, default):
    return default if label.endswith(('_WARM', '_NO_IMAGE')) else label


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
    default=captures['default_scenario']
    scenarios=captures['scenarios']
    loaded=Path(observation_focus.__file__).resolve(strict=True)
    raster=Path(attention_raster.__file__).resolve(strict=True)
    public=Path(live_spatial_mcp.__file__).resolve(strict=True)
    assert loaded.is_relative_to(runtime.resolve(strict=True))
    assert raster.is_relative_to(runtime.resolve(strict=True))
    assert public.is_relative_to(runtime.resolve(strict=True))

    class CurrentSource:
        ended=False
        calls=0
        scenario=default
        reads=[]

        def capture_scene(self):
            assert not self.ended
            self.calls+=1
            self.reads.append(self.scenario)
            return deepcopy(scenarios[self.scenario])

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
            i=len(observations)
            label=LABELS[i]
            host.scenario=scenario_for(label,default)
            assert encode(scenarios[host.scenario])==(scope/label/'CAPTURE.json').read_bytes()
            before=len(host.reads)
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
                                    raster_events=rasters[count:], source_scenario=host.scenario,
                                    source_reads=host.reads[before:],
                                    source_sha256=sha256((scope/label/'CAPTURE.json').read_bytes()).hexdigest()))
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
    production_server.construct_live_service=replay_construct
    exit_code=production_server.main(['--config',str(config)])
    assert exit_code==0 and host.ended and observations==LABELS
    assert host.reads==[scenario_for(label,default) for label in LABELS]
    emit(scope/'CHILD_CLOSE.json',dict(passed=True,events=constructed,host_reads=host.calls,
            source_host_closed=host.ended, model_calls=0, formal_Blender=0, capture_sha256=sha256(raw).hexdigest(),
            expected_scenarios=[scenario_for(label,default) for label in LABELS], actual_read_scenarios=host.reads,
            runtime_source=dict(path=str(loaded),sha256=sha256(loaded.read_bytes()).hexdigest()),
            runtime_raster_source=dict(path=str(raster),sha256=sha256(raster.read_bytes()).hexdigest()),
            runtime_mcp_source=dict(path=str(public),sha256=sha256(public.read_bytes()).hexdigest())))
    return exit_code


def wrapper(arm,runtime,namespace):
    scope=HERE/namespace/arm
    scope.mkdir(parents=True,exist_ok=False)
    models={'presave_owned_call_replay':'presave_model','presave_ready_owned_call_replay':'presave_ready','presave_world_owned_call_replay':'presave_world_direct'}
    model=models.get(namespace)
    capture=(PREFLIGHT/(f'{model}/CAPTURE.json' if model else 'tessellated_calibration/CAPTURE.json')).read_bytes()
    captures=json.loads(capture)
    args=(PREFLIGHT/(f'{model}/REQUESTS.json' if model else 'fixture/REQUESTS.json')).read_bytes()
    rows=json.loads(args)
    assert [o['label'] for o in rows]==LABELS
    emit(scope/'CAPTURE.json',capture)
    emit(scope/'config.json',dict(schema_version='1.0',enabled=True,project_root=str(scope),
                  state_file='state.json',audit_file='audit.jsonl'))
    (scope/'STARTUP').mkdir()
    for label in LABELS:
        (scope/label).mkdir()
        current=captures['scenarios'][scenario_for(label,captures['default_scenario'])]
        emit(scope/label/'CAPTURE.json',current)
    common=dict(protocolVersion='2024-11-05',capabilities={},
                clientInfo=dict(name='owned-active-observation-tessellated-check',version='1'))
    startup=[('STARTUP/initialize','initialize',common),('STARTUP/tools_list','tools/list',{})]
    body=[(row['label'],'tools/call',dict(name='human_eye_scene_observe',arguments=row['arguments'])) for row in rows]
    command=[sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),'child',str(runtime),str(scope)]
    begin=time.perf_counter_ns()
    with (scope/'PROCESS_STDERR.bin').open('xb') as stderr:
        proc=subprocess.Popen(command,cwd=WORKTREE,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr)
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
                        assert answer['result'].get('isError') is not True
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
    cases={row['label']:dict(**clocks[row['label']],**row) for row in closed.pop('events')}
    emit(scope/'RESULT.json',dict(**closed,cases=cases,public_envelopes=len(clocks),
            request_sha256=sha256(args).hexdigest(),process_ns=time.perf_counter_ns()-begin,closed_process_exit=code))
    print(arm,json.dumps({label:x['actual_rasters'] for label,x in cases.items()}))


if __name__=='__main__':
    arm=sys.argv[1]
    if arm=='child':
        raise SystemExit(child(Path(sys.argv[2]),Path(sys.argv[3])))
    runtime=Path(sys.argv[2]) if len(sys.argv)>2 else BASE if arm=='A' else PREFLIGHT.parent/'install/candidate-site'
    namespace=sys.argv[3] if len(sys.argv)>3 else 'owned_call_replay'
    assert Path(namespace).name==namespace and namespace not in ('.','..')
    wrapper(arm,runtime,namespace)
