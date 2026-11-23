"""027 independent numerical/cache controls and original stdio stop gates.

Synthetic correctness and explicit fault injection only, never performance data.
Each attempt has immutable raw receipts, timestamps and runtime source bindings.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
from fractions import Fraction as Q
import hashlib
import importlib
import importlib.util
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from types import ModuleType, SimpleNamespace

HERE=Path(__file__).resolve().parent
PRIVATE=HERE/'private'


def now():return datetime.now(timezone.utc).isoformat()
def read(path):return json.loads(Path(path).read_bytes())
def artifact(path):
    p=Path(path).resolve();raw=p.read_bytes()
    return {'path':str(p),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
def save(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
    return artifact(path)
def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m


def engines():
    result={}
    for arm in ('A','B'):
        alias='_scan027_'+arm;package=ModuleType(alias)
        package.__path__=[str((PRIVATE/'runtime'/arm/'repo/human_eye_plugin').resolve())];sys.modules[alias]=package
        result[arm]={name:importlib.import_module(alias+'.'+name) for name in ('surface_proximity','scene_cache','scene_residency')}
    return result


class Mesh:
    def __init__(self,object_id,vertices,faces,name=None):
        self.object_id=object_id;self.name=name or object_id
        self.vertices=[tuple(map(float,p)) for p in vertices];self.faces=[tuple(map(int,f)) for f in faces]
    def to_dict(self):return {'object_id':self.object_id,'name':self.name,'vertices':[list(p) for p in self.vertices],'faces':[list(f) for f in self.faces]}


def triangles(name,values):
    return Mesh(name,[p for tri in values for p in tri],[(i*3,i*3+1,i*3+2) for i in range(len(values))])
def point(p):return (p,p,p)


def fixtures():
    origin=triangles('a',[point((0,0,0))]);at=lambda x:triangles('b',[point((x,0,0))])
    cases=[('positive_equal',origin,at(1),1.),('positive_below_ULP',origin,at(math.nextafter(1.,0)),1.),
           ('positive_above_ULP',origin,at(math.nextafter(1.,math.inf)),1.),('zero_contact',origin,at(0),0.),
           ('zero_noncontact',origin,at(1),0.),('world_rational_square_equal',origin,at(.75),.75),
           ('no_phantom_tau_witness',origin,at(1.125),1.),
           ('rational_segment_hit',origin,triangles('b',[((1,0,1),(0,1,1),(0,1,1))]),1.25),
           ('rounded_source_provenance',origin,triangles('b',[((1,0,1),(0,2,1),(0,2,1))]),1.5)]
    for n in (256,257):
        right=triangles('b',[point((2+i,0,0)) for i in range(n)])
        cases.extend([(f'branch_{n}_negative',origin,right,1.),(f'branch_{n}_inclusive_equal',origin,right,2.)])
    repeated=triangles('a',[point((0,0,0))]*17)
    cases.append(('canonical_equal_late',repeated,triangles('b',[point((1,0,0))]+[point((-1,0,0))]*16),1.))
    segment=((1,0,1),(0,1,1),(0,1,1))
    cases.append(('floor_not_exact_bound',repeated,triangles('b',[segment,point((0,0,1))]+[segment]*7+[point((0,0,1))]*8),1.))
    tiny=math.nextafter(0.,math.inf)
    cases.append(('huge_threshold_subnormal_frame',triangles('a',[((0,0,0),(0,0,tiny),(0,0,0))]),at(1),1e308))
    return cases


def measure(kernel,left,right,*,tau=None,checkpoint=None):
    holder={};trace=[]
    def check(stage):
        trace.append(stage)
        if checkpoint:checkpoint(stage)
    opts={} if tau is None else {'_scan_threshold_m':tau}
    value=kernel.measure_surface_proximity(left,right,check,retain_exact_rank=True,retain_witness_triangles=True,
                                            _prepared_holder=holder,**opts)
    return value,holder,trace


class Stopped(RuntimeError):pass


def kernel_controls(modules,oracle):
    a,b=modules['A']['surface_proximity'],modules['B']['surface_proximity'];rows=[]
    for name,left,right,tau in fixtures():
        truth=oracle.exact_mesh_distance(left,right)
        va,ha,_=measure(a,left,right);vb,hb,trace=measure(b,left,right,tau=tau)
        expected=truth['distance_squared']<=Q(tau)**2
        proof_a=oracle.validate_measurement(va,ha,left,right,truth)
        if expected:
            assert isinstance(vb,dict) and vb.get('measurement_valid') is True,(name,type(vb),vb)
            proof_b=oracle.validate_measurement(vb,hb,left,right,truth)
            assert proof_a['public']==proof_b['public'],name
        else:
            assert type(vb) is b._SurfaceScanNegative,name
            assert oracle.key_squared(vb.threshold_key)==Q(tau)**2
            assert not any(hasattr(vb,key) for key in ('distance_m','point_a_world','point_b_world','_exact_distance_sq'))
            proof_b={'type':type(vb).__name__,'threshold_squared':str(oracle.key_squared(vb.threshold_key)),
                     'payload':vb._cache_payload(),'no_fake_distance_or_points':True}
        rows.append({'fixture':name,'inclusive_match':expected,'truth_squared':str(truth['distance_squared']),
                     'canonical_pair':list(truth['input_pair']),'A':proof_a,'B':proof_b})
    # Direct rational squared initial upper bound. It is not an irrational
    # binary64 public threshold: this is precisely an internal numerical guard.
    left=triangles('a',[point((0,0,0))]);right=triangles('b',[((1,0,1),(0,1,1),(0,1,1))])
    va,ha,_=measure(a,left,right);prepared=ha['pair'][4];factor=ha['pair'][3]
    bound=Q(3,2)*factor*factor;budget=b._Work(lambda _:None,{});winning=[]
    exact=b._nearest(prepared,budget,witness_pair=winning,_search_bound=(bound.numerator,bound.denominator))
    assert exact is not None and Q(exact[0],exact[1])==bound and winning==[0,0]
    invalid=[]
    for tau in (-1.,math.nan,math.inf,True):
        try:measure(b,left,right,tau=tau)
        except ValueError:invalid.append(repr(tau))
        else:raise AssertionError('invalid threshold accepted')
    stops=[]
    bound_case=next(row for row in fixtures() if row[0]=='branch_257_negative')
    _,holder,trace=measure(b,bound_case[1],bound_case[2],tau=1.)
    for target in ('surface_proximity_admission','surface_proximity_surface_bvh_build','surface_proximity_node_pair_visits',
                   'surface_proximity_publish','surface_proximity_complete'):
        assert target in trace
        for kind in ('cancelled','original_deadline_expired'):
            def checkpoint(stage):
                if stage==target:raise Stopped(kind)
            try:measure(b,bound_case[1],bound_case[2],tau=1.,checkpoint=checkpoint)
            except Stopped as exc:assert str(exc)==kind
            else:raise AssertionError('stopped bounded query returned a negative/positive success')
            stops.append({'stage':target,'kind':kind,'result_returned':False})
    unknowns=[]
    bad=Mesh('bad',[(0,0,0)],[(-1,0,0)])
    over=triangles('over',[point((0,0,0))]*4096)
    nonfinite=triangles('nan',[point((math.inf,0,0))])
    for label,x in [('invalid_indices',bad),('overlimit',over),('nonfinite',nonfinite)]:
        ra,_,_=measure(a,x,right);rb,_,_=measure(b,x,right,tau=1.)
        assert isinstance(rb,dict) and not rb['measurement_valid']
        assert ra['reason']==rb['reason'];unknowns.append({'case':label,'reason':ra['reason']})
    constants=('MAX_FACES','MAX_TRIANGLE_PAIRS','MAX_NARROW_PHASE_PAIRS','MAX_WORK_UNITS','MAX_BITS','LINEAR_PAIR_LIMIT')
    assert all(getattr(a,k)==getattr(b,k) for k in constants)
    return {'status':'PASS','fixtures':rows,'internal_rational_squared_equal':'3/2','invalid_thresholds_refused':invalid,
            'bounded_compute_stops':stops,'same_unknown_reasons':unknowns,'original_limits_unchanged':{k:getattr(a,k) for k in constants}}


def capture_fixture(modules,decoder=None,*,edit=False):
    decoder=decoder or modules['scene_residency'].SceneDeltaDecoder()
    ids=('a','b','c');vertices=[[(0.,0.,0.)]*3,[(.5 if edit else 2.,0.,0.)]*3,[(10.,0.,0.)]*3]
    identity={'schema_version':'1.0','document_epoch':'d'*64,'object_instances':{x:x+'-instance' for x in ids},'capture_scope':'surface_scan_candidates'}
    full=deepcopy(identity);full['capture_scope']='complete_scene_meshes'
    matrix=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
    meshrows=[{'object_id':oid,'name':oid,'_scene_resource':{'id':oid,'revision':2 if edit and oid=='b' else 1,'matrix':matrix,'scale':1}} for oid in ids]
    scene={'unit':'m','coordinate_frame':'world','source':'blender','capture_scope':'surface_scan_candidates','revision':'fixture-edit' if edit else 'fixture-base',
           'capture_state':{'instance_id':'fixture-connection','epoch':1,'revision':2 if edit else 1,'selection_key':'fixture'},'host_identity':identity,'meshes':meshrows}
    payload={'protocol':'single-read-surface-scan-v1','execution_authority':False,'capture':scene,
             'binding':{'host_source_sha256':'a'*64,'host_identity':full}}
    resources=[{'id':oid,'revision':2 if edit and oid=='b' else 1,'vertices_local':v,'faces':[[0,1,2]],'edges':[[0,1],[1,2],[2,0]]} for oid,v in zip(ids,vertices)]
    wire={'schema':'human-eye-scene-delta-v1','capture':payload,'resources':resources,'live_resources':list(ids)}
    decoded=decoder.apply(wire);deps=decoder.surface_scan_dependencies(decoded)
    assert deps is not None
    meshes=[Mesh(row['object_id'],row['vertices'],row['faces']) for row in decoded['capture']['meshes']]
    return decoder,decoded,deps,meshes


def cache_controls(modules,oracle):
    b=modules['surface_proximity'];Cache=modules['scene_cache'].SpatialSceneCache
    decoder,capture,deps,meshes=capture_fixture(modules);cache=Cache();assert cache._bind_surface_scan_meshes(meshes,deps,'c'*64,capture=capture)
    computed=[]
    def key(tau):
        fraction=Q(tau);return b._exact_distance_key(fraction.numerator**2,1,fraction.denominator)
    def call(tau,left=meshes[0],right=meshes[1],*,target=cache,scan=True,proof=True,stop=None,compute_stop=None):
        def compute():
            computed.append((left.object_id,right.object_id,tau))
            return measure(b,left,right,tau=tau if proof else None,checkpoint=compute_stop)[0]
        return target.pair_measurement(left,right,compute,algorithm_version='027-independent-controls',parameters={'exact':True},
            _surface_scan=scan,_surface_scan_threshold_key=key(tau) if proof else None,_surface_scan_checkpoint=stop)
    negative,hit=call(1.);assert not hit and type(negative)is b._SurfaceScanNegative
    lower,hit=call(.5);assert hit and type(lower)is b._SurfaceScanNegative and len(computed)==1
    higher,hit=call(3.);assert not hit and isinstance(higher,dict) and higher['distance_m']==2.
    actual,hit=call(.25);assert hit and actual['distance_m']==2. and len(computed)==2
    fresh=Cache();fresh._bind_surface_scan_meshes(meshes,deps,'c'*64,capture=capture)
    call(1.,target=fresh);nearest,hit=call(1.,target=fresh,proof=False)
    assert not hit and isinstance(nearest,dict) and nearest['distance_m']==2.
    independent,hit=call(1.,target=fresh,proof=False,scan=False)
    assert isinstance(independent,dict) and independent['measurement_valid']
    # A negative cannot be stored without the actual decoded geometry binding.
    unbound=Cache();before=len(computed);call(1.,target=unbound);call(1.,target=unbound)
    assert len(computed)==before+2 and unbound.stats()['measurement_entries']==0
    stopped=[]
    for stage in ('surface_proximity_publish','surface_proximity_complete','surface_scan_negative_cache_store'):
        for kind in ('cancelled','expired_original_deadline'):
            isolated=Cache();isolated._bind_surface_scan_meshes(meshes,deps,'c'*64,capture=capture)
            def stop(check):
                if check==stage:raise Stopped(kind)
            try:call(1.,target=isolated,stop=stop,compute_stop=stop)
            except Stopped:pass
            else:raise AssertionError('incomplete traversal/store returned')
            assert isolated.stats()['measurement_entries']==0 and isolated._measurement_bytes==0
            stopped.append({'stage':stage,'kind':kind,'entries':0,'bytes':0})
    lifecycle=Cache();lifecycle._bind_surface_scan_meshes(meshes,deps,'c'*64,capture=capture)
    call(1.,target=lifecycle);call(1.,right=meshes[2],target=lifecycle)
    decoder,edit_capture,edit_deps,edit_meshes=capture_fixture(modules,decoder,edit=True)
    lifecycle._bind_surface_scan_meshes(edit_meshes,edit_deps,'c'*64,capture=edit_capture)
    before=len(computed);changed,hit=call(1.,left=edit_meshes[0],right=edit_meshes[1],target=lifecycle)
    assert not hit and changed['distance_m']==.5
    unchanged,hit=call(1.,left=edit_meshes[0],right=edit_meshes[2],target=lifecycle)
    assert hit and type(unchanged)is b._SurfaceScanNegative and len(computed)==before+1
    _,newcapture,newdeps,newmeshes=capture_fixture(modules)
    lifecycle._bind_surface_scan_meshes(newmeshes,newdeps,'c'*64,capture=newcapture)
    reconnect,hit=call(1.,left=newmeshes[0],right=newmeshes[2],target=lifecycle);assert not hit
    cap=Cache(max_measurements=1);cap._bind_surface_scan_meshes(meshes,deps,'c'*64,capture=capture)
    call(1.,target=cap);call(1.,right=meshes[2],target=cap);assert cap.stats()['measurement_entries']==1
    again,hit=call(1.,target=cap);assert not hit and cap.stats()['measurement_entries']==1
    assert cap._bytes()==cap._slow_recount_bytes()
    state=cap.export_state();assert '_surface_scan_negative_v1' not in json.dumps(state)
    cap.import_state(state,preserve_measurements=False);assert cap.stats()['measurement_entries']==0
    unknown=Cache();unknown._bind_surface_scan_meshes(meshes,deps,'c'*64,capture=capture)
    for _ in range(2):
        value,hit=unknown.pair_measurement(meshes[0],meshes[1],lambda:{'measurement_valid':False,'reason':'fixture_unresolved'},
                algorithm_version='027-unknown',_surface_scan=True,_surface_scan_threshold_key=key(1.))
        assert not hit
    assert unknown.stats()['measurement_entries']==0
    return {'status':'PASS','checks':['same/lower threshold negative reuse','higher threshold recompute','true distance cross-threshold reuse',
            'ordinary/nearest cannot consume negative','no source binding no memo','stopped compute/cache-store zero entries',
            'EDIT changed dependency misses unchanged pair reuses','new decoder/reconnect invalidates','same LRU/bytes cap',
            'export/import never transfers negative','unknown never memoized'],'stopped_negative_receipts':stopped,
            'computation_count':len(computed),'final_byte_accounting_exact':True}


class OracleCancelled(RuntimeError):
    """Injected cooperative stop; production has no client wire cancel token."""
    pass


class ClockProxy:
    def __init__(self,original):self.original=original;self.advanced=None
    def __getattr__(self,name):return getattr(self.original,name)
    def monotonic(self):return self.original.monotonic() if self.advanced is None else self.advanced


def stdio_child(args):
    repo=PRIVATE/'runtime'/args.arm/'repo';sys.path[:0]=[str(repo.resolve()),str(HERE),str(args.dependencies)]
    from human_eye_plugin import production_server,live_service
    import inputs
    original=production_server.construct_live_service;transport=[];state={'kind':args.kind,'stage':args.stage,'checks':[],
        'checkpoint_count':0,'checkpoint_counts_by_stage':{},'trace_records_omitted':0,
        'injections':0,'exceptions':0,'Blender_started':False,'scope':'archived BASE actual product stdio fault control, no performance or client-cancellation claim'}
    trace_digest=hashlib.sha256()
    proxy=ClockProxy(live_service.time);oldtime=live_service.time;live_service.time=proxy
    def construct(config):
        service=original(config);transport.append(inputs.install(service.host,args.archive));check=service._check_request_budget
        def wrapped(stage,*,publication=False):
            budget=live_service._REQUEST_BUDGET.get();assert budget and budget['service']is service
            if 'deadline'not in state:state.update(deadline=budget['deadline'],budget_id=id(budget))
            assert state['deadline']==budget['deadline'] and state['budget_id']==id(budget)
            state['checkpoint_count']+=1
            state['checkpoint_counts_by_stage'][stage]=state['checkpoint_counts_by_stage'].get(stage,0)+1
            trace_digest.update(stage.encode()+b'\0'+str(bool(publication)).encode()+b'\0')
            event={'stage':stage,'publication':publication,'deadline':budget['deadline']}
            if len(state['checks'])<256 or stage==args.stage:state['checks'].append(event)
            else:state['trace_records_omitted']+=1
            if stage==args.stage and state['injections']==0:
                state['injections']+=1
                if args.kind=='expired':proxy.advanced=budget['deadline']+1.
                else:state['exceptions']+=1;raise OracleCancelled('cooperative cancellation injected at original checkpoint')
            try:return check(stage,publication=publication)
            except live_service.RequestBudgetError:state['exceptions']+=1;raise
        service._check_request_budget=wrapped
        return service
    production_server.construct_live_service=construct
    code=None
    try:code=production_server.main(['--config',str(args.folder/'CONFIG.json')]);return code
    finally:
        live_service.time=oldtime
        for item in transport:item.restore()
        state['process_returncode']=code;state['same_original_deadline']=all(x['deadline']==state.get('deadline')for x in state['checks'])
        state['same_deadline_assertion_executed_at_every_checkpoint']=True
        state['complete_stage_sequence_sha256']=trace_digest.hexdigest()
        save(args.folder/'HOOK.json',state)


def stdio_controls(out,archive):
    rows=[];deps=Path(sys.prefix)/'Lib/site-packages';query={'mode':'surface_scan','threshold_m':.05}
    # Use the actual frozen archived BASE request, preserving its real schema.
    archive_doc=read(archive)
    request=read(PRIVATE/'inputs/BASE_REQUEST_BRIEF.json')
    if 'params'in request:query=request['params']['arguments']['query']
    elif 'query'in request:query=request['query']
    matrix=[(arm,kind,'before_stdio_write')for arm in ('A','B')for kind in ('expired','cancelled')]
    matrix.append(('B','expired','surface_scan_negative_cache_store'))
    for arm,kind,stage in matrix:
        folder=out/('stdio_'+arm+'_'+kind+'_'+stage);folder.mkdir()
        repo=(PRIVATE/'runtime'/arm/'repo').resolve()
        save(folder/'CONFIG.json',{'schema_version':'1.0','enabled':True,'observe_on_prompt':False,'project_root':str(repo),
             'state_file':str(folder/'STATE.json'),'audit_file':str(folder/'AUDIT.jsonl'),'request_budget_s':30.,
             'blender':{'host':'127.0.0.1','port':9,'timeout_s':30.}})
        requests=[{'jsonrpc':'2.0','id':'init','method':'initialize','params':{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'027-controls','version':'1'}}},
                  {'jsonrpc':'2.0','method':'notifications/initialized'},
                  {'jsonrpc':'2.0','id':'stop','method':'tools/call','params':{'name':'human_eye_scene_observe','arguments':{'session_id':'027-controls','include_image':False,'query':query}}}]
        tx=b''.join(json.dumps(x,separators=(',',':')).encode()+b'\n'for x in requests);(folder/'STDIN.bin').write_bytes(tx)
        command=[sys.executable,'-I','-B','-X','utf8',str(Path(__file__).resolve()),'child','--arm',arm,'--kind',kind,'--stage',stage,
                 '--folder',str(folder),'--archive',str(archive),'--dependencies',str(deps)]
        started=time.perf_counter();p=subprocess.run(command,input=tx,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=repo,timeout=60,
                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        (folder/'STDOUT.bin').write_bytes(p.stdout);(folder/'STDERR.bin').write_bytes(p.stderr)
        responses=[json.loads(x)for x in p.stdout.splitlines()if x];terminal=[x for x in responses if x.get('id')=='stop'];hook=read(folder/'HOOK.json')
        body=None
        if len(terminal)==1:
            result=terminal[0].get('result',{});body=result.get('structuredContent')
            if body is None:
                text=result.get('content',[{}])[0].get('text','')
                try:body=json.loads(text)
                except ValueError:body={'raw_text':text}
        checks={'process_exit_zero':p.returncode==0,'one_terminal':len(terminal)==1,
                'only_init_and_terminal':[x.get('id')for x in responses]==['init','stop'],
                'error_not_positive_wire':len(terminal)==1 and terminal[0].get('result',{}).get('isError')is True,
                'no_positive_facts':isinstance(body,dict)and'facts'not in body and 'matches'not in body,
                'one_injection_one_exception':hook['injections']==hook['exceptions']==1,
                'same_original_deadline':hook['same_original_deadline'],
                'expected_reason':isinstance(body,dict)and (body.get('code')=='live_request_expired'if kind=='expired'else
                    body.get('status')=='error' and body.get('error')=='cooperative cancellation injected at original checkpoint'
                    and body.get('automatic_retry')is False)}
        row={'arm':arm,'kind':kind,'stage':stage,'status':'PASS'if all(checks.values())else'FAIL','checks':checks,'body':body,
             'control_wall_s':time.perf_counter()-started,'stdin':artifact(folder/'STDIN.bin'),'stdout':artifact(folder/'STDOUT.bin'),
             'stderr':artifact(folder/'STDERR.bin'),'hook':artifact(folder/'HOOK.json')};save(folder/'RESULT.json',row);rows.append(row)
        print('STDIO',arm,kind,stage,row['status'],flush=True)
    return {'status':'PASS'if all(r['status']=='PASS'for r in rows)else'FAIL','rows':rows,
            'scope':'actual original production stdio with archived transport replay and explicit checkpoint faults; no live host or timing claim'}


def run(args):
    out=PRIVATE/'oracle'/args.attempt;out.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter();report={'status':'FAIL','started_utc':now(),'sections':{},'attempt':args.attempt}
    try:
        loaded=engines();oracle=load('_truth027',HERE/'oracle.py');assert oracle.self_test()['status']=='pass'
        source={arm:{name:artifact(mod.__file__)for name,mod in group.items()}for arm,group in loaded.items()};report['runtime_sources']=source
        for name,func in (('kernel',lambda:kernel_controls(loaded,oracle)),('cache',lambda:cache_controls(loaded['B'],oracle)),
                          ('stdio',lambda:stdio_controls(out,args.archive))):
            began=time.perf_counter();value=func();value['wall_s']=time.perf_counter()-began
            report['sections'][name]=save(out/(name.upper()+'.json'),value);assert value['status']=='PASS',name
            print(name,'PASS',flush=True)
        for arm,group in loaded.items():
            for name,mod in group.items():assert artifact(mod.__file__)==source[arm][name]
        report['status']='PASS'
    except Exception as exc:
        report['error']=repr(exc);report['traceback']=traceback.format_exc();(out/'FAILURE.txt').write_text(report['traceback'],encoding='utf-8')
        raise
    finally:
        report.update(ended_utc=now(),wall_s=time.perf_counter()-start,source_sha256=artifact(__file__)['sha256'],
                      independent_oracle=artifact(HERE/'oracle.py'),new_Blender_runs=0)
        ref=save(out/'RESULT.json',report);print(json.dumps(ref),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=('run','child'));p.add_argument('--attempt',default='attempt_001')
    p.add_argument('--archive',type=Path,default=PRIVATE/'inputs/INPUTS.json');p.add_argument('--arm',choices=('A','B'));p.add_argument('--kind',choices=('expired','cancelled'))
    p.add_argument('--stage');p.add_argument('--folder',type=Path);p.add_argument('--dependencies',type=Path);options=p.parse_args()
    raise SystemExit(stdio_child(options)if options.command=='child'else run(options))
