"""Call the real desktop app-server and preserve both sides of the production MCP wire."""
import argparse
from base64 import b64decode
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
from threading import Thread
from time import perf_counter_ns, sleep

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BATCH='M4-ACTIVE-OBSERVATION-DESKTOP-OBSERVE-001'
PRIOR=ROOT.parent/'M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001'
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
CODEx=Path(r'C:\Users\Administrator\AppData\Local\Programs\OpenAI\Codex\bin\codex.exe')
CODEX_SHA='01b0fd4167393e004b9174c77ae5f8570486118e19dc4216cfc62a62a74b6ee6'
REGISTRATION_SHA='27520a781d9d092d3c31493f9868f0567a01c02b41b545da671ab133518fe5f0'
SOURCE='f21b26f6512a18460efa0a66c1b3337ac16af5fa8fe059f7673070a211b05775'
TOOL='human_eye_scene_observe'
SERVER='human_eye_live'
NAMES={'human_eye_scene_observe','human_eye_surface_nearest','human_eye_transform',
       'human_eye_arm_twist_observe','human_eye_connection_status','human_eye_clearance_segment'}
MAX_LINE=64*1024*1024

sys.path.insert(0,str(HERE))
from mcp_stdio_relay import RelayRegistry, need, pin, write
from desktop_observe_host import DesktopHost
from desktop_boundary import public_comparison


def read(path):
    return json.loads(path.read_bytes())


def wire(row):
    return (json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf8')


def emit(path, raw):
    with path.open('xb') as file:
        file.write(raw)


def runtime():
    path=PRIOR/'preflight/desktop_registration.py'
    need(pin(path)['sha256']==REGISTRATION_SHA,'prior registration author changed')
    spec=importlib.util.spec_from_file_location('isolated_verified_desktop_registration',path)
    reg=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reg)
    reg.ROOT,reg.BATCH=ROOT,BATCH
    custody=read(HERE/'install_custody/RESULT.json')
    need(custody['passed'] and custody['runtime_source_sha256']==SOURCE and custody['runtime_sources']==147,
         'fixed candidate custody missing')
    need(reg.runtime('B')['pin']['source_sha256']==SOURCE,'local registration version changed')
    need(pin(CODEx)['sha256']==CODEX_SHA,'real desktop executable differs from prior proved binary')
    return reg,custody


def protected(custody):
    observed=[]
    for record in custody['protected_desktop_before']:
        result=pin(Path(record['path']))
        need(result==record,'protected desktop file drift')
        observed.append(result)
    return observed


def frozen(stage,sha):
    if stage=='qualify':
        need(sha is None,'qualification cannot carry formal authority')
        return
    path=HERE/'FROZEN_FORMAL.json'
    need(sha is not None and len(sha)==64 and pin(path)['sha256']==sha,'missing exact formal freeze authority')
    data=read(path)
    need(data['batch']==BATCH and type(data['inputs']) is list and data['inputs'],'wrong frozen batch')
    seen=set()
    for record in data['inputs']:
        given=Path(record['path'])
        resolved=given if given.is_absolute() else ROOT/given
        actual=pin(resolved.resolve(strict=True))
        need((actual['bytes'],actual['sha256'])==(record['bytes'],record['sha256']),'formal frozen input drift')
        seen.add(resolved.resolve(strict=True))
    required=[HERE/f for f in ('desktop_observe_client.py','mcp_stdio_relay.py','desktop_observe_host.py',
              'desktop_boundary.py','fixture/TASK_ARGUMENTS.json','install_custody/RESULT.json',
              'relay_stream_registry_control/RESULT.json','client_qualification_runtime/RESULT.json')]
    need(set(required)<=seen and read(required[-1])['passed'],'formal gate lacks exact local qualification/entry')


