"""Public MCP plus owned Blender peer qualification for the reachable-view native fixture and unchanged ordinary rail."""
import argparse
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
from queue import Empty, Queue
import shutil
import subprocess
import sys
from threading import Thread
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as source

BATCH='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
REACHABLE='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
REACHABLE_INSTALL='d4b7c8d2e765358112848d0dd2275ba24d94b4e1cd72d7cb9a76b84d95984fed'
RECOVERY_B='324f24e9e8b4575cb173c9c4de189c670ce6e6f2'
PRIOR='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
BASELINE='bd6f9066877cbb8a40cece4343ae0be0e6fbffec'
BASELINE_CUSTODY='197bb22b627ba67a33d6cdf3b670995992cbb154cde8bbe37220d353b42857d2'
NORMAL_ORDER=('RAIL_NATURAL','RAIL_EXPLICIT','RAIL_WARM','RAIL_NO_IMAGE')
TASK_ORDER=('h13','h14')
WINDOW_NS=220_000_000_000
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
MAX_LINE=64*1024*1024
TOOL='human_eye_scene_observe'
need,read,save,pin=source.require,source.read,source.save,source.pin


def verified(p):
    actual=pin(p['path'])
    need(actual['sha256']==p['sha256'] and actual['bytes']==p['bytes'],'frozen_item_changed/'+actual['path'])
    return Path(actual['path'])


def encode(value):
    return (json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n').encode('utf8')


def documented(root):
    f=root/'preflight/recovery'
    reuse=f/'FIXTURE_REUSE.json'
    receipt=read(reuse)
    need(receipt['passed'] and receipt['authoring_saves']==0,'old_fixture_reuse_required')
    verified(receipt['plan'])
    verified(receipt['admission'])
    binding=verified(receipt['reused_binding'])
    need(binding==f/'ASSET_BINDING.json','wrong_reused_binding')
    asset=read(binding)
    need(asset['passed'] and asset['save_count']==asset['source_authoring_saves']==1
        and asset['rasters']==0 and asset['reopened_source_exact'],'one_prior_reopened_fixture_required')
    for key,val in asset.items():
        if not isinstance(val,dict) or 'path' not in val:
            continue
        if key in ('builder','builder_dependency'):
            snapshot=receipt['retained_previous_scripts'][key]
            need(snapshot['sha256']==val['sha256'] and snapshot['bytes']==val['bytes'],'historical_builder_changed')
            verified(snapshot)
        else:
            verified(val)
    return pin(binding),asset


def installation(root,arm):
    path=root.parent/PRIOR/'preflight/INSTALL_CUSTODY.json' if arm=='A' else root.parent/REACHABLE/'preflight/INSTALL_CUSTODY.json'
    custody=read(path)
    need(custody['passed'] and len(custody['source_manifest'])==custody['runtime_sources'] and sys.flags.isolated
        and sys.dont_write_bytecode,'wrong_runtime_launch')
    if arm=='A':
        source.pinned(path,BASELINE_CUSTODY)
        need(custody['candidate_commit']==BASELINE,'baseline_commit_changed')
    else:
        source.pinned(path,REACHABLE_INSTALL)
        need(custody['candidate_commit']==RECOVERY_B,'second_existing_runtime_changed')
        prior=read(verified(custody['build']))
        need(prior['parent_commit']==BASELINE and prior['candidate_commit']==custody['candidate_commit'],'wrong_B_lineage')
    for key in ('python','wheel','blender','build'):
        verified(custody[key])
    need(Path(custody['python']['path']).resolve()==Path(sys.executable).resolve(),'wrong_A_or_B_python')
    site=Path(custody['installation']['path']).resolve(strict=True)
    for item in custody['source_manifest']:
        source.pinned(site/item['path'],item['sha256'])
    return pin(path),custody,site


def study_freeze(root,arm,asset_pin,installation_pin):
    p=root/'preflight/recovery'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
    v=read(p)
    need(v['batch']==BATCH,'freeze_batch_mismatch')
    actual=v['baseline_installation' if arm=='A' else 'candidate_installation']
    need(verified(actual)==Path(installation_pin['path']),'freeze_install_changed')
    observed={verified(x) for x in v['inputs']}
    required={HERE/name for name in ('real_mcp_recovery.py','owned_blender_peer.py','private_producer_trace.py',
                                    'capture_contract.py','replay_peer.py','verify_native_peer_bootstrap.py','bind_recovery.py')}
    reuse=root/'preflight/recovery/FIXTURE_REUSE.json'
    required.update({reuse,Path(asset_pin['path'])})
    reuse_value=read(reuse)
    required.update(verified(reuse_value[key]) for key in ('old_original_binding','plan','admission'))
    required.update(verified(row) for row in reuse_value['retained_previous_scripts'].values())
    receipt=read(asset_pin['path'])
    required.update(verified(receipt[k]) for k in
       ('asset','ordinary_rail_asset','stock','requests','scopes','proof','authoring','plan','prior_formal_source'))
    required.update(verified(v['raw']) for v in read(receipt['stock']['path'])['scenarios'].values())
    need(required<=observed,'freeze_incomplete_runtime_or_fixture_inputs')
    return pin(p)


def wait_file(path,process,end):
    while time.perf_counter_ns()<end:
        if path.is_file():
            try:
                return read(path)
            except (OSError,json.JSONDecodeError):
                pass
        if process.poll() is not None:
            raise RuntimeError('process_exited_before_receipt/'+str(path))
        time.sleep(.02)
    raise TimeoutError('receipt_window_expired/'+str(path))


def process_peak(process):
    if os.name!='nt':
        return {'status':'unavailable','pid':process.pid,'reason':'windows_counter_unavailable'}
    import ctypes as t
    from ctypes import wintypes as w
    class Counters(t.Structure):
        _fields_=[('cb',w.DWORD),('PageFaultCount',w.DWORD)]+[(k,t.c_size_t) for k in
                  ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage',
                   'QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage','PrivateUsage')]
    c=Counters()
    c.cb=t.sizeof(c)
    if not t.windll.psapi.GetProcessMemoryInfo(w.HANDLE(int(process._handle)),t.byref(c),c.cb):
        return {'status':'unavailable','pid':process.pid,'reason':'counter_closed_or_unsupported'}
    return {'status':'measured','pid':process.pid,'peak_working_set_bytes':c.PeakWorkingSetSize,
            'private_bytes':c.PrivateUsage,'scope':'GetProcessMemoryInfo_on_owned_handle'}


