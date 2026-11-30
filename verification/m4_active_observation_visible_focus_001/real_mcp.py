"""Public MCP plus owned Blender peer qualification for the visible-focus same-asset native fixture."""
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

BATCH='M4-ACTIVE-OBSERVATION-VISIBLE-FOCUS-001'
PRIOR='M4-ACTIVE-OBSERVATION-BOUNDED-SCANLINES-001'
BASELINE='723d71cbd6d7bf3a2fd941268a1dc27eca103805'
BASELINE_CUSTODY='efa52819e88fdb9bc419d8e2f4da1bdc9c2500107109f3ae8133fb4afa6383ba'
ORDER=('RAIL_NATURAL','h13','h13_EXPLICIT','h13_WARM','h13_NO_IMAGE','h14')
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
    f=root/'preflight/fixture'
    path=f/'ASSET_BINDING.json'
    asset=read(path)
    need(asset['passed'] and asset['save_count']==asset['source_authoring_saves']==0
        and asset['rasters']==0 and asset['reopened_source_exact'],'unchanged_prior_reopened_fixture_required')
    need(verified(asset['builder'])==HERE/'bind_fixture.py' and
         verified(asset['builder_dependency'])==HERE/'capture_contract.py','wrong_fixture_binder')
    for value in asset.values():
        if isinstance(value,dict) and 'path' in value:
            verified(value)
    return pin(path),asset


def installation(root,arm):
    path=root.parent/PRIOR/'preflight/INSTALL_CUSTODY.json' if arm=='D' else root/'preflight/INSTALL_CUSTODY.json'
    custody=read(path)
    need(custody['passed'] and len(custody['source_manifest'])==custody['runtime_sources'] and
         sys.flags.isolated and sys.dont_write_bytecode,'wrong_runtime_launch')
    if arm=='D':
        source.pinned(path,BASELINE_CUSTODY)
        need(custody['candidate_commit']==BASELINE,'baseline_commit_changed')
    else:
        build=read(verified(custody['build']))
        need(build['parent_commit']==BASELINE and build['candidate_commit']==custody['candidate_commit'],
             'wrong_E_lineage')
    for key in ('python','wheel','blender','build'):
        verified(custody[key])
    need(Path(custody['python']['path']).resolve()==Path(sys.executable).resolve(),'wrong_D_or_E_python')
    site=Path(custody['installation']['path']).resolve(strict=True)
    for row in custody['source_manifest']:
        source.pinned(site/row['path'],row['sha256'])
    return pin(path),custody,site