class LinePipe:
    def __init__(self, argv, project, folder, *, app, env=None):
        self.app=app
        self.argv,self.project,self.folder=argv,project,folder
        self.started=perf_counter_ns()
        folder.mkdir()
        self.error=(folder/'STDERR.bin').open('xb')
        self.tx=(folder/'TX.bin').open('xb')
        self.process=subprocess.Popen(argv,cwd=project,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                      stderr=self.error,creationflags=FLAGS)
        self.q=queue.Queue()
        self.events=[]
        self.calls=[]
        self.counter=0
        self.eof=False
        self.read_error=None
        self.closed=False
        self.own_mcp_ready_probe=False
        self.worker=Thread(target=self._consume,daemon=True)
        self.worker.start()
        write(folder/'SPAWN.json',dict(argv=argv,cwd=str(project),pid=self.process.pid,started_ns=self.started,
             child_only_app_profile=str(env['CODEX_HOME']) if env else None))

    def _consume(self):
        try:
            while raw:=self.process.stdout.readline(MAX_LINE+1):
                need(len(raw)<=MAX_LINE and raw.endswith(b'\n'),'incomplete or excessive app-server envelope')
                obj=json.loads(raw)
                req_id=obj.get('id')
                if req_id is None:
                    self.events.append(dict(method=obj.get('method'),bytes=len(raw),sha256=sha256(raw).hexdigest()))
                    if self.own_mcp_ready_probe and obj.get('method')=='mcpServer/startupStatus/updated':
                        location=self.folder/'startup_notifications'
                        location.mkdir(exist_ok=True)
                        emit(location/f'{len(self.events):04}.bin',raw)
                else:
                    self.q.put((obj,raw))
            self.eof=True
        except BaseException as err:
            self.read_error=type(err).__name__
        finally:
            self.q.put(None)

    def request(self, method, args=None, *, notify=False, label=None, category='calls', timeout=55):
        need(not self.closed,'process already closed')
        envelope=dict(method=method)
        if not self.app:
            envelope['jsonrpc']='2.0'
        if args is not None:
            envelope['params']=args
        if not notify:
            self.counter+=1
            envelope['id']=self.counter
        blob=wire(envelope)
        local=None
        if label:
            local=self.folder/category/label
            local.mkdir(parents=True)
            emit(local/'TX.bin',blob)
        start=perf_counter_ns()
        self.tx.write(blob);self.tx.flush()
        self.process.stdin.write(blob);self.process.stdin.flush()
        if notify:
            return None
        reply=self.q.get(timeout=timeout)
        need(reply is not None,'client EOF before '+method)
        obj,raw=reply
        if local:
            emit(local/'RX.bin',raw)
        closed=perf_counter_ns()
        row=dict(id=self.counter,method=method,label=label,started_ns=start,closed_ns=closed,wall_ns=closed-start,
                 response_bytes=len(raw),response_sha256=sha256(raw).hexdigest())
        self.calls.append(row)
        if local:
            write(local/'EXCHANGE.json',row)
        need(obj.get('id')==self.counter,'unexpected reply id: '+method)
        need('error' not in obj,'desktop/MCP returned RPC error for '+method)
        return obj['result']

    def close(self):
        if self.closed:
            return self.record
        self.closed=True
        self.tx.close()
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        forced=False
        try:
            rc=self.process.wait(timeout=25)
        except subprocess.TimeoutExpired:
            forced=True
            self.process.kill()
            rc=self.process.wait(timeout=10)
        self.worker.join(timeout=5)
        self.error.close()
        self.record=dict(pid=self.process.pid,returncode=rc,EOF=self.eof,forced_termination=forced,
            closed_ns=perf_counter_ns(),
            reader_joined=not self.worker.is_alive(),read_error=self.read_error,window_ns=perf_counter_ns()-self.started,
            calls=self.calls,notification_metadata=self.events,TX=pin(self.folder/'TX.bin'),
            stderr=pin(self.folder/'STDERR.bin'),unrelated_config_values_archived=False)
        write(self.folder/'CLOSE.json',self.record)
        return self.record


def require_closed(record):
    need(record['returncode']==0 and record['EOF'] and record['reader_joined']
         and not record['forced_termination'] and not record['read_error'],'owned stdio did not close normally')


def launch_app(project, run, registry):
    tap=HERE/'mcp_stdio_relay.py'
    tap_args=['-I','-B',str(tap),'--spec',str(registry.spec_path)]
    trust='projects={'+json.dumps(str(project).lower())+'={trust_level="trusted"}}'
    argv=[str(CODEx),'-C',str(project),'-c',trust]
    # No global server entries are seeded into the isolated child profile.
    # Adding enabled=false for absent transports makes app-server reject it.
    argv+=['-c','mcp_servers.human_eye_live.args='+json.dumps(tap_args),'app-server','--listen','stdio://']
    profile_dir=run/'isolated_codex_state'
    profile_dir.mkdir()
    child_env=dict(os.environ)
    # Configure only this child process. No global shell/environment mutation.
    child_env['CODEX_HOME']=str(profile_dir)
    app=LinePipe(argv,project,run/'app',app=True,env=child_env)
    return app,tap_args


