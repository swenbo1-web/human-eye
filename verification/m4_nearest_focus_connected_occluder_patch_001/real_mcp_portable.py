"""Drive the installed MCP and one Blender subprocess in each frozen arm."""
import argparse
from collections import deque
from hashlib import sha256
import importlib.util
import io
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
BATCH = 'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
RUNS_ROOT = Path(os.environ.get('HUMAN_EYE_RUNS', Path.cwd()))
DEFAULT_ROOT = RUNS_ROOT / BATCH
PRIOR_FILES = {
    'm4_task_region_focus_feedback_001/runner.py':'a764199d0c08312bea8c66c6f75748ba11dd4407a8a3af6e571f5ee833550118',
    'm4_task_region_focus_feedback_001/worker_wire.py':'7c28595dfeb1b48e317cc40aa404efe5de91bf6e182184bf6b16d69377cb3dc0',
    'm4_directed_focus_assembly_holdout_001/harness.py':'3fd1a0ffa770c043c8d1d29083bedcf6901c6a000545b50014d4f0889a89ba5f',
}
PRIOR_ROOT = HERE.parent
if not all((PRIOR_ROOT/name).is_file() for name in PRIOR_FILES):
    PRIOR_ROOT = (RUNS_ROOT / 'M4-NEAREST-FOCUS-STRAIGHT-CREASE-001/postflight/frozen_sources/verification')
for name,digest in PRIOR_FILES.items():
    if sha256((PRIOR_ROOT/name).read_bytes()).hexdigest()!=digest:
        raise ValueError('historical_runner_source_changed/'+name)
PRIOR = PRIOR_ROOT/'m4_task_region_focus_feedback_001/runner.py'
spec = importlib.util.spec_from_file_location('prior_task_focus_runner', PRIOR)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
pin, read, save, need = prior.pin, prior.read, prior.save, prior.need
CONTRACT = HERE/'capture_contract.py'
contract_spec=importlib.util.spec_from_file_location('frozen_stock_capture_contract',CONTRACT)
contract=importlib.util.module_from_spec(contract_spec)
contract_spec.loader.exec_module(contract)
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
SCOPE_WORKER = HERE/'layer_worker.py'
SCOPE_COMMAND = 'harness_select_fixture_scope'
CASES = ('d01','d01_WARM','d01_NO_IMAGE','d02','d03','d04','d05','d06','SELF_OCCLUSION','VISIBLE')
BASELINE = '69adacd94721bb4bfcb58c6ae593bb329dc3da7b'
BASELINE_SOURCE = 'e5d76460576cce51d4442e9926248b17b0151af89c4604ff60d8723c094762fc'
BASELINE_WHEEL = '934e96a2c886c32ded780d6da2cbb7e3b5d6b6782f462ef3425a6150fe9eadad'
BASELINE_CUSTODY = '3c72742e7acebe210247740473c29826aeb590500fb389195e075844082cebfb'
MAX_LINE = 64*1024*1024
PROFILE = {'request_budget_s': 30, 'startup_timeout_s': 45, 'wire_timeout_s': 50,
           'slot_window_ns': 190_000_000_000, 'two_actual_rasters_per_request': 2, 'blender_hosts_per_arm': 1, 'models': 0}


def confirmed(item):
    path = Path(item['path']).resolve(strict=True)
    actual = pin(path)
    need(all(actual[k] == item[k] for k in ('bytes','sha256')), 'frozen_input_changed/' + str(path))
    return path