def study_freeze(root,arm,asset_pin,installation_pin):
    p=root/'preflight'/('FROZEN_BASELINE.json' if arm=='D' else 'FROZEN_CANDIDATE.json')
    v=read(p)
    need(v['batch']==BATCH,'freeze_batch_mismatch')
    selected=v['baseline_installation' if arm=='D' else 'candidate_installation']
    need(verified(selected)==Path(installation_pin['path']),'freeze_install_changed')
    observed={verified(x) for x in v['inputs']}
    required={HERE/n for n in ('real_mcp.py','owned_blender_peer.py','replay_peer.py',
        'capture_contract.py','private_producer_trace.py','verify_native_peer_bootstrap.py',
        'bind_fixture.py')}
    required.add(Path(asset_pin['path']))
    receipt=read(asset_pin['path'])
    required.update(verified(receipt[k]) for k in
       ('asset','ordinary_rail_asset','stock','requests','scopes','proof','authoring','plan','admission','prior_formal_source','reuse'))
    required.update(verified(v['raw']) for v in read(receipt['stock']['path'])['scenarios'].values())
    reuse=read(receipt['reuse']['path'])
    required.update(verified(reuse[k]) for k in ('prior_binding','previous_real_native_close','previous_ordinary_contract'))
    required.update(verified(row) for row in reuse['retained_previous_scripts'].values())
    tasks=read(receipt['requests']['path'])['actual_previous_ordinary']
    required.update(verified(pin) for case in tasks.values() for pin in case.values())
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
             {'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'active-observation-visible-focus','version':'1'}})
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
                   'installation':self.inst,'models':0,'public_business':list(ORDER)})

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

    def open_public_images(self,label,mcp_result):
        body,blocks,record,_=mcp_result
        images={i:x for i,x in enumerate(blocks) if x['type']=='image'}
        frames=body.get('frames',[])
        locator=body.get('focus_locator')
        need(len(images)==len(frames)+(1 if locator else 0) and len(blocks)==1+len(images)
             and blocks[0]['type']=='text','public_image_cardinality/'+label)
        delivery=body.get('image_delivery',{})
        need(delivery.get('mcp_content_constructed_image_count',0)==len(images) and
             delivery.get('derived_locator_image_count',0)==int(bool(locator)),
             'reported_public_image_blocks_differ/'+label)
        need(len(frames)<=1,'directed_focus_returned_multiple_originals')
        need(set(images)==set(range(1,1+len(images))),'unexpected_native_image_block_order/'+label)
        if not frames:
            return
        frame=frames[0]
        sample=body.get('facts',{}).get('focus',{}).get('sample') or {}

        def record_path(image,listed,idx,image_kind):
            canonical=Path(listed)
            need(canonical.is_absolute(),'public_path_not_absolute/'+label)
            file=canonical.resolve(strict=True)
            need(file.is_relative_to(self.folder.resolve()),'public_path_not_owned_by_slot/'+label)
            block=images[idx]
            need(block['mimeType']=='image/png','unexpected_image_MIME/'+label)
            raw=base64.b64decode(block['data'],validate=True)
            need(raw.startswith(bytes.fromhex('89504e470d0a1a0a')) and raw==canonical.read_bytes()
                 and len(raw)==image['PNG_bytes'] and sha256(raw).hexdigest()==image['image_sha256'],
                 'public_path_image_block_or_digest_mismatch/'+label)
            receipt={'label':label,'kind':image_kind,'public_rpc_id':record['id'],'content_block_index':idx,
                     'mimeType':block['mimeType'],'public_path':listed,'png':pin(file),
                     'native_mcp_content_sha256':sha256(raw).hexdigest(),'reopened_ns':time.perf_counter_ns(),
                     'method':'direct_local_file_from_public_metadata_no_new_tool'}
            self.reopens.append(receipt)
            return receipt

        seen=record_path(frame,frame['image_path'],1,'original')
        used=sample.get('frame_identity')==frame['frame_identity']
        need(not used or sample['image_ref']==frame['image_ref'],'sample_ref_not_original/'+label)
        seen.update(image_ref=frame['image_ref'],frame_identity=frame['frame_identity'],
                    view_name=frame['view_name'],target_pixels=sample.get('selected_surface_pixels') if used else None)
        if not locator:
            return
        need(self.arm=='E' and locator['schema']=='active-observation-focus-locator-v1'
             and locator['scope']=='one_visible_current_evaluated_source_triangle'
             and locator['label'] and Path(locator['original_image_path']).as_posix()==Path(frame['image_path']).as_posix()
             and locator['original_content_block_index']==1 and locator['native_content_block_index']==2
             and locator['source_frame_identity']==frame['frame_identity']
             and locator['source_image_ref']==frame['image_ref']
             and locator['source_image_sha256']==frame['image_sha256']
             and locator['locator_identity']!=frame['frame_identity']
             and locator['image_sha256']!=frame['image_sha256'] and locator['image_path']!=frame['image_path']
             and locator['visible_source_pixels']>=16
             and locator['visible_source_pixels']==sample.get('primary_surface_pixels'),'locator_not_bound_to_exact_visible_original/'+label)
        auxiliary=record_path(locator,locator['image_path'],2,'locator')
        need(Path(auxiliary['public_path']).parent==Path(seen['public_path']).parent,
             'locator_not_adjacent_to_its_original/'+label)
        auxiliary.update(source_frame_identity=locator['source_frame_identity'],locator_identity=locator['locator_identity'],
                         source_image_ref=locator['source_image_ref'],target_pixels=locator['visible_source_pixels'],
                         source_triangle_index=locator['source_triangle_index'],locator_binding=locator)

    def itinerary(self,mcp):
        manifest=read(self.asset['requests']['path'])
        args=manifest['arguments']
        for label in ('RAIL_NATURAL','h13','h14'):
            need(set(args[label])=={'query','task_instruction'} and args[label]['query']=={'mode':'active_observation'},
                 'ordinary_request_contains_nonpublic_details/'+label)
        need(args['h13']==args['h14'],'matched_h13_h14_requests_differ')
        rail=mcp.call('RAIL_NATURAL',args['RAIL_NATURAL'])
        need(rail[0]['status']=='complete','rail_original_ordinary_not_complete')
        self.open_public_images('RAIL_NATURAL',rail)
        for label in ('h13','h14'):
            historical=manifest['actual_previous_ordinary'][label]
            old=read(verified(historical['TX.bin']))
            need(old['params']['arguments']==args[label],'ordinary_task_no_longer_exact/'+label)
        self.host_control('switch','h13')
        current=mcp.call('h13',args['h13'])
        self.open_public_images('h13',current)
        source_path=(verified(self.controls[-1]['after_capture']) if self.stage=='run' else
                    verified(read(self.asset['stock']['path'])['scenarios']['h13']['raw']))
        by_name={m['name']:m for m in read(source_path)['meshes']}
        role=manifest['explicit_h13_current_roles']
        selectors={k:{'id':by_name[v['stock_name']]['object_id']} for k,v in role.items()}
        need(all(selectors[k]['id']==role[k]['host_id'] for k in selectors),'wrong_current_h13_explicit_roles')
        explicit={'query':{'mode':'active_observation','objects':[selectors['target']],
                  'focus':{'task_region':{'reference':selectors['reference'],'relation':'nearest_surface'}}}}
        directed=mcp.call('h13_EXPLICIT',explicit)
        self.open_public_images('h13_EXPLICIT',directed)
        self.discovery.append({'scenario':'h13','public_rpc_id':directed[2]['id'],'explicit_current_stock_capture':pin(source_path),
              'ordinary_target':selectors['target'],'ordinary_reference':selectors['reference'],
              'natural_was_submitted_first_without_role_ids':True})
        warm=mcp.call('h13_WARM',args['h13'])
        self.open_public_images('h13_WARM',warm)
        off=mcp.call('h13_NO_IMAGE',dict(args['h13'],include_image=False))
        need(off[0]['status']=='predicted' and off[2]['image_blocks']==0 and not off[0].get('focus_locator'),
             'no_image_control_wrong_disposition')
        self.host_control('switch','h14')
        closed=mcp.call('h14',args['h14'])
        self.open_public_images('h14',closed)

    def close_and_verify_images(self):
        for row in self.reopens:
            path=Path(row['public_path'])
            need(path.is_absolute() and pin(path)==row['png'],'closed_original_address_changed')
            row['closed_slot_reopened_ns']=time.perf_counter_ns()
        save(self.folder/'DISCOVERY_BINDINGS.json',self.discovery)
        save(self.folder/'IMAGE_REOPEN.json',self.reopens)

    def verify_profile(self):
        trace=read(self.folder/'private_returns/PROFILE_CLOSE.json')
        need(not trace['failures'],'private_producer_capture_failed')
        by_label={row['id']:row['label'] for row in self.events if row['method']=='tools/call'}
        phased={}
        for event in trace['events']:
            label=by_label[event['request_id']]
            private=Path(event['private_file']).resolve(strict=True)
            need(pin(private)['sha256']==event['private_sha256'],'private_producer_file_changed')
            raw=read(private)
            phase=raw['work']
            phase_assert={'raster_completed':phase['raster_completed'],'capture_calls':phase.get('capture_calls'),
                          'locator':raw.get('focus_locator'),'private_producer':pin(private)}
            if label in ('h13_WARM','h13_NO_IMAGE'):
                need(phase['raster_completed']==0,'warm_or_noimage_raster_added/'+label)
            opened=[row for row in self.reopens if row['label']==label and row['kind']=='locator']
            if opened:
                loc=opened[0]['locator_binding']
                public_extras={'original_content_block_index','native_content_block_index','original_image_path'}
                declared={k:v for k,v in loc.items() if k not in public_extras}
                bound={k:v for k,v in raw.get('focus_locator',{}).items() if not k.startswith('_')}
                need(len(opened)==1 and set(declared)==set(bound) and
                     Path(declared.pop('image_path')).as_posix()==Path(bound.pop('image_path')).as_posix()
                     and declared==bound,'public_locator_differs_from_actual_private_producer/'+label)
                frame,=raw['frames']
                need(loc['source_arrays_sha256']==frame['arrays_sha256'] and
                     loc['source_owner_mapping_identity']==frame['owner_mapping_identity'] and
                     loc['source_host_binding_sha256']==frame['host_binding_sha256'],
                     'locator_binding_differs_from_actual_source_arrays/'+label)
            phased[label]=phase_assert
        need(set(phased)==set(ORDER),'ordinary_itinerary_private_profile_incomplete')
        originals={row['label']:row for row in self.reopens if row['kind']=='original'}
        need(originals['h13']['png']['sha256']==originals['h14']['png']['sha256'] and
             originals['h13']['frame_identity']!=originals['h14']['frame_identity'],
             'same_original_bytes_did_not_preserve_distinct_open_and_closed_frames')
        needs_locator={'h13','h13_EXPLICIT','h13_WARM'} if self.arm=='E' else set()
        need({row['label'] for row in self.reopens if row['kind']=='locator'}==needs_locator,
             'locator_expected_public_coverage_not_met')
        save(self.folder/'ITINERARY_WORK.json',phased)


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
                if failed is None and not errors:
                    self.verify_profile()
            except BaseException as err:
                errors.append(type(err).__name__+': '+str(err))
            save(self.folder/'WIRE_INDEX.json',self.events)
            orders=[row['label'] for row in self.events if row['method']=='tools/call']
            passed=failed is None and not errors and orders==list(ORDER)
            save(self.folder/'RESULT.json',{'passed':passed,'failures':([failed] if failed else [])+errors,
                 'actual_business_calls':len(orders),'actual_business_labels':orders,'public_wire_calls':len(self.events),
                 'blender_started':self.stage=='run' and self.host is not None,'replay_only':self.stage=='qualify','model':0,'complete_slot_ns':time.perf_counter_ns()-started,
                 'immutable_original_fixture':pin(self.asset['asset']['path']),
                 'immutable_ordinary_asset':pin(self.asset['ordinary_rail_asset']['path']),'originals_reopened':sum(x['kind']=='original' for x in self.reopens),
                 'locators_reopened':sum(x['kind']=='locator' for x in self.reopens),
                 'file_reopens':len(self.reopens)})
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
    p.add_argument('arm',choices=('D','E'))
    p.add_argument('--namespace')
    args=p.parse_args()
    root=args.root.resolve(strict=True)
    need(root.name==BATCH,'wrong_batch_root')
    modes={'run':'slots','probe':'preflight/real_entry_probe','qualify':'preflight/production_replay_qualification'}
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

