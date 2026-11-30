"""Registered isolated desktop CLI over one owned, stock Blender peer per arm."""
import argparse
import base64
from hashlib import sha256
import json
import os
import socket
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

BATCH='M4-ACTIVE-OBSERVATION-DESKTOP-INTEGRATION-001'
ORDER=('DIRECTORY','PAIR_NAMED','PAIR_ID_NO_MM','NEAREST_BAD_SELECTOR','NEAREST_NAME','NEAREST_ID',
       'RAIL_NATURAL','h13','h13_EXPLICIT','h13_WARM','h13_NO_IMAGE','h13_DIRECTORY',
       'h13_SOURCE_FALLBACK','h13_REGION_REF','h14','DEDICATED_REJECT_ORDINARY')
STANDARD_NAMES={'human_eye_scene_observe','human_eye_transform','human_eye_connection_status',
                'human_eye_clearance_segment','human_eye_arm_twist_observe','human_eye_surface_nearest'}
DEDICATED_NAMES={'human_eye_spatial_relations','human_eye_surface_nearest'}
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
    path=root/'preflight/fixture/ASSET_BINDING.json'
    asset=read(path)
    need(asset['passed'] and asset['save_count']==asset['source_authoring_saves']==asset['rasters']==0
         and asset['reopened_source_exact'],'unchanged_prior_reopened_fixture_required')
    for value in asset.values():
        if isinstance(value,dict) and 'path' in value:
            verified(value)
    for value in asset['raw_captures'].values():
        verified(value)
    return pin(path),asset


def installation(root,arm):
    path=root/f'preflight/DESKTOP_NATIVE_{arm}.json'
    custody=read(path)
    need(custody['passed'] and custody['arm']==arm and
         len(custody['source_manifest'])==custody['runtime_sources'] and
         sys.flags.isolated and sys.dont_write_bytecode,'wrong_runtime_launch')
    for name in ('blender','official_resolver','launcher','dependency_python'):
        verified(custody[name])
    site=Path(custody['installation']['path']).resolve(strict=True)
    for row in custody['source_manifest']:
        source.pinned(site/row['path'],row['sha256'])
    return pin(path),custody,site