def fixture_for(root):
    folder = root/'preflight/fixture'
    receipt = folder/'ASSET_BINDING.json'
    value = read(receipt)
    need(value['save_count'] == 1 and value['rasters'] == 0 and value['reopened_source_exact']
         and confirmed(value['builder']) == HERE/'build_fixture.py'
         and confirmed(value['builder_dependency']) == HERE.parent/'m4_nearest_focus_straight_crease_001/build_fixture.py'
         and confirmed(value['capture_contract']) == CONTRACT
         and confirmed(value['stock_capture_index']) == folder/'STOCK_CAPTURE_INDEX.json'
         and confirmed(value['plan']) == root/'review/PLAN.md', 'wrong_blender_fixture_receipt')
    files = {k:confirmed(value[k]) for k in ('asset','source','truth','requests')}
    need(files == {'asset':folder/'main.blend','source':folder/'CURRENT_SOURCE.json',
                   'truth':folder/'TRUTH.json','requests':folder/'REQUESTS.json'}, 'wrong_fixture_artifact_path')
    corpus = read(files['requests'])
    need([row['label'] for row in corpus] == list(CASES)
         and [row['arguments']['include_image'] for row in corpus] == [True,True,False,True,True,True,True,True,True,True]
         and corpus[0]['arguments']==corpus[1]['arguments']
         and read(files['truth'])['asset_sha256']==pin(files['asset'])['sha256'], 'fixture_request_corpus_drift')
    return {'blend':pin(files['asset']),'source':pin(files['source']),'truth':pin(files['truth']),
            'requests':pin(files['requests']),'asset_binding':pin(receipt)}, corpus


def install_for(root, arm):
    path = (root.parent/'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001/preflight/INSTALL_CUSTODY.json'
            if arm == 'A' else root/'preflight/INSTALL_CUSTODY.json')
    custody = read(path)
    if arm == 'A':
        need(pin(path)['sha256']==BASELINE_CUSTODY and custody['candidate_commit']==BASELINE
             and custody['source_sha256']==BASELINE_SOURCE and custody['wheel']['sha256']==BASELINE_WHEEL,
             'baseline_identity_changed')
    else:
        build = read(confirmed(custody['build']))
        need(build['parent_commit']==BASELINE and build['candidate_commit']==custody['candidate_commit']
             and custody['source_sha256'] != BASELINE_SOURCE, 'candidate_not_built_from_fixed_baseline')
    site = Path(custody['installation']['path']).resolve(strict=True)
    need(custody['passed'] and custody['runtime_sources']==len(custody['source_manifest'])==146
         and confirmed(custody['python'])==Path(sys.executable).resolve() and sys.flags.isolated
         and sys.dont_write_bytecode, 'runtime_or_installation_invalid')
    for field in ('wheel','blender','build'):
        confirmed(custody[field])
    for dep in custody['dependencies'].values():
        confirmed(dep['module'])
    loaded = [pin(site/row['path'])['sha256'] for row in custody['source_manifest']]
    need(loaded==[row['sha256'] for row in custody['source_manifest']], 'installed_runtime_source_changed')
    return pin(path), custody, site


def check_freeze(root, arm, fixture, installation):
    path = root / ('preflight/FROZEN_BASELINE.json' if arm=='A' else 'preflight/FROZEN_CANDIDATE.json')
    freeze = read(path)
    need(freeze['batch']==BATCH, 'freeze_wrong_batch')
    file = freeze['baseline_installation'] if arm=='A' else freeze['candidate_installation']
    need(confirmed(file)==Path(installation['path']).resolve(), 'freeze_wrong_installation')
    need(all(confirmed(freeze['fixture'][k]) == Path(record['path']).resolve()
             for k,record in fixture.items()), 'freeze_wrong_fixture')
    inputs = {confirmed(item) for item in freeze.get('inputs', ())}
    need({SCOPE_WORKER,CONTRACT,root/'preflight/fixture/STOCK_CAPTURE_INDEX.json',
          root/'preflight/fixture/SCENE_LAYERS.json'} <= inputs,
         'fixture_layer_worker_or_scope_map_not_frozen')
    return pin(path)


def packets(corpus):
    rows = [('initialize',{'protocolVersion':'2024-11-05','capabilities':{},
                           'clientInfo':{'name':'owned-connected-occluder-patch-check','version':'1'}},'INITIALIZE'),
            ('tools/list',{},'DIRECTORY')]
    rows.extend(('tools/call',{'name':'human_eye_scene_observe','arguments':r['arguments']},r['label']) for r in corpus)
    return [(label,{'jsonrpc':'2.0','id':i,'method':method,'params':params})
            for i,(method,params,label) in enumerate(rows,1)]


