"""Exercise the installed public MCP request deadline between SCENE and side rendering."""
from copy import deepcopy
from hashlib import sha256
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

STAGE = 'focus_before_channel_straight_crease'
LIMITS = {'crease': ('_FOCUS_CHANNEL_REFINEMENT_CREASE_CHECK_LIMIT','work_limit_rejections')}


def read(path):
    return json.loads(path.read_bytes())


def put(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as out:
        json.dump(value, out, sort_keys=True, indent=2)
        out.write('\n')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def worker(site, capture_path, root, variant):
    sys.path.insert(0, str(site))
    from human_eye_plugin import active_observation_images, live_service, observation_focus
    from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server
    from human_eye_plugin.runtime_identity import runtime_identity

    capture = read(capture_path)
    events = []
    producers = {}
    request = None
    current_view = None
    identity = runtime_identity()

    class Host:
        def capture_scene(self):
            return deepcopy(capture)

        def close(self):
            events.append({'action':'production_host_close','request':request})

    class Requests:
        def readline(self, limit=-1):
            nonlocal request
            line = sys.stdin.readline(limit)
            if line:
                request = json.loads(line)['id']
            return line

    config = root/'CONFIG.json'
    put(config, {'schema_version':'1.0','enabled':True,'project_root':str(root),'state_file':'state.json',
                 'audit_file':'audit.jsonl','request_budget_s':30,
                 'expected_identity':{'source_sha256':identity['source_sha256']}})
    service = live_service.LiveSpatialService(config, host=Host(), production_mode=True)
    setting = LIMITS.get(variant)
    if setting:
        name, _ = setting
        original_limit = getattr(observation_focus, name)
        assert original_limit > 1
        setattr(observation_focus, name, 1)
        events.append({'action':'test_cap_actual_guard','name':name,
                       'original_value':original_limit,'test_value':1})
    observe = service._observe_active_observation

    def track_producer(*args, **kwargs):
        value = observe(*args, **kwargs)
        producers[request] = value
        return value

    service._observe_active_observation = track_producer
    check = service._check_request_budget
    record = service.record_event
    raster = active_observation_images.rasterize_attention

    def expire_at_probe(stage, *, publication=False):
        if variant == 'deadline' and request == 'expires_after_scene' and stage == STAGE:
            budget = live_service._REQUEST_BUDGET.get()
            if not budget or budget['service'] is not service or not budget['guard_active']:
                raise ValueError('live_request_budget_guard_missing')
            budget['deadline'] = time.monotonic() - 1
            events.append({'action':'test_advance_actual_deadline','request':request,'stage':stage})
        return check(stage,publication=publication)

    def record_view(event, *args, **kwargs):
        nonlocal current_view
        if event == 'active_observation_render_attempt':
            current_view = kwargs['view_name']
        return record(event,*args,**kwargs)

    def track_raster(*args, **kwargs):
        start = time.perf_counter_ns()
        outcome = raster(*args, **kwargs)
        events.append({'action':'raster_completed','request':request,'view':current_view,
                       'started_ns':start,'closed_ns':time.perf_counter_ns()})
        return outcome

    service._check_request_budget = expire_at_probe
    service.record_event = record_view
    active_observation_images.rasterize_attention = track_raster
    try:
        run_stdio_mcp_server(service,input_stream=Requests())
    finally:
        if setting:
            setattr(observation_focus, name, original_limit)
        put(root/'EVENTS.json',events)
        put(root/'PRODUCERS.json',producers)


def run(site, capture_path, request_path, root):
    root.mkdir(exist_ok=False,parents=True)
    normal = read(request_path)
    assert normal['method']=='tools/call' and normal['params']['arguments']['include_image'] is True
    args = normal['params']['arguments']
    assert args['query']['focus']['task_region']['relation']=='nearest_surface'
    messages = [{'jsonrpc':'2.0','id':'init','method':'initialize','params':{
        'protocolVersion':'2025-03-26','capabilities':{}, 'clientInfo':{'name':'test-actual-budget','version':'1'}}}]
    messages.extend(dict(normal,id=label) for label in ('expires_after_scene','recovered','same_request'))
    raw = b''.join(json.dumps(row,separators=(',',':'),ensure_ascii=False).encode('utf-8')+b'\n' for row in messages)
    (root/'TX.bin').write_bytes(raw)
    command = [sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),'worker',
               str(site),str(capture_path),str(root),'deadline']
    start = time.perf_counter_ns()
    child = subprocess.run(command,cwd=root,capture_output=True,input=raw,timeout=80,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    (root/'RX.bin').write_bytes(child.stdout)
    (root/'STDERR.bin').write_bytes(child.stderr)
    put(root/'PROCESS.json',{'argv':command,'started_ns':start,'closed_ns':time.perf_counter_ns(),
                             'returncode':child.returncode})
    events = read(root/'EVENTS.json')
    reply = {row['id']:row['result'] for row in map(json.loads,child.stdout.splitlines())}
    forced = reply['expires_after_scene']
    error = json.loads(forced['content'][0]['text'])
    after = reply['recovered']
    last = reply['same_request']
    success = json.loads(after['content'][0]['text'])
    repeated = json.loads(last['content'][0]['text'])
    frames_by_id = {label:[row['view'] for row in events if row['action']=='raster_completed'
                         and row['request']==label] for label in ('expires_after_scene','recovered','same_request')}
    require = (
        child.returncode==0
        and forced['isError'] is True
        and not any(row['type']=='image' for row in forced['content'])
        and 'live_request_expired' in json.dumps(error) and STAGE in json.dumps(error)
        and not after['isError'] and not last['isError']
        and success['facts']['focus']['sample']['selected_surface_pixels']>=16
        and repeated['facts']['focus']['sample']['image_ref']==success['facts']['focus']['sample']['image_ref']
        and frames_by_id=={'expires_after_scene':['SCENE'],'recovered':['FOCUS'],'same_request':[]}
        and events[-1]=={'action':'production_host_close','request':'same_request'}
    )
    put(root/'RESULT.json',{'passed':require,'zero_blender':True,'zero_models':True,'test_injection':STAGE,
            'capture_sha256':digest(capture_path),'actual_requirement_sha256':digest(request_path),
            'identity':reply['init']['_meta']['human_eye']['source_sha256'],'expiry':error,
            'frames_by_id':frames_by_id,'raw_rx_sha256':digest(root/'RX.bin'),'real_process_exit':child.returncode})
    return int(not require)

def replay_work_guard(site, capture_path, request_path, root, variant):
    root.mkdir(exist_ok=False, parents=True)
    request=read(request_path)
    assert request['method']=='tools/call' and request['params']['arguments']['include_image'] is True
    requests=[
        {'jsonrpc':'2.0','id':'init','method':'initialize','params':{
            'protocolVersion':'2025-03-26','capabilities':{}, 'clientInfo':{'name':'test-work-guard','version':'1'}}},
        dict(request,id='test'),dict(request,id='warm'),
    ]
    raw=b''.join(json.dumps(item,separators=(',',':'),ensure_ascii=False).encode('utf8')+bytes((10,)) for item in requests)
    assert len(raw.splitlines())==len(requests)
    (root/'TX.bin').write_bytes(raw)
    argv=[sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),'worker',
          str(site),str(capture_path),str(root),variant]
    started=time.perf_counter_ns()
    child=subprocess.run(argv,cwd=root,capture_output=True,input=raw,timeout=80,creationflags=subprocess.CREATE_NO_WINDOW)
    closed=time.perf_counter_ns()
    (root/'RX.bin').write_bytes(child.stdout)
    (root/'STDERR.bin').write_bytes(child.stderr)
    put(root/'PROCESS.json',{'argv':argv,'started_ns':started,'closed_ns':closed,'exit':child.returncode})
    events=read(root/'EVENTS.json')
    wire={row['id']:row['result'] for row in map(json.loads,child.stdout.splitlines())}
    producers=read(root/'PRODUCERS.json')
    assert child.returncode==0 and set(wire)=={'init','test','warm'}
    reply=wire['test']
    warm=wire['warm']
    assert not reply['isError'] and not warm['isError']
    body=json.loads(reply['content'][0]['text'])
    preserved=json.loads(warm['content'][0]['text'])
    sample=body['facts']['focus']['sample']
    stage=producers['test']['stages']['focus_view_direction_selection']
    selected_path,=(path for path in stage['channel_throat']['paths'] if 'section_reduction' in path)
    state=selected_path['section_reduction']
    frames={key:[e['view'] for e in events if e['action']=='raster_completed' and e['request']==key]
            for key in ('test','warm')}
    assert frames=={'test':['SCENE','FOCUS'],'warm':[]} and events[-1]=={'action':'production_host_close','request':'warm'}
    assert preserved['facts']['focus']['sample']['image_ref']==sample['image_ref']
    return {'raw_rx_sha256':digest(root/'RX.bin'),'frames':frames,'reduction_state':state['state'],'reduction_details':state,'crease_details':state['straight_crease'],
            'status':body['status'],'selection':stage.get('chosen_candidate'),
            'sample_pixels':sample['selected_surface_pixels'],'close':child.returncode,
            'identity':wire['init']['_meta']['human_eye']['source_sha256']}