def study_freeze(root,arm,asset_pin,installation_pin,expected):
    p=root/'preflight'/('FROZEN_BASELINE.json' if arm=='A' else 'FROZEN_CANDIDATE.json')
    source.pinned(p,expected)
    v=read(p)
    need(v['batch']==BATCH,'freeze_batch_mismatch')
    selected=v['baseline_installation' if arm=='A' else 'candidate_installation']
    need(verified(selected)==Path(installation_pin['path']),'freeze_install_changed')
    observed={verified(x) for x in v['inputs']}
    required={HERE/n for n in ('real_mcp.py','owned_blender_peer.py','replay_peer.py','capture_contract.py')}
    required.update((Path(asset_pin['path']), root/'preflight/desktop_registration.py'))
    receipt=read(asset_pin['path'])
    required.update(verified(item) for item in receipt.values() if isinstance(item,dict) and 'path' in item)
    required.update(verified(item) for item in receipt['raw_captures'].values())
    for stage in ('real_entry_probe','native_peer_bootstrap','production_replay_qualification_revision'):
        gate=root/'preflight'/stage/arm/'RESULT.json'
        need(read(gate)['passed'] is True,'missing_critical_actual_entry_gate/'+stage)
        required.add(gate)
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
    def __init__(self,driver,kind,port,dedicated):
        self.driver,self.kind,self.dedicated=driver,kind,dedicated
        self.folder=driver.folder/kind
        self.folder.mkdir(exist_ok=False)
        self.registration=driver.registration.seed(self.folder,driver.arm,port,timeout_s=20)
        self.audit=Path(self.registration['audit_file'])
        self.state=Path(self.registration['state_file'])
        argv=list(self.registration['argv'])
        if dedicated:
            argv.append('--spatial-task-only')
        need(Path(self.registration['site'])==driver.site and
             self.registration['launcher_sha256']==driver.custody['launcher']['sha256'],
             'registered_launcher_or_installed_site_changed')
        self.output_files={}
        self.begin=time.perf_counter_ns()
        self.err=(self.folder/'stderr.bin').open('xb')
        self.proc=subprocess.Popen(argv,cwd=self.registration['cwd'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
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
        self.eof=False
        sha_server=pin(driver.site/'human_eye_plugin/production_server.py')
        save(self.folder/'SPAWN.json',{'pid':self.proc.pid,'started_ns':self.begin,'argv':argv,
             'profile':False,'standard_registration_exact':not dedicated,
             'registered_connector':pin(self.registration['config']),'registered_mcp_config':pin(self.registration['mcp_config']),
             'registered_runtime':self.registration,'installed_production_source':sha_server})

    def new_outputs(self):
        additions=[]
        for suffix in ('.active_observation','.source_region'):
            directory=self.state.with_name(self.state.name+suffix)
            if not directory.is_dir():
                continue
            for path in sorted(directory.rglob('*')):
                if path.suffix.lower() not in ('.png','.npz') or not path.is_file():
                    continue
                if path not in self.output_files:
                    item=pin(path)
                    self.output_files[path]=item
                    additions.append(item)
        return additions

    def exchange(self,label,method,params,expected_failure=False,accept_observation_unknown=False,accept_rejected=False):
        d=self.driver
        number=len(d.events)+1
        loc=d.folder/'wire'/f'{number:03d}'
        loc.mkdir(exist_ok=False)
        tx=encode({'jsonrpc':'2.0','id':number,'method':method,'params':params})
        (loc/'TX.bin').write_bytes(tx)
        audit_before=self.audit.stat().st_size if self.audit.is_file() else 0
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
        record.update(new_files=self.new_outputs() if method=='tools/call' else [],
                      audit_size_before=audit_before,audit_size_after=self.audit.stat().st_size if self.audit.is_file() else 0,
                      trace_id=body.get('trace_id') if isinstance(body,dict) else None)
        save(loc/'RECEIPT.json',record)
        d.events.append(record)
        if expected_failure:
            need(rejected or accept_observation_unknown and unknown and record['image_blocks']==0,'expected_rejection_not_delivered/'+label)
        elif not accept_rejected:
            need(not rejected,'public_tool_rejected/'+label)
        return body,blocks,record,result

    def call(self,label,arguments,tool=TOOL,**policy):
        return self.exchange(label,'tools/call',{'name':tool,'arguments':arguments},**policy)

    def initialize(self):
        _,_,_,handshake=self.exchange(self.kind+'_INITIALIZE','initialize',
             {'protocolVersion':'2025-03-26','capabilities':{},
              'clientInfo':{'name':'active-observation-desktop-integration','version':'1'}})
        runtime=handshake['_meta']['human_eye']
        need(runtime['source_sha256']==self.driver.custody['source_sha256'],'handshake_wrong_installed_source')
        initialized=encode({'jsonrpc':'2.0','method':'notifications/initialized'})
        (self.folder/'INITIALIZED_TX.bin').write_bytes(initialized)
        self.proc.stdin.write(initialized)
        self.proc.stdin.flush()
        _,_,_,catalog=self.exchange(self.kind+'_TOOLS_LIST','tools/list',{})
        self.tool_names=[item['name'] for item in catalog['tools']]
        expected=DEDICATED_NAMES if self.dedicated else STANDARD_NAMES
        need(len(self.tool_names)==len(expected) and set(self.tool_names)==expected,'registered_tool_catalog_changed')
        save(self.folder/'STARTUP_IDENTITY.json',{'runtime':runtime,'tools':self.tool_names,'catalog':catalog})

    def close(self):
        if self.closed:
            return
        self.closed=True
        began=time.perf_counter_ns()
        self.proc.stdin.close()
        forced=False
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            forced=True
            self.proc.kill()
            self.proc.wait(timeout=4)
        self.reader.join(timeout=5)
        trailing=[]
        while not self.queue.empty():
            row=self.queue.get_nowait()
            if row is None:
                self.eof=True
            else:
                trailing.append(row)
        with (self.folder/'TRAILING_STDOUT.bin').open('xb') as fh:
            fh.write(b''.join(trailing))
        self.proc.stdout.close()
        self.err.close()
        self.close_receipt={'pid':self.proc.pid,'closed_from_public_eof':self.eof and not forced,'process_exit':self.proc.returncode,
             'trailing_bytes':sum(map(len,trailing)),'close_started_ns':began,'closed_ns':time.perf_counter_ns(),
             'peak':process_peak(self.proc)}
        save(self.folder/'CLOSED.json',self.close_receipt)
        need(self.proc.returncode==0 and self.eof and not forced and not trailing,'production_cli_shutdown_error')


def detail(query,images=True):
    return {'query':query,'include_image':images,'response_detail':'full'}


def focus(selector,rule,images=True):
    return detail({'mode':'active_observation','objects':[selector],'focus':rule},images)


class Driver:
    def __init__(self,root,arm,stage,base,expected):
        self.root,self.arm,self.stage=root,arm,stage
        self.inst,self.custody,self.site=installation(root,arm)
        self.asset_pin,self.asset=documented(root)
        self.freeze=study_freeze(root,arm,self.asset_pin,self.inst,expected) if stage=='run' else None
        self.registration=source.import_file('desktop-registration',root/'preflight/desktop_registration.py')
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

    def open_client(self,kind,dedicated=False):
        current=Client(self,kind,self.port,dedicated)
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
        arrays=Path(seen['png']['path']).with_suffix('.npz')
        seen['arrays']=pin(arrays)
        used=sample.get('frame_identity')==frame['frame_identity']
        need(not used or sample['image_ref']==frame['image_ref'],'sample_ref_not_original/'+label)
        seen.update(image_ref=frame['image_ref'],frame_identity=frame['frame_identity'],
                    view_name=frame['view_name'],target_pixels=sample.get('selected_surface_pixels') if used else None)
        if not locator:
            return
        need(self.arm=='B' and locator['schema']=='active-observation-focus-locator-v1'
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
        for label in ('h13','h14'):
            historical=manifest['actual_previous_ordinary'][label]
            old=read(verified(historical['TX.bin']))
            need(old['params']['arguments']==args[label],'ordinary_task_no_longer_exact/'+label)

        def directory(label):
            body,_,record,_=mcp.call(label,detail({'mode':'directory'},False))
            need(body.get('status')=='complete' and body.get('result_kind')=='scene_directory',
                 'ordinary_directory_not_current/'+label)
            objects=body['objects']
            by_name={row['name']:row for row in objects}
            need(len(by_name)==len(objects),'ambiguous_directory_names/'+label)
            return by_name,record

        bound,directory_call=directory('DIRECTORY')
        names=['M21','M13']
        ids=[bound[name]['object_id'] for name in names]
        self.discovery.append({'scenario':'RAIL','public_directory_rpc_id':directory_call['id'],
                               'selectors':[{'name':name,'id':identifier} for name,identifier in zip(names,ids,strict=True)]})
        for label,key,values in (('PAIR_NAMED','name',names),('PAIR_ID_NO_MM','id',ids)):
            pair,_,_,_=mcp.call(label,detail({'mode':'task','objects':[{key:v} for v in values],
                                             'requested_facts':['surface_proximity']},False))
            fact=pair['facts']['surface_proximity']['value']
            need(fact['distance_m']==.5 and (fact.get('distance_mm')==500 if key=='name' else 'distance_mm' not in fact),
                 'ordinary_exact_pair_or_mm_display/'+label)
        nearest='human_eye_surface_nearest'
        mcp.call('NEAREST_BAD_SELECTOR',{'target':{'name':names[0],'id':ids[0]}},nearest,expected_failure=True)
        for label,selector in (('NEAREST_NAME',{'name':names[0]}),('NEAREST_ID',{'id':ids[0]})):
            reply=mcp.call(label,{'target':selector},nearest,accept_rejected=self.stage!='run')
            if self.stage=='run':
                closest=reply[0]
                measured=closest.get('nearest_objects') or closest.get('best_known_objects') or []
                need(closest.get('status') in ('complete','partial') and closest['focal']['name']==names[0]
                     and closest['focal']['id']==ids[0] and measured and measured[0]['name']==names[1]
                     and (closest.get('distance_m') if closest['status']=='complete' else closest.get('best_known_distance_m'))==.5,
                     'nearest_real_result_or_coverage_changed/'+label)
                need(closest['status']!='partial' or bool(closest.get('unresolved')),
                     'nearest_partial_missing_reason/'+label)
        rail=mcp.call('RAIL_NATURAL',args['RAIL_NATURAL'],accept_rejected=self.arm=='A')
        if not rail[2]['rejected']:
            self.open_public_images('RAIL_NATURAL',rail)
        self.host_control('switch','h13')
        current=mcp.call('h13',args['h13'],accept_rejected=self.arm=='A')
        if not current[2]['rejected']:
            self.open_public_images('h13',current)
        role=manifest['explicit_h13_current_roles']
        selectors={k:{'id':v['host_id']} for k,v in role.items()}
        explicit={'query':{'mode':'active_observation','objects':[selectors['target']],
                  'focus':{'task_region':{'reference':selectors['reference'],'relation':'nearest_surface'}}}}
        directed=mcp.call('h13_EXPLICIT',explicit,accept_rejected=self.arm=='A')
        if not directed[2]['rejected']:
            self.open_public_images('h13_EXPLICIT',directed)
        warm=mcp.call('h13_WARM',args['h13'],accept_rejected=self.arm=='A')
        if not warm[2]['rejected']:
            self.open_public_images('h13_WARM',warm)
        need(not warm[2]['new_files'],'warm_added_files')
        off=mcp.call('h13_NO_IMAGE',dict(args['h13'],include_image=False),accept_rejected=self.arm=='A')
        need(off[2]['image_blocks']==0 and not off[2]['new_files'] and not (off[0] or {}).get('focus_locator'),
             'no_image_control_wrong_disposition')
        if self.arm=='B':
            need(off[0]['status']=='predicted','integrated_no_image_must_be_predicted')
        scoped,regional_directory=directory('h13_DIRECTORY')
        for key,value in role.items():
            need(scoped[value['stock_name']]['object_id']==selectors[key]['id'],'wrong_current_h13_explicit_roles')
        self.discovery.append({'scenario':'h13','public_directory_rpc_id':regional_directory['id'],
              'explicit_target':selectors['target'],'explicit_reference':selectors['reference'],
              'natural_submitted_first_without_role_ids':True})
        regional={'mode':'source_region','region':{'object':selectors['target'],'source_triangle_indices':[0]},
                  'reference':selectors['reference'],'requested_facts':['surface_proximity']}
        selected=mcp.call('h13_SOURCE_FALLBACK',detail(regional,False))[0]
        reference=selected.get('region_ref') or selected.get('task_result',{}).get('region_ref')
        need(isinstance(reference,dict) and reference['host_id']==selectors['target']['id'] and
             reference['source_triangle_indices']==[0],'manual_current_region_reference_missing')
        alternatives={k:v for k,v in regional.items() if k!='region'}
        checked=mcp.call('h13_REGION_REF',detail(dict(alternatives,region_ref=reference),False))[0]
        need(checked.get('status')==selected.get('status') and checked.get('task_result') is not None,
             'same_scope_region_ref_could_not_be_reconsidered')

        self.host_control('switch','h14')
        closed=mcp.call('h14',args['h14'],accept_rejected=self.arm=='A')
        if not closed[2]['rejected']:
            self.open_public_images('h14',closed)
        if self.arm=='B':
            originals={row['label']:row for row in self.reopens if row['kind']=='original'}
            need(originals['h13']['png']['sha256']==originals['h14']['png']['sha256'] and
                 originals['h13']['frame_identity']!=originals['h14']['frame_identity'],
                 'same_original_bytes_did_not_preserve_distinct_open_and_closed_frames')
            need({row['label'] for row in self.reopens if row['kind']=='locator'}==
                 {'h13','h13_EXPLICIT','h13_WARM'},'locator_expected_public_coverage_not_met')
        mcp.close()
        control=self.open_client('dedicated',True)
        control.call('DEDICATED_REJECT_ORDINARY',args['RAIL_NATURAL'],expected_failure=True)
        control.exchange('DEDICATED_RECOVERY','tools/list',{})
        control.close()

    def close_and_verify_images(self):
        for row in self.reopens:
            path=Path(row['public_path'])
            need(path.is_absolute() and pin(path)==row['png'],'closed_original_address_changed')
            if 'arrays' in row:
                verified(row['arrays'])
            row['closed_slot_reopened_ns']=time.perf_counter_ns()
        inventory={}
        for client in self.clients:
            for item in client.output_files.values():
                verified(item)
            if client.audit.is_file():
                inventory[client.kind]=pin(client.audit)
        save(self.folder/'AUDIT_PINS.json',inventory)
        save(self.folder/'DISCOVERY_BINDINGS.json',self.discovery)
        save(self.folder/'IMAGE_REOPEN.json',self.reopens)


    def execute(self):
        started=time.perf_counter_ns()
        failed=None
        host_close=None
        try:
            self.start_blender()
            self.itinerary(self.open_client('ordinary'))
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
    with socket.socket() as dummy:
        dummy.bind(('127.0.0.1',0))
        d.port=dummy.getsockname()[1]
        results=[]
        for kind,dedicated in (('ordinary',False),('dedicated',True)):
            mcp=d.open_client(kind,dedicated)
            try:
                mcp.call('PROBE_INVALID_'+kind,{'target':{'name':'n','id':'m'}},
                         'human_eye_surface_nearest',expected_failure=True)
                mcp.exchange('PROBE_RECOVERY_'+kind,'tools/list',{})
            finally:
                mcp.close()
            results.append({'run':kind,'pass':True,'closure':mcp.close_receipt})
        save(d.folder/'AT_APPOINTMENT.json',{'registered':True,'blender_started':False,'both_live_entries':results,
              'production_error_recovery':True,'fixture':d.asset_pin,'installation':d.inst})
        save(d.folder/'WIRE_INDEX.json',d.events)
    save(d.folder/'RESULT.json',{'passed':True,'blender_started':False,'model':0,'public_exchanges':len(d.events)})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('stage',choices=('probe','qualify','run'))
    p.add_argument('arm',choices=('A','B'))
    p.add_argument('--namespace')
    p.add_argument('--freeze-sha256')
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
    need(args.stage!='run' or args.freeze_sha256 is not None,'formal_requires_exact_freeze_sha256')
    d=Driver(root,args.arm,args.stage,folder,args.freeze_sha256)
    if args.stage=='probe':
        probe(d)
    else:
        d.execute()