def encode(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')+b'\n'


def scope_map(root, source):
    path = root/'preflight/fixture/SCENE_LAYERS.json'
    names = read(path)
    need(source['default_scenario']=='d01'
         and names == {k:[v['scene'],v['view_layer']] for k,v in source['scenarios'].items()}
         and tuple(names)==tuple(dict.fromkeys(scope_name(label) for label in CASES)),
         'fixture_layer_map_drift')
    return path, names


def verify_initial_source(capture, source):
    wanted = {r['name']:{k:r['evaluated'][k] for k in ('vertices_world','triangles')} for r in source['objects']}
    actual = {r['name']:{'vertices_world':r['vertices'],'triangles':r['faces']} for r in capture['meshes']}
    displayed = {row['host_id']:row['visible_get'] for row in capture['display_snapshot']['objects']}
    actual_mask = {mesh['name']:displayed[mesh['object_id']] for mesh in capture['meshes']}
    identities = capture['host_identity']['object_instances']
    contract.check_source(capture,source['stock_normalized_geometry_sha256'],source['stock_order'])
    need(actual==wanted and len(actual)==len(capture['meshes'])
         and actual_mask=={r['name']:r['visible'] for r in source['objects']}
         and set(identities)==set(displayed)
         and all(row['instance_id']==identities[row['host_id']] for row in capture['display_snapshot']['objects'])
         and capture['display_snapshot']['view_layer']['name']==source['view_layer']
         and capture['unit']=='m' and capture['coordinate_frame']=='world' and capture['source']=='blender'
         and capture['capture_state'] is not None and capture['display_snapshot']['status']=='captured',
         'actual_blender_scope_differs_from_frozen_readback/'+source['scene'])


def capture_content(value):
    return {key:part for key,part in value.items() if key not in {'revision','capture_state'}}


class ScopedLaunch(prior.Launch):
    def Popen(self, command, *args, **options):
        need(not self.called and not args and options.get('shell') is False,
             'second_or_unrecognized_blender_launch')
        self.called=True
        need(command==[self.settings['blender']['path'],'--factory-startup','--disable-autoexec',
                       '--background',str(self.fixture),'--python',str(SCOPE_WORKER),
                       '--',self.settings['candidate_site']]
             and options.get('creationflags',0)&NO_WINDOW,'owned_closed_scope_worker_command')
        recipe={'command_sha256':sha256(encode(command).rstrip(b'\n')).hexdigest(),
                'bootstrap_sha256':pin(SCOPE_WORKER)['sha256'],'typed_scope_worker':pin(SCOPE_WORKER),
                'scene_layers':self.settings['scene_layers'],'fixture':pin(self.fixture),
                'at_ns':time.perf_counter_ns(),'attempt':self.mode=='formal','python_pid':os.getpid(),
                'headless_autoexec_disabled':True,'geometry_preflight_reads':0}
        if self.mode=='cold':
            save(self.folder/'AT_APPOINTMENT.json',recipe)
            raise prior.prior.AtReservation()
        save(self.folder/'Blender_RESERVATION.json',recipe)
        install=self.settings['installation']
        layers=self.settings['scene_layers']
        options['env']={**os.environ,'HE_ITERATIVE_CUSTODY':install['path'],
                        'HE_ITERATIVE_CUSTODY_SHA256':install['sha256'],
                        'HE_ITERATIVE_SCOPES':layers['path'],'HE_ITERATIVE_SCOPES_SHA256':layers['sha256']}
        self.process=subprocess.Popen(command,**options)
        self.wire=prior.WorkerWire(self.folder/'worker_wire')
        self.wire.attach(self.process)
        save(self.folder/'Blender_SPAWN.json',{'pid':self.process.pid,'started_ns':time.perf_counter_ns()})
        return self.process


class NativeScopes:
    def __init__(self, host, folder, source, names):
        self.host=host
        self.folder=folder
        self.source=source['scenarios']
        self.names=names
        self.active='d01'
        self.before={}
        self.completed=[]
        self.switches=0

    def capture(self,label,when):
        folder=self.folder/'scenarios'/label
        folder.mkdir(parents=True,exist_ok=True)
        started=time.perf_counter_ns()
        value=self.host.capture_scene()
        closed=time.perf_counter_ns()
        verify_initial_source(value,self.source[label])
        artifact=folder/(when+'.json')
        save(artifact,value)
        return value,{'path':pin(artifact),'command_id':self.host._sequence,
                      'started_ns':started,'closed_ns':closed,'capture_state':value['capture_state'],
                      'revision':value['revision'],'display':value['display_snapshot']['view_layer']}

    def start(self):
        self.before['d01']=self.capture('d01','before')
        return self.before['d01'][0]

    def switch(self,label):
        started=time.perf_counter_ns()
        old=self.active
        receipt=self.host._request(SCOPE_COMMAND,{'scenario':label})
        returned=time.perf_counter_ns()
        need(receipt['scenario']==label and receipt['before']==self.names[old]
             and receipt['after']==self.names[label]
             and receipt['native_pid']==self.host._process.pid
             and started<=receipt['started_ns']<=receipt['closed_ns']<=returned,
             'private_scope_receipt_mismatch')
        self.switches+=1
        self.active=label
        return {'command_id':self.host._sequence,'held_native_receipt':receipt,
                'sent_ns':started,'received_ns':returned}

    def before_call(self,label):
        scope=scope_name(label)
        if scope==self.active:
            return
        need(scope not in self.before and self.completed[-1]['scenario']==self.active,
             'scope_transition_before_previous_ended')
        selected=self.switch(scope)
        folder=self.folder/'scenarios'/scope
        folder.mkdir(parents=True,exist_ok=False)
        save(folder/'SWITCH.json',selected)
        self.before[scope]=self.capture(scope,'before')

    def after_call(self,label):
        scope=scope_name(label)
        if label in ('d01','d01_WARM'):
            return
        need(scope==self.active,'wrong_current_scope_on_close')
        original, before=self.before[scope]
        actual, after=self.capture(scope,'after')
        same=capture_content(original)==capture_content(actual)
        row={'scenario':scope,'before':before,'after':after,'same_geometry_identities_display':same}
        self.completed.append(row)
        save(self.folder/'scenarios'/scope/'BRACKET.json',row)
        need(same,'scope_capture_changed/'+scope)

    def finish(self,full=True):
        need(not full or [row['scenario'] for row in self.completed]==list(self.names),
             'incomplete_scope_closure')
        if self.active!='d01':
            save(self.folder/'RESTORE.json',self.switch('d01'))
        value, post=self.capture('d01','restore')
        same=capture_content(value)==capture_content(self.before['d01'][0])
        save(self.folder/'SCOPES.json',{'scenarios':self.completed,'restore':post,
                    'restore_same_geometry_identities_display':same,'actual_switch_count':self.switches,
                    'same_scope_comparison_ignores':['capture_state','revision']})
        need(same,'d01_content_drift_after_restore')
        return value


def scope_name(label):
    return 'd01' if label in {'d01_WARM','d01_NO_IMAGE'} else label


def instrument(service, folder, corpus, *, before_case=None, after_case=None):
    from human_eye_plugin import active_observation_images, observation_focus
    original_observe = service._observe_active_observation
    original_capture = observation_focus._capture_region_frame
    original_raster = active_observation_images.rasterize_attention
    active, next_cases = None, deque(corpus)

    def observe(session, **kwargs):
        nonlocal active
        need(active is None and next_cases, 'unregistered_service_dispatch')
        row = next_cases.popleft()
        args = row['arguments']
        need(kwargs.get('include_image') is args['include_image']
             and [kwargs.get('selector')]==args['query']['objects']
             and kwargs.get('focus')==args['query']['focus']
             and kwargs.get('task_query') is None and kwargs.get('region_task') is None,
             'original_argument_normalization_changed')
        if before_case is not None:
            before_case(row['label'])
        case = folder/'cases'/row['label']
        case.mkdir(parents=True)
        frames = []
        work = {'label':row['label'],'raster_calls':[], 'service_started_ns':time.perf_counter_ns(),
                'completion_error':None}
        active = (work, frames)
        try:
            result = original_observe(session, **kwargs)
            work['service_returned_ns'] = time.perf_counter_ns()
            save(case/'PRODUCER.json',result)
            return result
        except BaseException as err:
            work['completion_error'] = type(err).__name__ + ': ' + str(err)
            raise
        finally:
            work.setdefault('service_returned_ns',time.perf_counter_ns())
            save(case/'WORK.json', work)
            save(case/'FRAMES.json', frames)
            active = None
            if after_case is not None:
                after_case(row['label'])

    def capture(*args, **kwargs):
        need(active is not None, 'source_frame_without_active_request')
        started = time.perf_counter_ns()
        frame, sample = original_capture(*args, **kwargs)
        completed = time.perf_counter_ns()
        prepared = args[0]
        offsets = prepared.images._patch_mapping['arrays']['face_patch_offsets']
        active[1].append({'frame':frame,'sample':sample,'object_index':prepared.object_index,
            'source_triangle_indices':list(prepared.source_triangle_indices),
            'face_patch_offsets':[int(value) for value in offsets],
            'source_mapping':prepared.source_mapping,'started_ns':started,'completed_ns':completed,
            'png':pin(frame['image_path']),'npz':pin(frame['arrays_path'])})
        return frame, sample

    def raster(*args, **kwargs):
        need(active is not None and len(active[0]['raster_calls'])<PROFILE['two_actual_rasters_per_request'],
             'two_actual_rasters_per_request')
        event = {'started_ns':time.perf_counter_ns(),'completed':False}
        active[0]['raster_calls'].append(event)
        try:
            result = original_raster(*args, **kwargs)
            event['completed'] = True
            return result
        finally:
            event['closed_ns'] = time.perf_counter_ns()

    service._observe_active_observation = observe
    observation_focus._capture_region_frame = capture
    active_observation_images.rasterize_attention = raster
    return next_cases


def process_memory(process, boundary):
    started=time.perf_counter_ns()
    evidence={'boundary':boundary,'pid':os.getpid() if process is None else process.pid,
              'handle_scope':'actual_executor' if process is None else 'owned_native_popen_handle',
              'source':'GetProcessMemoryInfo','measurement_scope':'entire_owned_process_peak_since_start'}
    try:
        import ctypes
        from ctypes import wintypes

        class MemoryCounters(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD), *[
                (key,ctypes.c_size_t) for key in ('PeakWorkingSetSize','WorkingSetSize',
                 'QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage',
                 'QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage','PrivateUsage')]]

        call=ctypes.WinDLL('psapi',use_last_error=True).GetProcessMemoryInfo
        call.argtypes=[wintypes.HANDLE,ctypes.POINTER(MemoryCounters),wintypes.DWORD]
        call.restype=wintypes.BOOL
        counters=MemoryCounters()
        counters.cb=ctypes.sizeof(counters)
        if process is None:
            current=ctypes.WinDLL('kernel32',use_last_error=True).GetCurrentProcess
            current.argtypes=[]
            current.restype=wintypes.HANDLE
            handle=current()
        else:
            handle=int(process._handle)
        if not call(handle,ctypes.byref(counters),counters.cb):
            raise ctypes.WinError(ctypes.get_last_error())
        if counters.PeakWorkingSetSize<=0:
            raise ValueError('peak_working_set_unreported')
        evidence.update(status='measured',peak_working_set_bytes=counters.PeakWorkingSetSize,
                        working_set_bytes=counters.WorkingSetSize,private_bytes=counters.PrivateUsage,
                        peak_pagefile_bytes=counters.PeakPagefileUsage)
    except (OSError,ValueError,TypeError,ImportError,AttributeError) as error:
        evidence.update(status='unavailable',reason=type(error).__name__+': '+str(error))
    evidence.update(started_ns=started,closed_ns=time.perf_counter_ns())
    return evidence