def ready_app(app,project,registered,tap_args):
    init=app.request('initialize',dict(clientInfo=dict(name='human_eye_desktop_observe',version='1')))
    app.request('initialized',notify=True)
    raw=app.request('config/read',dict(cwd=str(project),includeLayers=True))
    servers=raw['config']['mcp_servers']
    local=servers.get(SERVER)
    other=sorted(name for name,value in servers.items() if name!=SERVER and value.get('enabled',True))
    selected_keys=('command','cwd','args','enabled','startup_timeout_sec','tool_timeout_sec')
    selected={k:local[k] for k in selected_keys if isinstance(local,dict) and k in local}
    write(app.folder/'PROJECT_CONFIG.json',dict(selected=selected,other_active_server_names=other,
        layers=[r.get('name') for r in raw.get('layers') or []],actual_client_user_agent=init.get('userAgent')))
    need(isinstance(local,dict) and local['command']==registered['argv'][0] and local['args']==tap_args
         and Path(local['cwd']).resolve()==project and local['enabled'] is True and not other,
         'app config did not load the isolated registration with only an observational args tap')
    app.own_mcp_ready_probe=True
    thread=app.request('thread/start',dict(cwd=str(project),ephemeral=True,approvalPolicy='never',sandbox='read-only'))['thread']['id']
    start=perf_counter_ns()
    end=start+12_000_000_000
    probes=[]
    valid=False
    while (remaining:=(end-perf_counter_ns())/1e9)>0:
        name=f'catalogue_{len(probes)+1:02}'
        data=app.request('mcpServerStatus/list',dict(threadId=thread,detail='toolsAndAuthOnly'),
             label=name,category='startup',timeout=max(.1,remaining))['data']
        owned=[server for server in data if server['name']==SERVER]
        need(len(owned)<=1,'duplicate registered MCP status')
        tools=sorted(owned[0]['tools']) if owned else []
        probes.append(dict(label=name,observed_tools=tools,status_after_ns=perf_counter_ns()-start))
        if set(tools)==NAMES:
            valid=True
            break
        sleep(min(.15,max(0,(end-perf_counter_ns())/1e9)))
    write(app.folder/'STARTUP_WAIT.json',dict(passed=valid,probes=probes,deadline_ms=12000,
               period_ms=150,closed_ns=perf_counter_ns(),started_ns=start,business_calls=0))
    need(valid,'real app catalog did not become the six-tool ready set within observed startup window')
    write(app.folder/'STARTUP.json',dict(registered_catalogue=tools,app_identity=init,
               local_project_loaded=True,only_launcher_args_overridden=True,thread_ephemeral=True,
               model_turns=0,environment_profile_isolated=True))
    return thread


def source_inputs():
    task=read(HERE/'fixture/TASK_ARGUMENTS.json')
    order=task['order']
    need(order==['RAIL_NATURAL','h13','h14'] and task['tool']==TOOL,'unfrozen desktop task order/tool')
    args=task['arguments']
    need(set(args)==set(order) and args['h13']==args['h14'],'natural request mismatch')
    for arg in args.values():
        need(set(arg)=={'query','task_instruction'} and arg['query']=={'mode':'active_observation'},
             'request carries an added model hint or option')
    return [(label,args[source]) for source,label in zip(order,('RAIL','h13','h14'),strict=True)]


def managed(project,registered,folder):
    folder.mkdir(parents=True)
    paths=(Path(registered['mcp_config']),project/'.codex/hooks.json',Path(registered['config']),
           Path(registered['state_file']))
    rows={}
    for path in paths:
        need(path.resolve(strict=True).is_relative_to(project),'project managed file escapes batch')
        raw=path.read_bytes()
        archived=folder/path.name
        emit(archived,raw)
        rows[path.name]=(raw, pin(archived))
    return rows