def run_work(site, capture_path, request_path, root):
    root.mkdir(exist_ok=False,parents=True)
    capped={name:replay_work_guard(site,capture_path,request_path,root/name,name)
            for name in LIMITS}
    recovered=replay_work_guard(site,capture_path,request_path,root/'recovered','normal')
    passed=(all(
                    row['crease_details'][LIMITS[name][1]]>0
                    and row['crease_details']['spokes_checked']+row['crease_details']['half_plane_checks']<=1
                    and row['crease_details']['certified_fans']==0
                    and row['reduction_details']['raw_station_count']==42
                    and row['reduction_details']['retained_station_count']>12
                    and row['reduction_state']=='section_limit'
                    and row['selection']=='NORMAL' and row['sample_pixels']==0 and row['status']=='unknown'
                    and row['identity']==recovered['identity'] for name,row in capped.items())
            and recovered['reduction_details']['retained_station_count']==2
            and recovered['crease_details']['certified_fans']==24
            and recovered['sample_pixels']>=16 and recovered['status']=='complete')
    frames={name:row['frames'] for name,row in (*capped.items(),('recovered',recovered))}
    put(root/'RESULT.json',{'passed':passed,'identity':recovered['identity'],'guard_constants':LIMITS,
            'temporary_injected_limit':1,'capped':capped,'recovered':recovered,
            'same_source_sha256':digest(capture_path),'same_actual_request_sha256':digest(request_path),
            'frames_by_id':frames,'recovery_boundary':'fresh_real_stdio_process_same_capture_and_request',
            'real_process_exits':[row['close'] for row in (*capped.values(),recovered)],
            'zero_blender':True,'zero_models':True})
    return int(not passed)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('run','run-work','worker'))
    cli.add_argument('paths',nargs='+')
    a=cli.parse_args()
    if a.mode=='worker':
        *paths,variant=a.paths
        worker(*(Path(value).resolve() for value in paths),variant)
    else:
        run_control=run_work if a.mode=='run-work' else run
        raise SystemExit(run_control(*(Path(value).resolve() for value in a.paths)))