class Client:
    def __init__(self,driver,kind,port,trace):
        self.driver=driver
        self.kind=kind
        self.folder=driver.folder/kind
        self.folder.mkdir(exist_ok=False)
        cfg=self.folder/'config.json'
        save(cfg,{'schema_version':'1.0','enabled':True,'project_root':str(driver.site),'state_file':'state.json',
                  'audit_file':'audit.jsonl','request_budget_s':30,
                  'blender':{'host':'127.0.0.1','port':port,'timeout_s':20}})
        if trace:
            profile=driver.folder/'private_returns'
            profile.mkdir(exist_ok=False)
            argv=[sys.executable,'-IB','-X','utf8',str(HERE/'private_producer_trace.py'),str(driver.site),str(profile)]
        else:
            # Explicit isolated sys.path only locates the already-installed
            # wheel. No service function, host or tool parameter is patched.
            launch='import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module("human_eye_plugin.production_server",run_name="__main__")'
            argv=[sys.executable,'-IB','-X','utf8','-c',launch,str(driver.site)]
        argv.extend(('--config',str(cfg)))
        self.begin=time.perf_counter_ns()
        self.err=(self.folder/'stderr.bin').open('xb')
        self.proc=subprocess.Popen(argv,cwd=self.folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                   stderr=self.err,creationflags=FLAGS)
        self.queue=Queue()
        def read_lines():
            try:
                while raw:=self.proc.stdout.readline(MAX_LINE+1):
                    self.queue.put(raw)
            finally:
                self.queue.put(None)
        self.reader=Thread(target=read_lines,daemon=True)
        self.reader.start()
        self.closed=False
        sha_server=source.pin(driver.site/'human_eye_plugin/production_server.py')
        save(self.folder/'SPAWN.json',{'pid':self.proc.pid,'started_ns':self.begin,'argv':argv,'profile':trace,
             'normal_production_config':pin(cfg),'installed_production_source':sha_server})

    def exchange(self,label,method,params,expected_failure=False,accept_observation_unknown=False):
        d=self.driver
        number=len(d.events)+1
        loc=d.folder/'wire'/f'{number:03d}'
        loc.mkdir(exist_ok=False)
        tx=encode({'jsonrpc':'2.0','id':number,'method':method,'params':params})
        (loc/'TX.bin').write_bytes(tx)
        t=time.perf_counter_ns()
        self.proc.stdin.write(tx)
        self.proc.stdin.flush()
        remaining=min(45,(d.end-t)/1e9)
        need(remaining>0,'overall_slot_window_expired')
        try:
            payload=self.queue.get(timeout=remaining)
        except Empty as err:
            raise TimeoutError('public_tool_timeout/'+label) from err
        done=time.perf_counter_ns()
        need(type(payload) is bytes and len(payload)<=MAX_LINE and payload.endswith(b'\n'),'incomplete_public_line/'+label)
        (loc/'RX.bin').write_bytes(payload)
        reply=json.loads(payload)
        need(reply.get('id')==number and reply.get('jsonrpc')=='2.0','mismatched_public_reply')
        result=reply.get('result',{})
        blocks=result.get('content',[])
        text=next((k['text'] for k in blocks if k.get('type')=='text'),None)
        body=json.loads(text) if text is not None else None
        rejected='error' in reply or result.get('isError') is True
        # A valid observation may return the typed safe unknown/unavailable.
        unknown=type(body) is dict and any(body.get(k) in ('unknown','unavailable','rejected')
                                          for k in ('status','observation_status'))
        record={'id':number,'label':label,'run':self.kind,'scope':d.scope,'method':method,'started_ns':t,
                'closed_ns':done,'tx':pin(loc/'TX.bin'),'rx':pin(loc/'RX.bin'),'rejected':rejected,
                'body_unknown':unknown,'image_blocks':sum(row.get('type')=='image' for row in blocks)}
        save(loc/'RECEIPT.json',record)
        d.events.append(record)
        if expected_failure:
            need(rejected or accept_observation_unknown and unknown and record['image_blocks']==0,'expected_rejection_not_delivered/'+label)
        else:
            need(not rejected,'public_tool_rejected/'+label)
        return body,blocks,record,result

    def call(self,label,arguments,**policy):
        return self.exchange(label,'tools/call',{'name':TOOL,'arguments':arguments},**policy)

    def initialize(self):
        _,_,_,handshake=self.exchange(self.kind+'_INITIALIZE','initialize',
             {'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'active-observation-rotated-focus-recovery','version':'1'}})
        runtime=handshake['_meta']['human_eye']
        need(runtime['source_sha256']==self.driver.custody['source_sha256'],'handshake_wrong_wheel_source')
        _,_,_,catalog=self.exchange(self.kind+'_TOOLS_LIST','tools/list',{})
        need(sum(row.get('name')==TOOL for row in catalog['tools'])==1,'public_observation_tool_missing_or_duplicated')
        self.tool_names=[item['name'] for item in catalog['tools']]
        save(self.folder/'STARTUP_IDENTITY.json',{'runtime':runtime,'tools':self.tool_names})

    def close(self):
        if self.closed:
            return
        self.closed=True
        began=time.perf_counter_ns()
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=4)
        self.reader.join(timeout=5)
        trailing=[]
        while not self.queue.empty():
            row=self.queue.get_nowait()
            if row is not None:
                trailing.append(row)
        with (self.folder/'TRAILING_STDOUT.bin').open('xb') as fh:
            fh.write(b''.join(trailing))
        self.proc.stdout.close()
        self.err.close()
        self.close_receipt={'pid':self.proc.pid,'closed_from_public_eof':True,'process_exit':self.proc.returncode,
             'trailing_bytes':sum(map(len,trailing)),'close_started_ns':began,'closed_ns':time.perf_counter_ns(),
             'peak':process_peak(self.proc)}
        save(self.folder/'CLOSED.json',self.close_receipt)
        need(self.proc.returncode==0 and not trailing,'production_cli_shutdown_error')


def detail(query,images=True):
    return {'query':query,'include_image':images,'response_detail':'full'}


def focus(selector,rule,images=True):
    return detail({'mode':'active_observation','objects':[selector],'focus':rule},images)


class Driver:
    def __init__(self,root,arm,stage,base):
        self.root,self.arm,self.stage=root,arm,stage
        self.inst,self.custody,self.site=installation(root,arm)
        self.asset_pin,self.asset=documented(root)
        self.freeze=study_freeze(root,arm,self.asset_pin,self.inst) if stage=='run' else None
        self.folder=base
        base.mkdir(parents=True,exist_ok=False)
        (base/'wire').mkdir()
        self.events=[]
        self.discovery=[]
        self.reopens=[]
        self.clients=[]
        self.scope='RAIL'
        self.controls=[]
        self.host=None
        self.end=time.perf_counter_ns()+WINDOW_NS
        save(base/'REGISTERED.json',{'arm':arm,'stage':stage,'fixture':self.asset_pin,'freeze':self.freeze,
                   'installation':self.inst,'models':0,'public_business':list(NORMAL_ORDER+TASK_ORDER)})

    def host_control(self,operation,scope=None):
        index=len(self.controls)+1
        directory=self.folder/'control'
        request=directory/f'{index:03d}_TX.json'
        staging=directory/f'{index:03d}_TEMP.json'
        save(staging,{'operation':operation,'scope':scope})
        staging.replace(request)
        rx=wait_file(directory/f'{index:03d}_RX.json',self.host,self.end)
        need(rx['operation']==operation and rx['before']==self.scope
             and rx['after']==(scope or self.scope),'unexpected_scope_transition')
        self.scope=rx['after']
        self.controls.append(rx)

    def start_blender(self):
        path=self.folder/'input.blend'
        rail_file=self.folder/'ordinary_rail.blend'
        live=self.stage=='run'
        if live:
            for native,copy in ((self.asset['asset'],path),(self.asset['ordinary_rail_asset'],rail_file)):
                shutil.copyfile(native['path'],copy)
                copy.chmod(0o444)
                need(pin(copy)['sha256']==native['sha256'],'native_readonly_copy_differs')
        spec=self.folder/'HOST_SPEC.json'
        save(spec,{'asset':self.asset['asset'],'rail_asset':self.asset['ordinary_rail_asset'],'installation':self.inst,
             'scope_file':self.asset['scopes'],'stock_file':self.asset['stock'],'host_budget_ns':WINDOW_NS})
        Blender=verified(self.custody['blender'])
        argv=[str(Blender),'--background','--factory-startup','--disable-autoexec',str(rail_file),
              '--python-exit-code','1','--python',str(HERE/'owned_blender_peer.py'),'--',str(self.folder),str(spec)]
        if not live:
            argv=[sys.executable,'-IB','-X','utf8',str(HERE/'replay_peer.py'),str(self.folder),str(spec)]
        stream=(self.folder/('BLENDER_LOG.bin' if live else 'REPLAY_LOG.bin')).open('xb')
        self.blender_log=stream
        self.host=subprocess.Popen(argv,cwd=self.folder,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,
                                   creationflags=FLAGS)
        save(self.folder/('BLENDER_SPAWN.json' if live else 'REPLAY_SPAWN.json'),
             {'pid':self.host.pid,'argv':argv,'started_ns':time.perf_counter_ns()})
        ready=wait_file(self.folder/'HOST_READY.json',self.host,min(self.end,time.perf_counter_ns()+45_000_000_000))
        need((ready['pid']==self.host.pid if live else ready['read_only_replay'] is True)
             and ready['initial_scope']=='RAIL' and ready['asset']['sha256']==self.asset['asset']['sha256']
             and ready['rail_asset']['sha256']==self.asset['ordinary_rail_asset']['sha256'],
             'cold_native_ready_identity')
        self.port=ready['port']

    def open_client(self,kind,trace):
        current=Client(self,kind,self.port,trace)
        self.clients.append(current)
        current.initialize()
        return current

    def open_original(self,label,mcp_result):
        body,blocks,record,_=mcp_result
        images=[base64.b64decode(x['data'],validate=True) for x in blocks if x['type']=='image']
        if not images:
            need(not body.get('frames'),'missing_public_image_block/'+label)
            return
        frames=body['frames']
        need(len(frames)==len(images)<=2,'public_image_cardinality/'+label)
        sample=body.get('facts',{}).get('focus',{}).get('sample',{})
        for frame,image in zip(frames,images,strict=True):
            file=Path(frame['image_path']).resolve(strict=True)
            used=sample.get('frame_identity')==frame['frame_identity']
            need(file.is_relative_to(self.folder.resolve()) and pin(file)['sha256']==frame['image_sha256']
                 and file.read_bytes()==image and (not used or frame['image_ref']==sample['image_ref']),
                 'public_original_path_ref_block_mismatch/'+label)
            self.reopens.append({'label':label,'public_rpc_id':record['id'],'image_ref':frame['image_ref'],
                'frame_identity':frame['frame_identity'],'view_name':frame['view_name'],
                'target_pixels':sample.get('selected_surface_pixels') if used else None,'png':pin(file),
                'native_mcp_content_sha256':sha256(image).hexdigest(),'reopened_ns':time.perf_counter_ns(),
                'method':'direct_same_host_file_from_public_full_image_path'})

    def itinerary(self,mcp):
        input_args=read(self.asset['requests']['path'])['arguments']
        natural=input_args['RAIL_NATURAL']
        observation=mcp.call('RAIL_NATURAL',natural)
        self.open_original('RAIL_NATURAL',observation)
        need(observation[0]['status']=='complete' and observation[2]['image_blocks']==1 and
             observation[0]['work']['raster_completed']==1,'ordinary_natural_first_view')
        if self.stage=='run':
            stock_path=self.folder/'initial_capture.json'
        else:
            idx=read(self.asset['stock']['path'])['scenarios']
            stock_path=verified(idx['RAIL']['raw'])
        objs={o['name']:o['object_id'] for o in read(stock_path)['meshes']}
        selector,ref={'id':objs['M21']},{'id':objs['M13']}
        explicit=focus(selector,{'task_region':{'reference':ref,'relation':'nearest_surface'}})
        directed=mcp.call('RAIL_EXPLICIT',explicit)
        self.open_original('RAIL_EXPLICIT',directed)
        need(directed[0]['status']=='complete' and directed[2]['image_blocks']==1,'ordinary_explicit_not_available')
        self.discovery.append({'scenario':'RAIL','public_rpc_id':directed[2]['id'],'explicit_current_stock_capture':pin(stock_path),
            'ordinary_target':selector,'ordinary_reference':ref,'natural_was_submitted_first_without_role_ids':True})
        warm=mcp.call('RAIL_WARM',natural)
        self.open_original('RAIL_WARM',warm)
        need(warm[0]['work']['raster_completed']==0 and warm[2]['image_blocks']==1 and
             len({row['png']['sha256'] for row in self.reopens[:3]})==1,'ordinary_warm_image_or_work_changed')
        off=mcp.call('RAIL_NO_IMAGE',dict(natural,include_image=False))
        need(off[0]['status']=='predicted' and off[0]['facts']['task_focus']['status']=='resolved'
             and off[0]['work']['raster_completed']==0 and
             off[2]['image_blocks']==0,'ordinary_no_image_changed')
        need(input_args['h13']==input_args['h14'],'published_h13_h14_tasks_differ')
        for scope in TASK_ORDER:
            args=input_args[scope]
            need(set(args)=={'query','task_instruction','include_image','response_detail'} and
                 args['query']=={'mode':'active_observation'},'task_contains_roles_or_geometry')
            self.host_control('switch',scope)
            result=mcp.call(scope,args)
            self.open_original(scope,result)

    def close_and_verify_images(self):
        for row in self.reopens:
            need(verified(row['png']).is_file(),'closed_original_no_longer_readable')
            row['closed_slot_reopened_ns']=time.perf_counter_ns()
        save(self.folder/'DISCOVERY_BINDINGS.json',self.discovery)
        save(self.folder/'IMAGE_REOPEN.json',self.reopens)

    def execute(self):
        started=time.perf_counter_ns()
        failed=None
        host_close=None
        try:
            self.start_blender()
            profiled=self.open_client('probed',True)
            self.itinerary(profiled)
            profiled.close()
        except BaseException as err:
            failed=type(err).__name__+': '+str(err)
        finally:
            errors=[]
            for mcp in self.clients:
                try:
                    mcp.close()
                except BaseException as err:
                    errors.append(type(err).__name__+': '+str(err))
            if self.host is not None:
                peak=process_peak(self.host)
                try:
                    if self.host.poll() is None:
                        self.host_control('finish','RAIL')
                    self.host.wait(timeout=25)
                    host_close=read(self.folder/'HOST_CLOSED.json')
                    need(host_close['raw_host_geometry_unchanged'] and self.host.returncode==0,'actual_owned_blender_shutdown_failed')
                except BaseException as err:
                    errors.append(type(err).__name__+': '+str(err))
                    if self.host.poll() is None:
                        self.host.kill()
                        self.host.wait(timeout=4)
                finally:
                    self.blender_log.close()
                save(self.folder/'HOST_EXIT.json',{'pid':self.host.pid,'returncode':self.host.returncode,
                    'read_only_close':host_close,'peak_before_close':peak,'peak_after_close':process_peak(self.host)})
            try:
                self.close_and_verify_images()
            except BaseException as err:
                errors.append(type(err).__name__+': '+str(err))
            save(self.folder/'WIRE_INDEX.json',self.events)
            orders=[row['label'] for row in self.events if row['method']=='tools/call']
            passed=failed is None and not errors and orders==list(NORMAL_ORDER+TASK_ORDER)
            save(self.folder/'RESULT.json',{'passed':passed,'failures':([failed] if failed else [])+errors,
                 'actual_business_calls':len(orders),'actual_business_labels':orders,'public_wire_calls':len(self.events),
                 'blender_started':self.stage=='run' and self.host is not None,'replay_only':self.stage=='qualify','model':0,'complete_slot_ns':time.perf_counter_ns()-started,
                 'immutable_original_fixture':pin(self.asset['asset']['path']),
                 'immutable_ordinary_asset':pin(self.asset['ordinary_rail_asset']['path']),'originals_reopened':len(self.reopens)})
            need(passed,'frozen_formal_slot_failed')


def probe(d):
    import socket
    with socket.socket() as dummy:
        dummy.bind(('127.0.0.1',0))
        d.port=dummy.getsockname()[1]
        results=[]
        for kind,trace in (('ordinary',False),('probed',True)):
            mcp=d.open_client(kind,trace)
            try:
                mcp.call('PROBE_INVALID_'+kind,{'query':{'mode':'active_observation','objects':[{'name':'n'}],
                         'focus':{'normal_world':[0,0,0]}},'include_image':False},expected_failure=True)
                mcp.exchange('PROBE_RECOVERY_'+kind,'tools/list',{})
            finally:
                mcp.close()
            results.append({'run':kind,'pass':True,'closure':mcp.close_receipt})
        save(d.folder/'AT_APPOINTMENT.json',{'registered':False,'blender_started':False,'both_live_entries':results,
              'production_error_recovery':True,'fixture':d.asset_pin,'installation':d.inst})
        save(d.folder/'WIRE_INDEX.json',d.events)
    save(d.folder/'RESULT.json',{'passed':True,'blender_started':False,'model':0,'public_exchanges':len(d.events)})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('stage',choices=('probe','qualify','run'))
    p.add_argument('arm',choices=('A','B'))
    p.add_argument('--namespace')
    args=p.parse_args()
    root=args.root.resolve(strict=True)
    need(root.name==BATCH,'wrong_batch_root')
    modes={'run':'recovery/slots','probe':'preflight/recovery/real_entry_probe','qualify':'preflight/recovery/production_replay_qualification'}
    need(args.stage!='run' or args.namespace is None,'formal_slot_namespace_fixed')
    if args.namespace:
        import re
        need(re.fullmatch(r'[A-Za-z0-9_-]+',args.namespace),'invalid_production_namespace')
        modes[args.stage]+=('_'+args.namespace)
    folder=root/modes[args.stage]/args.arm
    d=Driver(root,args.arm,args.stage,folder)
    if args.stage=='probe':
        probe(d)
    else:
        d.execute()