def restore_project(reg,project,registered,initial,run):
    folder=run/'rollback'
    restored=reg.activate(project,'A',Path(registered['config']),project/'registration','ROLL_BACK_A',prior='B')
    final=managed(project,restored,folder/'after')
    files={}
    for name,(original,source) in initial.items():
        raw,target=final[name]
        identical=original==raw
        semantic=identical or (name.endswith('.json') and json.loads(original)==json.loads(raw))
        files[name]=dict(before=source,after=target,byte_equal=identical,semantic_equal=semantic)
    rpc=LinePipe(restored['argv'],project,folder/'registered_A',app=False)
    try:
        init=rpc.request('initialize',dict(protocolVersion='2025-03-26',capabilities={},
                                         clientInfo=dict(name='desktop_observe_closed_rollback',version='1')))
        rpc.request('notifications/initialized',notify=True)
        catalogue=rpc.request('tools/list',{},label='tools')
        status=rpc.request('tools/call',dict(name='human_eye_connection_status',arguments={}),label='status')
    finally:
        close=rpc.close()
    require_closed(close)
    body=json.loads(status['content'][0]['text'])
    known=restored['identity']['source_sha256']
    passed=(all(z['semantic_equal'] for z in files.values())
            and files['config.toml']['byte_equal'] and files['state.json']['byte_equal']
            and init['_meta']['human_eye']['source_sha256']==known
            and body['runtime_identity']['source_sha256']==known and body['host_connectivity_checked'] is False
            and len(catalogue['tools'])==6 and {t['name'] for t in catalogue['tools']}==NAMES)
    record=dict(passed=passed,files=files,restored_registered_runtime_sha256=known,
                restored_catalogue=sorted(NAMES),status_host_contact=False,close=close,restoration_status_calls=1)
    write(run/'ROLLBACK.json',record)
    need(passed,'restored project managed values or public identity changed')
    return record


def output_paths(project):
    directory=project/'.human-eye/state.json.active_observation'
    return {p for p in directory.rglob('*') if p.is_file() and p.suffix in ('.png','.npz')}


def lines(folder,direction):
    path=folder/f'{direction}.bin'
    data=path.read_bytes()
    chunks=[json.loads(row) for row in (folder/f'{direction}_INDEX.jsonl').read_bytes().splitlines()]
    start=0
    for chunk in chunks:
        need(chunk['offset']==start and chunk['bytes']>0,'tap timestamp index has a gap or duplicate')
        start+=chunk['bytes']
    need(start==len(data),'tap timestamp index does not cover actual byte stream')
    rows=[]
    offset=0
    i=0
    for raw in data.splitlines(keepends=True):
        end=offset+len(raw)
        need(raw.endswith(b'\n') and raw.strip(),'invalid actual MCP envelope end')
        while chunks[i]['offset']+chunks[i]['bytes']<end:
            i+=1
        rows.append(dict(message=json.loads(raw),raw=raw,offset=offset,bytes=len(raw),**{
            k:chunks[i][k] for k in ('read_ns','forwarded_ns')}))
        offset=end
    return rows