def worker(root, arm, stage):
    fixture, corpus = fixture_for(root)
    installed_pin, install, site = install_for(root,arm)
    folder = root / ('slots' if stage == 'real' else 'preflight/real_entry_probe_final') / arm
    if stage == 'real':
        registration = read(folder/'REGISTERED.json')
        need(registration == {'arm':arm,'freeze':check_freeze(root,arm,fixture,installed_pin),'profile':PROFILE},
             'worker_without_frozen_registration')
    sys.path.insert(0,str(site))
    from human_eye_plugin import blender_process, live_spatial_mcp
    from human_eye_plugin.live_service import LiveSpatialService
    from human_eye_plugin.runtime_identity import runtime_identity
    ident = runtime_identity()
    need(ident['source_kind']=='installed_distribution' and ident['source_sha256']==install['source_sha256']
         and ident['source_files']==install['source_manifest'], 'worker_import_is_not_frozen_installed_product')
    config_path = folder/'config.json'
    save(config_path,{'schema_version':'1.0','enabled':True,'project_root':str(folder),'state_file':'state.json',
                      'audit_file':'audit.jsonl','request_budget_s':PROFILE['request_budget_s'],
                      'expected_identity':{'source_sha256':ident['source_sha256']}})
    copy = prior.prior.copied_input(folder, {'fixture': fixture['blend']})
    real_subprocess = blender_process.subprocess
    source=read(fixture['source']['path'])
    layers,names=scope_map(root,source)
    launch = ScopedLaunch(folder,'formal' if stage=='real' else 'cold',
                          {'blender':install['blender'],'candidate_site':str(site),
                           'installation':installed_pin,'scene_layers':pin(layers)},copy)
    blender_process.subprocess = launch
    host,initial,post,failure,scoper=None,None,None,None,None
    mcp_memory=[]
    try:
        if stage == 'probe':
            trial = LiveSpatialService(config_path,host=object(),production_mode=True)
            entered = []
            def boundary(session, **kwargs):
                entered.append(kwargs)
                raise ValueError('offline_preflight_boundary_after_parameter_normalization')
            trial._observe_active_observation = boundary
            malformed = {'label':'MALFORMED','arguments':{
                **corpus[0]['arguments'], 'query':{**corpus[0]['arguments']['query'], 'focus':{'task_region':{}}}}}
            input_stream = io.StringIO(b''.join(encode(req) for _,req in packets([malformed,*corpus])).decode())
            output_stream = io.StringIO()
            live_spatial_mcp.run_stdio_mcp_server(trial,input_stream,output_stream)
            rx = [json.loads(line) for line in output_stream.getvalue().splitlines()]
            need(len(rx) == len(corpus)+3 and len(entered)==len(corpus) and rx[2]['result']['isError']
                 and rx[0]['result']['_meta']['human_eye']['source_sha256']==install['source_sha256']
                 and all('offline_preflight_boundary_after_parameter_normalization' in item['result']['content'][0]['text']
                         for item in rx[3:]), 'actual_installed_public_tool_preflight_failed')
            save(folder/'PUBLIC_ENTRY.json',{'replies':rx,'normalized':entered,'product_identity':ident,
                                            'candidate_site':str(site),'host_launches':0})
        try:
            host = blender_process.BlenderProcessHost(install['blender']['path'],copy,timeout=25,
                                                      startup_timeout=PROFILE['startup_timeout_s'],worker_path=SCOPE_WORKER)
        except prior.prior.AtReservation:
            need(stage=='probe' and launch.process is None, 'unexpected_launch_reservation')
            return
        need(stage=='real' and host._process is launch.process, 'unexpected_or_unowned_actual_host')
        service = LiveSpatialService(config_path,host=host,production_mode=True)
        scoper=NativeScopes(host,folder,source,names)
        initial=scoper.start()
        save(folder/'initial_capture.json',initial)
        before = pin(folder/'initial_capture.json')
        save(folder/'ready.json',{'pid':host._process.pid,'mcp_worker_pid':os.getpid(),
                                 'initial_capture':before,'source':ident,
                                 'fixture':pin(copy)})
        pending = instrument(service,folder,corpus,before_case=scoper.before_call,after_case=scoper.after_call)
        def finish():
            nonlocal post
            mcp_memory.append(process_memory(None,'public_eof_before_scope_restore'))
            post=scoper.finish(full=not pending)
            save(folder/'post_capture.json',post)
        service.close = finish
        live_spatial_mcp.run_stdio_mcp_server(service)
        need(not pending and post is not None,'public_stream_closed_before_all_cases_or_capture')
    except BaseException as error:
        failure = type(error).__name__ + ': ' + str(error)
        raise
    finally:
        blender_process.subprocess = real_subprocess
        if stage=='real' and scoper is not None and scoper.active!='d01' and host.is_alive:
            try:
                save(folder/'EARLY_RESTORE.json',scoper.switch('d01'))
            except (ValueError, RuntimeError, OSError) as cleanup_error:
                save(folder/'EARLY_RESTORE_FAILURE.json',{'error':str(cleanup_error)})
        if stage == 'real':
            proc = launch.process
            memory=[]
            if proc is not None:
                memory.append(process_memory(proc,'before_shutdown'))
            try:
                if host is not None:
                    host.close()
                elif proc is not None and proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=3)
                if launch.wire is not None:
                    launch.wire.publish()
            finally:
                if proc is not None:
                    memory.append(process_memory(proc,'after_shutdown'))
                after = pin(copy)
                save(folder/'closed.json',{'pid':proc.pid if proc else None,'native_spawned':proc is not None,
                    'memory':memory,
                    'blender_exit':proc.poll() if proc else None,'failure':failure,
                    'same_before_after_capture':initial is not None and post is not None
                    and capture_content(initial)==capture_content(post),
                    'raw_before_after_capture_equal':initial is not None and initial==post,
                    'scopes':pin(folder/'SCOPES.json') if (folder/'SCOPES.json').is_file() else None,
                    'fixture_sha256_before':fixture['blend']['sha256'],'fixture_sha256_after':after['sha256'],
                    'post_capture':pin(folder/'post_capture.json') if post is not None else None})
                mcp_memory.append(process_memory(None,'after_owned_native_shutdown'))
                save(folder/'MCP_WORKER_MEMORY.json',{'pid':os.getpid(),'records':mcp_memory})


