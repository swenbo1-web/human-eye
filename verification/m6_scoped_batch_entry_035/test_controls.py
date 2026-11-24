"""035 real production stdio + loopback TCP, with an explicitly synthetic bpy host.

Actual generated fixed read-only host scripts execute unchanged. Only the two
designated inner replies are corrupted, after valid host capture completes.
No Blender, performance measurements, installed source edits or fixture assets.
"""
from __future__ import annotations
import argparse,ast,contextlib,copy,hashlib,importlib,importlib.util,io,json,os,queue,socket,subprocess,sys,threading,time,traceback
from pathlib import Path
from types import ModuleType
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PYTHON=Path(sys.executable);DEPENDENCIES=Path(sys.prefix)/'Lib/site-packages'
PREFIX='HUMAN_EYE_BLENDER_MCP:'
ACTIVE_TCP=None
def artifact(path):
    p=Path(path).resolve(strict=True);raw=p.read_bytes();return dict(path=str(p),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def save(path,value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n') as out:json.dump(value,out,ensure_ascii=False,allow_nan=False,indent=2);out.write('\n')
    return artifact(p)
def raw(path,value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as out:out.write(value)
    return artifact(p)
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
def fixture(arm):
    repo=HERE/'private/runtime'/arm/'repo';sys.path.insert(0,str(repo));alias='_tcp035_'+arm
    package=ModuleType(alias);package.__path__=[str(repo/'human_eye_plugin')];sys.modules[alias]=package
    p={n:importlib.import_module(alias+'.'+n) for n in ('blender_host','blender_mcp_host')};p.update(arm=arm,repo=repo)
    helper=module('_035_frozen_fixture_helper',HERE.parent/'m6_same_frame_scoped_batch_034/test_controls.py')
    path=HERE/'private/source/test_blender_host_contracts.py'
    content=subprocess.check_output(['git','show','ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6:verification/test_blender_host_contracts.py'],cwd=ROOT)
    if path.exists():assert path.read_bytes()==content
    else:raw(path,content)
    helper.FIXTURE=path
    host,_,objects=helper.make_host(p)
    return host.bpy,objects,helper
class TCPFixture:
    def __init__(self,folder,arm,corruption=None):
        global ACTIVE_TCP
        ACTIVE_TCP=self
        # Each TCP fixture models a separate host process/generation. A fresh
        # production connector inside this fixture deliberately shares its host.
        for name in tuple(sys.modules):
            if name.startswith('_human_eye_mcp_resident_'):
                previous=sys.modules.pop(name)
                resident=getattr(previous,'_mcp_resident_host',None)
                if resident is not None:resident.close_residency()
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=False)
        self.bpy,self.objects,self.helper=fixture(arm);self.corruption=corruption;self.corrupted=False
        self.events=[];self.errors=[];self.closed=False;self.hold_batch=False;self.jobs=queue.Queue()
        self.batch_entered=threading.Event();self.release=threading.Event()
        self.listener=socket.socket();self.listener.bind(('127.0.0.1',0));self.listener.listen();self.listener.settimeout(.2)
        self.port=self.listener.getsockname()[1];self.thread=threading.Thread(target=self.serve,daemon=True);self.thread.start()
    def serve(self):
        while not self.closed:
            try:conn,address=self.listener.accept()
            except socket.timeout:continue
            except OSError:break
            try:
                with conn:
                    conn.settimeout(20);data=b''
                    while True:
                        data+=conn.recv(65536)
                        try:outer=json.loads(data);break
                        except (json.JSONDecodeError,UnicodeDecodeError):continue
                    assert outer['type']=='execute_code';code=outer['params']['code'];tree=ast.parse(code)
                    assign=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_request' for t in n.targets))
                    request=json.loads(ast.literal_eval(assign.value.args[0]));command=request['command']
                    assert command in ('capture_source_region_pair','capture_source_region_batch'),command
                    index=len(self.events);folder=self.folder/str(index).zfill(3);folder.mkdir()
                    entry=dict(index=index,command=command,request_id=request['id'],params=request['params'],request=raw(folder/'REQUEST.bin',data),script=raw(folder/'SCRIPT.py',code.encode()))
                    self.events.append(entry)
                    if self.hold_batch:
                        self.batch_entered.set();assert self.release.wait(10)
                    job=dict(code=code,folder=folder,done=threading.Event());self.jobs.put(job)
                    assert job['done'].wait(20)
                    if 'error' in job:raise AssertionError(job['error'])
                    line=job['line'];entry['native_stdout']=raw(folder/'HOST_STDOUT.txt',line.encode())
                    assert line.startswith(PREFIX);envelope=json.loads(line[len(PREFIX):]);assert 'error' not in envelope,envelope
                    entry['original_result_schema']=envelope['result'].get('schema');entry['corruption']=None
                    if command.endswith('_batch') and self.corruption and not self.corrupted:
                        self.corrupted=True;entry['corruption']=self.corruption
                        if self.corruption=='schema':envelope['result']['schema']='controlled-invalid-batch-schema'
                        elif self.corruption=='digest':envelope['result']['payload_sha256']='0'*64
                        else:raise AssertionError(self.corruption)
                        line=PREFIX+json.dumps(envelope,ensure_ascii=True,allow_nan=False,separators=(',',':'))+'\n'
                    response=json.dumps(dict(status='success',result=dict(executed=True,result=line)),ensure_ascii=True,allow_nan=False).encode()
                    entry['response']=raw(folder/'RESPONSE.bin',response);conn.sendall(response);entry['sent']=True
                    save(folder/'EVENT.json',entry)
            except BaseException as exc:
                self.errors.append(dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
    def pump(self):
        try:job=self.jobs.get_nowait()
        except queue.Empty:return
        try:
            output=io.StringIO()
            with contextlib.redirect_stdout(output):exec(compile(job['code'],str(job['folder']/'SCRIPT.py'),'exec'),{'bpy':self.bpy})
            job['line']=output.getvalue()
        except BaseException:job['error']=traceback.format_exc()
        finally:job['done'].set()
    def close(self):
        self.closed=True;self.release.set();self.listener.close();self.thread.join(3)
        assert not self.thread.is_alive();save(self.folder/'TCP.json',dict(port=self.port,events=self.events,errors=self.errors,
            synthetic_bpy=True,Blender_started=False,actual_generated_readonly_scripts=True,
            objects=[dict(name=o.name,to_mesh=o.mesh_calls,triangulations=o.triangulations,clears=o.clears) for o in self.objects]))
        assert not self.errors,self.errors
class Peer:
    def __init__(self,folder,arm,port):
        self.folder=Path(folder);self.folder.mkdir(parents=True,exist_ok=False);self.rows=[];self.q=queue.Queue()
        config=dict(schema_version='1.0',enabled=True,observe_on_prompt=False,project_root=str(HERE/'private/runtime'/arm/'repo'),
            state_file=str(self.folder/'STATE.json'),audit_file=str(self.folder/'AUDIT.jsonl'),request_budget_s=15.,blender=dict(host='127.0.0.1',port=port,timeout_s=15.))
        save(self.folder/'CONFIG.json',config)
        args=[str(PYTHON),'-I','-B','-X','utf8',str(HERE/'controls_entry.py'),config['project_root'],str(self.folder/'CONFIG.json'),'--dependencies',str(DEPENDENCIES),'--proof-dir',str(self.folder/'launch')]
        self.err=(self.folder/'STDERR.bin').open('xb');self.out=(self.folder/'STDOUT.bin').open('xb');self.tx=(self.folder/'STDIN.bin').open('xb')
        self.p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        def read():
            for line in self.p.stdout:self.out.write(line);self.out.flush();self.q.put(line)
            self.q.put(None)
        self.reader=threading.Thread(target=read,daemon=True);self.reader.start();self.args=args
    def send(self,request):
        data=json.dumps(request,ensure_ascii=False,allow_nan=False).encode()+b'\n';self.tx.write(data);self.tx.flush();self.p.stdin.write(data);self.p.stdin.flush()
    def receive(self):
        deadline=time.monotonic()+40
        while True:
            if ACTIVE_TCP is not None:ACTIVE_TCP.pump()
            try:line=self.q.get(timeout=.01);break
            except queue.Empty:
                if time.monotonic()>deadline:raise TimeoutError('stdio response unavailable')
        if line is None:raise AssertionError('production child EOF: '+(self.folder/'STDERR.bin').read_text(errors='replace'))
        result=json.loads(line);self.rows.append(result);return result
    def call(self,request):self.send(request);return self.receive()
    def close(self):
        self.p.stdin.close();rc=self.p.wait(timeout=30);self.reader.join(2);self.out.close();self.tx.close();self.err.close()
        save(self.folder/'PROCESS.json',dict(pid=self.p.pid,args=self.args,returncode=rc,original_production_stdio=True,host_substitution=False,
            observer_only='in-memory recording of original capture exceptions and post-handler connector state',Blender_started=False))
        assert rc==0
    def states(self):return [json.loads(l) for l in (self.folder/'launch/OBSERVER.jsonl').read_text(encoding='utf8').splitlines()]
def body(response):
    assert 'error' not in response,response
    value=response['result'];return json.loads(value['content'][0]['text']),value.get('isError',False)
def req(helper,boxes,batch,id):
    request=helper.request(boxes,batch=batch,session='035-local-protocol-controls');request['id']=id;return request
def handled(peer,id):return next(x['state'] for x in peer.states() if x['kind']=='handled' and x['id']==id)
def bad_reply(folder,arm,kind):
    tcp=TCPFixture(folder/'tcp',arm,kind);peer=Peer(folder/'production',arm,tcp.port);h=tcp.helper
    try:
        seed=peer.call(req(h,[h.BOXES[0]],False,'seed'));assert not body(seed)[1],seed
        seeded=handled(peer,'seed');assert seeded['alive'] and seeded['retained_capture']
        bad=peer.call(req(h,h.BOXES,True,'bad'));value,error=body(bad);assert error and tcp.corrupted,bad
        assert 'regions' not in value and 'distance_m' not in value
        after=handled(peer,'bad');count=len(tcp.events)
        ping=peer.call(dict(jsonrpc='2.0',id='ping',method='ping'));assert ping['result']=={} and len(tcp.events)==count
        follow=peer.call(req(h,[h.BOXES[0]],False,'follow'));follow_error=body(follow)[1]
        subsequent=peer.call(req(h,h.BOXES,True,'upcoming'));upcoming_error=body(subsequent)[1]
        exceptions=[s for s in peer.states() if s['kind']=='capture_exception']
        if arm=='B0':
            assert after['alive'] and after['retained_capture'] and not after['poisoned']
            assert after['retained_key']==seeded['retained_key'] and not follow_error and not upcoming_error
            assert len(tcp.events)==count+2 and exceptions[0]['type']=='ValueError'
        else:
            assert not after['alive'] and after['poisoned'] and not after['retained_capture']
            assert follow_error and upcoming_error and len(tcp.events)==count
            assert exceptions[0]['type']=='HostTransportError'
            fresh=Peer(folder/'fresh_production',arm,tcp.port)
            try:
                new=fresh.call(req(h,h.BOXES,True,'fresh'));assert not body(new)[1],new
                assert handled(fresh,'fresh')['alive'];assert len(tcp.events)==count+1
            finally:fresh.close()
        return dict(arm=arm,corruption=kind,status='PASS',seed=seeded,after_bad=after,ping_success=True,
            subsequent_transport_calls=(2 if arm=='B0' else 0),fresh_connector_success=arm!='B0',follow_error=follow_error,upcoming_error=upcoming_error,
            exception=exceptions[0],bad_public_response=bad,tcp=folder/'tcp/TCP.json',production=folder/'production')
    finally:
        try:peer.close()
        finally:tcp.close()
def normalize(value):
    if isinstance(value,Path):return str(value.resolve())
    if isinstance(value,dict):return {k:normalize(v) for k,v in value.items()}
    if isinstance(value,list):return [normalize(v) for v in value]
    return value
def reproduce():
    folder=HERE/'private/controls'/ARGS.attempt;folder.mkdir(parents=True,exist_ok=False)
    try:
        cases=[bad_reply(folder/k,'B0',k) for k in ('schema','digest')]
        value=dict(status='PASS',original_B_defect_reproduced=True,cases=normalize(cases),
            build=artifact(HERE/'private/runtime/B0/BUILD.json'),test_source=artifact(__file__),observer=artifact(HERE/'controls_entry.py'),
            scope='actual unchanged production stdio and connector TCP; synthetic bpy, actual generated readonly host scripts; no Blender/performance')
        save(folder/'REPRODUCED.json',value);print(json.dumps(dict(status='PASS',receipt=str(folder/'REPRODUCED.json'))),flush=True)
        gate=HERE/'private/controls/attempt_001_reproduce/REPRODUCED.json'
        if gate != folder/'REPRODUCED.json':save(gate,dict(status='PASS',original_B_defect_reproduced=True,receipt=artifact(folder/'REPRODUCED.json'),preserved_first_failure=artifact(gate.parent/'FAILURE.json')))
    except BaseException as exc:
        save(folder/'FAILURE.json',dict(status='FAIL',type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()));raise
def positives(folder,arm):
    tcp=TCPFixture(folder/'tcp',arm);peer=Peer(folder/'production',arm,tcp.port);h=tcp.helper;facts=[]
    try:
        tools=peer.call(dict(jsonrpc='2.0',id='tools',method='tools/list'))
        observe=next(t for t in tools['result']['tools'] if t['name']=='human_eye_scene_observe')
        if arm!='A':assert 'world_boxes_m' in json.dumps(observe['inputSchema'])
        # Parameter admission fails before transport and preserves connector.
        invalid=req(h,h.BOXES*2,arm!='A','invalid_count') if arm!='A' else req(h,[h.BOXES[0]],False,'invalid_count')
        if arm=='A':invalid['params']['arguments']['query']['region']['world_box_m']={'min':[1,0,0],'max':[0,1,1]}
        value=peer.call(invalid);assert body(value)[1] and len(tcp.events)==0
        assert handled(peer,'invalid_count')['alive']
        for i,box in enumerate(h.BOXES):
            value,error=body(peer.call(req(h,[box],False,'single_'+str(i))));assert not error,value
            facts.append(h.geometry_facts(value))
        before=handled(peer,'single_1');assert before['retained_capture']
        batch_facts=None
        if arm!='A':
            batch,error=body(peer.call(req(h,h.BOXES,True,'batch')));assert not error,batch
            batch_facts=[h.geometry_facts(row) for row in batch['regions']]
            assert batch_facts==facts,(batch_facts,facts)
            after=handled(peer,'batch');assert before['retained_key']==after['retained_key'] and after['retained_capture']
        for i,box in enumerate(h.BOXES[::-1]):
            value,error=body(peer.call(req(h,[box],False,'repeat_'+str(i))));assert not error
            assert h.geometry_facts(value)==facts[1-i]
        # Same objects, different boxes retain native evaluated residency.
        host_envelopes=[json.loads(Path(e['native_stdout']['path']).read_text()[len(PREFIX):])['result'] for e in tcp.events]
        work=[v.get('work',{}) for v in host_envelopes]
        assert all(w.get('to_mesh',0)==0 and w.get('triangulations',0)==0 for w in work[1:]),work
        assert work[0]['to_mesh']==2 and work[0]['triangulations']==2
        return dict(status='PASS',arm=arm,facts=facts,batch_facts=batch_facts,pre_send_refusal_keeps_live=True,
            batch_keeps_single_capture=arm!='A',native_residency_retained=True,work=work,transport_count=len(tcp.events))
    finally:
        try:peer.close()
        finally:tcp.close()
def cancellation(folder,arm):
    tcp=TCPFixture(folder/'tcp',arm);peer=Peer(folder/'production',arm,tcp.port);h=tcp.helper;tcp.hold_batch=True
    try:
        request=req(h,h.BOXES if arm!='A' else [h.BOXES[0]],arm!='A','pending');peer.send(request)
        assert tcp.batch_entered.wait(15),'request did not reach actual TCP fixture'
        notification=dict(jsonrpc='2.0',method='notifications/cancelled',params=dict(requestId='pending',reason='035 baseline semantics control'))
        peer.send(notification);peer.send(dict(jsonrpc='2.0',id='after_cancel_ping',method='ping'));tcp.release.set()
        response=peer.receive();assert response['id']=='pending' and not body(response)[1],response
        ping=peer.receive();assert ping['id']=='after_cancel_ping' and ping['result']=={}
        assert peer.q.empty() and len(tcp.events)==1
        return dict(status='PASS',arm=arm,actual_pending_TCP=True,cancel_notification_sent=True,
            baseline_semantics='serial stdio notification is silent; no client cancellation token exists; pending readonly request completes',
            pending_succeeded=True,notification_response_count=0,ping_succeeded=True,wire_requests=1)
    finally:
        try:peer.close()
        finally:tcp.close()
def presend(folder):
    result=[]
    for arm in ('A','B0','B'):
        bpy,objects,h=fixture(arm);p=sys.modules['_tcp035_'+arm+'.blender_mcp_host'];host=p.BlenderMCPHost(HERE/'private/runtime'/arm/'repo',port=9)
        methods=['capture_source_region_pair']+([] if arm=='A' else ['capture_source_region_batch'])
        for name in methods:
            method=getattr(host,name);boxes=h.BOXES if name.endswith('_batch') else h.BOXES[0]
            for kind,deadline,budget in [('expired',time.perf_counter_ns()-1,10000),('invalid_budget',time.perf_counter_ns()+10**9,0)]:
                try:method({'name':'Target'},{'name':'Cube'},boxes,deadline,budget)
                except ValueError as exc:assert host.is_alive and not host._poisoned;result.append(dict(arm=arm,method=name,case=kind,error=str(exc),alive=True))
                else:raise AssertionError('pre-send validation accepted invalid input')
        host.close()
    return dict(status='PASS',cases=result,transport='none: invalid admission rejected before socket creation')
def regression():
    folder=HERE/'private/controls'/ARGS.attempt;folder.mkdir(parents=True,exist_ok=False)
    try:
        barrier=json.loads((HERE/'private/controls/attempt_001_reproduce/REPRODUCED.json').read_bytes());assert barrier['status']=='PASS'
        failures=[bad_reply(folder/'bad'/k,'B',k) for k in ('schema','digest')]
        positive=[positives(folder/'positive'/a,a) for a in ('A','B0','B')]
        assert positive[0]['facts']==positive[1]['facts']==positive[2]['facts']
        cancel=[cancellation(folder/'cancel'/a,a) for a in ('A','B0','B')]
        before=presend(folder/'presend')
        value=dict(status='PASS',repair_same_protocol_pass=True,bad_replies=normalize(failures),positive=positive,cancellation=cancel,presend=before,
            builds={a:artifact(HERE/'private/runtime'/a/'BUILD.json') for a in ('A','B0','B')},repair=artifact(HERE/'repair.patch'),
            reproduction=artifact(HERE/'private/controls/attempt_001_reproduce/REPRODUCED.json'),
            harness=artifact(__file__),observer=artifact(HERE/'controls_entry.py'),Blender_started=False,performance_measurements=False)
        receipt=save(folder/'RESULT.json',value);save(HERE/'private/controls/GATE.json',dict(status='PASS',correctness=True,receipt=receipt,builds=value['builds'],repair=value['repair'],reproduction=value['reproduction']))
        print(json.dumps(dict(status='PASS',gate=str(HERE/'private/controls/GATE.json'))),flush=True)
    except BaseException as exc:
        save(folder/'FAILURE.json',dict(status='FAIL',type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()));raise
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=('reproduce','regression'),required=True);parser.add_argument('--attempt',default='attempt_001_reproduce');ARGS=parser.parse_args()
    reproduce() if ARGS.phase=='reproduce' else regression()