def compare(run, inputs):
    relay=run/'relay'
    streams=read(relay/'CLOSE.json')['streams']
    requests=[]
    summary={}
    notifications=0
    for record in streams:
        name=record['stream']
        stream=relay/'connections'/name
        tx=lines(stream,'TX');rx=lines(stream,'RX')
        calls=[row for row in tx if row['message'].get('method')=='tools/call']
        notifications+=sum(row['message'].get('id') is None for row in rx)
        responses={row['message']['id']:row for row in rx if row['message'].get('id') is not None}
        need(len(responses)==sum(row['message'].get('id') is not None for row in rx),'duplicate producer response id on one stream')
        initializes=[r for r in tx if r['message'].get('method')=='initialize']
        need(len(initializes)==1,'transcript stream must have one real installed handshake')
        ident=responses[initializes[0]['message']['id']]['message']['result']['_meta']['human_eye']
        need(ident['production_mode'] is True and ident['source_sha256']==SOURCE,
             'product wire did not invoke the fixed production runtime')
        for row in calls:
            requests.append((row['read_ns'],name,row,responses[row['message']['id']]))
        summary[name]=dict(pid=record['pid'],requests=len(tx),responses=len(rx),business=len(calls))
    need(len(requests)==len(inputs),'extra or missing actual production business dispatch')
    result={}
    for ((_,stream,tx,rx),(label,expected)) in zip(sorted(requests,key=lambda r:(r[0],r[1],r[2]['offset'])),inputs,strict=True):
        req,product=tx['message'],rx['message']
        folder=relay/'calls'/label
        folder.mkdir(parents=True)
        emit(folder/'TX.bin',tx['raw']);emit(folder/'RX.bin',rx['raw'])
        app_folder=run/'app/calls'/label
        sent=read(app_folder/'TX.bin')
        answer=read(app_folder/'RX.bin')
        params=req['params']
        need(set(params)<= {'name','arguments','_meta'} and params['name']==TOOL and params['arguments']==expected
             and sent['params']['arguments']==expected and sent['params']['tool']==TOOL,
             'actual arguments were rewritten before the installed producer')
        mcp=product.get('result',{})
        desktop=answer.get('result',{})
        wait=read(app_folder/'EXCHANGE.json')
        need(wait['started_ns']<=tx['read_ns']<=rx['read_ns']<=wait['closed_ns'],
             'producer wire and app exchange are not the same scoped call')
        result[label]=dict(app_id=sent['id'],product_id=req['id'],stream=stream,exact_arguments=True,
            app=wait,mcp=pin(folder/'RX.bin'),product_tx_offset=tx['offset'],product_rx_offset=rx['offset'],
            product_tx_read_ns=tx['read_ns'],product_rx_read_ns=rx['read_ns'],
            exact_content=mcp.get('content')==desktop.get('content'),
            exact_isError=mcp.get('isError',False)==desktop.get('isError',False),
            product_blocks=[r.get('type') for r in mcp.get('content',[])],
            app_blocks=[r.get('type') for r in desktop.get('content',[])])
    write(run/'MCP_MATCH.json',dict(transparent_production=True,source_sha256=SOURCE,
        producer_sessions=summary,product_notifications=notifications,cases=result))
    return result


def reopen(run, deltas, matches):
    project=(run/'project').resolve(strict=True)
    observations=project/'.human-eye/state.json.active_observation'
    result={}
    began=perf_counter_ns()
    for label in matches:
        raw=read(run/'relay/calls'/label/'RX.bin')['result']
        actual_app=read(run/'app/calls'/label/'RX.bin')['result']
        _,_,boundary=public_comparison(raw,actual_app,run)
        focus=json.loads(raw['content'][0]['text'])
        frame,=focus['frames']
        locator=focus.get('focus_locator')
        requests=[(frame['image_path'],frame['image_sha256'],1)]
        if locator is not None:
            need(Path(locator['original_image_path'])==Path(frame['image_path']),'locator/source path mismatch')
            requests.append((locator['image_path'],locator['image_sha256'],locator['native_content_block_index']))
        allowed={Path(p).resolve(strict=True) for p in deltas[label]}
        reopened=[]
        for image,digest,index in requests:
            path=Path(image).resolve(strict=True)
            need(path in allowed and path.is_relative_to(observations),'public path outside actual current delivery')
            content=path.read_bytes()
            img=raw['content'][index]
            need(img['type']=='image' and img['mimeType']=='image/png'
                 and b64decode(img['data'],validate=True)==content and sha256(content).hexdigest()==digest,
                 'public receipt does not match closed native image')
            reopened.append(dict(index=index,**pin(path)))
        actual=[pin(path) for path in sorted(allowed)]
        result[label]=dict(frame_identity=frame['frame_identity'],status=focus['status'],origin_frame=frame,
             locator=locator,images=reopened,constructed_files=actual,
             image_delivery=focus['image_delivery'],public_app_shape=matches[label]['app_blocks'],
             desktop_boundary=boundary)
    write(run/'REOPEN.json',dict(after_app_and_product_EOF=True,after_owned_host_exit=True,
         started_ns=began,closed_ns=perf_counter_ns(),by_scope=result))
    return result