def run(root,arm,stage):
    fixture, corpus = fixture_for(root)
    install_pin, _, _ = install_for(root,arm)
    if stage == 'run':
        freeze = check_freeze(root,arm,fixture,install_pin)
        folder = root/'slots'/arm
        folder.mkdir(parents=True,exist_ok=False)
        save(folder/'REGISTERED.json',{'arm':arm,'freeze':freeze,'profile':PROFILE})
        worker_stage = 'real'
    else:
        folder = root/'preflight/real_entry_probe_final'/arm
        folder.mkdir(parents=True,exist_ok=False)
        worker_stage = 'probe'
    command = [sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),str(root),'worker',arm,worker_stage]
    with (folder/'stderr.bin').open('xb') as err:
        slot_started = time.perf_counter_ns()
        deadline = slot_started + PROFILE['slot_window_ns']
        process = subprocess.Popen(command,cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                    stderr=err,creationflags=NO_WINDOW,env=prior.prior.process_env())
        replies = queue.Queue()
        wire = []
        failed = None
        def receive():
            try:
                while raw := process.stdout.readline(MAX_LINE+1):
                    replies.put(raw)
            except (OSError,ValueError) as exc:
                replies.put(exc)
            finally:
                replies.put(None)
        reader = threading.Thread(target=receive,daemon=True)
        try:
            reader.start()
            if stage=='run':
                for label, packet in packets(corpus):
                    index = packet['id']
                    path = folder/'wire'/f'{index:03d}'
                    path.mkdir(parents=True)
                    tx = encode(packet)
                    (path/'TX.bin').write_bytes(tx)
                    start = time.perf_counter_ns()
                    process.stdin.write(tx)
                    process.stdin.flush()
                    remaining = (deadline-time.perf_counter_ns())/1e9
                    need(remaining > 0, 'absolute_slot_window_exhausted')
                    rx = replies.get(timeout=min(remaining,PROFILE['wire_timeout_s']))
                    received = time.perf_counter_ns()
                    need(type(rx) is bytes and len(rx)<=MAX_LINE and rx.endswith(b'\n'),
                         'public_response_not_complete/' + label)
                    (path/'RX.bin').write_bytes(rx)
                    response = json.loads(rx)
                    need(response['id']==index and response['jsonrpc']=='2.0','public_response_id_mismatch')
                    wire.append({'label':label,'id':index,'tx':pin(path/'TX.bin'),'rx':pin(path/'RX.bin'),
                                 'sent_ns':start,'received_ns':received,
                                 'success':not ('error' in response or response.get('result',{}).get('isError'))})
        except BaseException as exc:
            failed = type(exc).__name__ + ': ' + str(exc)
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=35)
            except subprocess.TimeoutExpired:
                failed = 'worker_close_timeout' if failed is None else failed
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
            if reader.ident is not None:
                reader.join(timeout=5)
            process.stdout.close()
    if stage=='run':
        with (folder/'wire/INDEX.jsonl').open('xb') as stream:
            for item in wire:
                stream.write(encode(item))
        closed = read(folder/'closed.json') if (folder/'closed.json').is_file() else None
        complete_ns = time.perf_counter_ns()-slot_started
        memory_path=folder/'MCP_WORKER_MEMORY.json'
        memory=read(memory_path) if memory_path.is_file() else None
        if memory is not None:
            ready=read(folder/'ready.json') if (folder/'ready.json').is_file() else None
            need((ready is None or ready['mcp_worker_pid']==memory['pid'])
                 and all(row['pid']==memory['pid'] for row in memory['records']),
                 'mcp_executor_memory_identity_mismatch')
        success = failed is None and complete_ns<=PROFILE['slot_window_ns'] and process.returncode==0 and len(wire)==len(corpus)+2 and all(r['success'] for r in wire) \
            and closed is not None and closed['blender_exit']==0 and closed['same_before_after_capture'] \
            and closed['fixture_sha256_after']==fixture['blend']['sha256']
        save(folder/'RESULT.json',{'arm':arm,'passed':success,'worker_exit':process.returncode,'closed':closed,
                 'failure':failed,'model_consumers':0,'profile':PROFILE,'complete_slot_ns':complete_ns,
                 'confirmed_wire_exchanges':len(wire),'memory':memory,
                 'memory_receipt':pin(memory_path) if memory is not None else None})
    else:
        success = failed is None and process.returncode==0 and (folder/'PUBLIC_ENTRY.json').is_file() \
            and (folder/'AT_APPOINTMENT.json').is_file() and not (folder/'Blender_SPAWN.json').exists()
        save(folder/'RESULT.json',{'arm':arm,'passed':success,'worker_exit':process.returncode,
                 'failure':failed,'fixture':fixture,'installed':install_pin,'blender_starts':0,'model_consumers':0})
    need(success,'public_runner_did_not_complete/' + arm + '/' + stage)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('stage',choices=('worker','run','probe'))
    parser.add_argument('arm',choices=('A','B'))
    parser.add_argument('worker_stage',nargs='?',choices=('probe','real'))
    options=parser.parse_args()
    root=options.root.resolve(strict=True)
    need(root==DEFAULT_ROOT.resolve(), 'only_the_frozen_batch_root_is_supported')
    if options.stage=='worker':
        worker(root,options.arm,options.worker_stage)
    else:
        run(root,options.arm,options.stage)