def execute(stage, freeze_sha=None, recovery=False):
    frozen(stage,freeze_sha)
    reg,custody=runtime()
    original=protected(custody)
    inputs=source_inputs()
    if recovery:
        first=HERE/'client_qualification'
        second=HERE/'client_qualification_recovery'
        diagnosis=read(HERE/'relay_stream_registry_control/RESULT.json')
        earlier=read(second/'RESULT.json')
        need(stage=='qualify' and read(first/'RESULT.json')['passed'] is False and earlier['passed'] is False
             and earlier['business_scopes']==[] and diagnosis['passed'] and diagnosis['host_starts']==0,
             'stream recovery requires preserved attempts and verified dual installed relay handshake')
    run=ROOT/('slots/main' if stage=='formal' else
             'preflight/client_qualification_runtime' if recovery else 'preflight/client_qualification')
    need(not run.exists() and run.resolve()==run,'slot already exists or escaped batch')
    run.mkdir(parents=True)
    host=DesktopHost.create(ROOT,run/'native',stage,freeze_sha)
    app=None
    registered=None
    initial=None
    scopes={}
    failed=None
    passes={}
    host_finished=False
    registry=None
    registry_stopped=False
    started=perf_counter_ns()
    project=run/'project'
    try:
        port=host.start()
        project.mkdir()
        a=reg.seed(project,'A',port,timeout_s=20)
        initial=managed(project,a,run/'rollback/before')
        registered=reg.activate(project,'B',Path(a['config']),project/'registration','SWITCH_TO_B',prior='A')
        registry=RelayRegistry(run,registered)
        app,tap_args=launch_app(project,run,registry)
        thread=ready_app(app,project,registered,tap_args)
        for label,arguments in inputs:
            if label!='RAIL':
                host.switch(label)
            before=output_paths(project)
            answer=app.request('mcpServer/tool/call',
                dict(threadId=thread,server=SERVER,tool=TOOL,arguments=arguments),label=label)
            scopes[label]=sorted(str(path) for path in output_paths(project)-before)
            need(not answer.get('isError',False),'business tool error at '+label)
        app_close=app.close()
        require_closed(app_close)
        registry_stopped=True
        closed=registry.finish(app_close['closed_ns'])
        need(closed['passed'],'product relay streams did not close transparently')
        matches=compare(run,inputs)
        host_finished=True
        passes['owned_host_closed']=host.close()['passed']
        after=reopen(run,scopes,matches)
        passes['closed_reply_images']=len(after)==len(inputs)
        passes['desktop_boundary_equivalent']=all(r['desktop_boundary']['equivalent'] for r in after.values())
    except BaseException as error:
        failed=dict(type=type(error).__name__,message=str(error)[:800])
    finally:
        if app is not None:
            try:
                passes['public_eof']=require_closed(app.close()) is None
            except BaseException as error:
                failed=failed or dict(type=type(error).__name__,message=str(error)[:800])
        if registry is not None and not registry_stopped:
            try:
                close_at=app.record['closed_ns'] if app is not None and app.closed else perf_counter_ns()
                registry.finish(close_at)
            except BaseException as error:
                failed=failed or dict(type=type(error).__name__,message=str(error)[:800])
        if registered is not None and initial is not None:
            try:
                passes['isolated_project_restored']=restore_project(reg,project,registered,initial,run)['passed']
            except BaseException as error:
                failed=failed or dict(type=type(error).__name__,message=str(error)[:800])
        if not host_finished:
            try:
                passes['owned_host_closed']=host.close()['passed']
            except BaseException as error:
                failed=failed or dict(type=type(error).__name__,message=str(error)[:800])
        try:
            passes['protected_desktop_unchanged']=original==protected(custody)
        except BaseException as error:
            failed=failed or dict(type=type(error).__name__,message=str(error)[:800])
        record=dict(batch=BATCH,stage=stage,passed=(failed is None and all(passes.values()) and len(scopes)==3
                  and len(passes)==6),failure=failed,checks=passes,business_scopes=list(scopes),
                  source_input=pin(HERE/'fixture/TASK_ARGUMENTS.json'),product=SOURCE,
                  actual_blender_requested=stage=='formal',model_turns=0,desktop_GUI_clicks_measured=0,
                  real_wall_ns=perf_counter_ns()-started)
        write(run/'RESULT.json',record)
        print(json.dumps(record,ensure_ascii=False))
    return 0 if record['passed'] else 1


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=('qualify','formal'),required=True)
    parser.add_argument('--freeze-sha256')
    parser.add_argument('--recovery-qualification',action='store_true')
    args=parser.parse_args()
    raise SystemExit(execute(args.stage,args.freeze_sha256,args.recovery_qualification))
