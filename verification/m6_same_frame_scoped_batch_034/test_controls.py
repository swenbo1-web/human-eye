"""034 offline deterministic product/host controls with immutable receipts.

The exact original BlenderSceneHost runs against explicitly labelled bpy test
doubles. No Blender process, socket or timing matrix is launched here.
"""
from __future__ import annotations
import argparse
import ast
from copy import deepcopy
from datetime import datetime,timezone
from fractions import Fraction as Q
import hashlib
import importlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time
import traceback
from types import ModuleType,SimpleNamespace as NS

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FIXTURE=HERE/'private/controls/fixtures/test_blender_host_contracts.py'
BASE_COMMIT='ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6'

def artifact(path):
    p=Path(path).resolve(strict=True);raw=p.read_bytes()
    return dict(path=str(p),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def save(path,value):
    with Path(path).open('x',encoding='utf8',newline='\n') as out:
        json.dump(value,out,ensure_ascii=False,allow_nan=False,indent=2);out.write('\n')
    return artifact(path)
def prepare_fixture():
    raw=subprocess.check_output(['git','show',BASE_COMMIT+':verification/test_blender_host_contracts.py'],cwd=ROOT)
    if FIXTURE.exists():assert FIXTURE.read_bytes()==raw
    else:
        FIXTURE.parent.mkdir(parents=True,exist_ok=True)
        with FIXTURE.open('xb') as out:out.write(raw)
    return artifact(FIXTURE)

def product(arm):
    repo=HERE/'private/runtime'/arm/'repo';sys.path.insert(0,str(repo))
    alias='_scoped034_'+arm;package=ModuleType(alias);package.__path__=[str(repo/'human_eye_plugin')];sys.modules[alias]=package
    result={name:importlib.import_module(alias+'.'+name) for name in
            ('blender_host','blender_mcp_host','source_region','live_service','live_spatial_mcp','query_policy')}
    if arm=='B':result['scoped_batch']=importlib.import_module(alias+'.scoped_batch')
    result['arm']=arm;result['repo']=repo
    return result

def fixture_classes(p):
    names={'FakeMatrix','FakeRNAWrapper','FakeMesh','FakeObject','matrix','host_fixture'}
    original=ast.parse(FIXTURE.read_bytes())
    selected=ast.Module(body=[node for node in original.body if isinstance(node,(ast.ClassDef,ast.FunctionDef)) and node.name in names],type_ignores=[])
    module=ModuleType('_034_bpy_fixture_'+p['arm']);sys.modules[module.__name__]=module
    module.__dict__.update(NS=NS,BlenderSceneHost=p['blender_host'].BlenderSceneHost)
    exec(compile(selected,str(FIXTURE),'exec'),module.__dict__)
    return module

TARGET_FACES=((0,1,2),(3,4,5))
TARGET_VERTICES=((0.,0.,0.),(0.,1.,0.),(0.,0.,1.),(.1,2.,0.),(.1,3.,0.),(.1,2.,1.))
REF_VERTICES=((.3,-1.,-1.),(.3,4.,-1.),(.3,4.,2.),(.3,-1.,2.))
REF_FACES=((0,1,2),(0,2,3))
BOXES=[dict(min=[0.,0.,0.],max=[0.,1.,1.]),dict(min=[.1,2.,0.],max=[.1,3.,1.])]

def make_host(p,*,target_vertices=TARGET_VERTICES,target_faces=TARGET_FACES,
              reference_vertices=REF_VERTICES,reference_faces=REF_FACES,resident=True):
    f=fixture_classes(p)
    class Object(f.FakeObject):
        def __init__(self,name,uid,vertices,faces,visible):
            super().__init__(name)
            self.session_uid,self.is_evaluated=uid,True
            self.eval_calls=self.mesh_calls=self.triangulations=0
            self.data.name=name+'-mesh';self.data.session_uid=uid+1000;self.data.library=None
            self.data.vertices=[NS(co=tuple(point)) for point in vertices]
            self.data.polygons=[NS(vertices=tuple(face),loop_start=3*i,loop_total=3,material_index=0,use_smooth=False) for i,face in enumerate(faces)]
            self.data.loops=[NS(vertex_index=v) for face in faces for v in face]
            self.data.loop_triangles=[NS(vertices=tuple(face),polygon_index=i) for i,face in enumerate(faces)]
            edges=sorted({tuple(sorted((a,b))) for face in faces for a,b in zip(face,face[1:]+face[:1])})
            self.data.edges=[NS(vertices=e) for e in edges]
            def triangulate():self.triangulations+=1
            self.data.calc_loop_triangles=triangulate
            self.visible=visible;self.hide_viewport=self.hide_render=not visible
            lo=[min(v[k] for v in vertices) for k in range(3)];hi=[max(v[k] for v in vertices) for k in range(3)]
            self.bound_box=[(x,y,z) for x in (lo[0],hi[0]) for y in (lo[1],hi[1]) for z in (lo[2],hi[2])]
        def evaluated_get(self,graph):self.eval_calls+=1;return self
        def to_mesh(self):self.mesh_calls+=1;return super().to_mesh()
        def visible_get(self,*,view_layer):return self.visible
        def hide_get(self,*,view_layer):return not self.visible
    host,_,_,graph=f.host_fixture(1.)
    objects=[Object('Target',101,target_vertices,target_faces,True),Object('Cube',102,reference_vertices,reference_faces,False)]
    host.scene.objects=objects;host.scene.session_uid=77
    host.scene.frame_current=1;host.scene.frame_subframe=0.
    host.bpy.app=NS(driver_namespace={})
    if resident:host.bpy.app.handlers=NS(depsgraph_update_post=[],undo_post=[],redo_post=[],load_post=[],persistent=lambda cb:cb)
    host.view_layer.name='synthetic-view-layer';host.view_layer.objects.active=objects[0]
    host.view_layer.update=lambda:None;host.identity_metadata=True
    p['blender_host']._READONLY_LOADED_HOST_SHA256=artifact(p['blender_host'].__file__)['sha256']
    class Adapter(p['blender_mcp_host'].BlenderMCPHost):
        def __init__(self):
            super().__init__(p['repo'],host='127.0.0.1',port=9,timeout_s=30.)
            self.calls=[];self.packets=[];self.mutate_packet=None
            self._readonly_host_source_sha256=p['blender_host']._READONLY_LOADED_HOST_SHA256
        def _request(self,command,params):
            assert command in ('capture_source_region_pair','capture_source_region_batch'),command
            kind='batch' if command.endswith('_batch') else 'single'
            args=(params['target'],params['reference'],params['world_boxes_m'] if kind=='batch' else params['world_box_m'],
                  params['deadline_ns'],params['max_response_bytes'])
            begun=time.perf_counter_ns()
            entry=dict(kind=kind,target=args[0],reference=args[1],boxes=deepcopy(args[2]),deadline_ns=args[3],max_bytes=args[4],started_ns=begun)
            self.calls.append(entry)
            fn=host.capture_source_region_pair if kind=='single' else host.capture_source_region_batch
            value=fn(*args,**({'known':params['known']} if kind=='single' and 'known' in params else {}));entry['closed_ns']=time.perf_counter_ns()
            self.packets.append(deepcopy(value))
            return value if self.mutate_packet is None else self.mutate_packet(deepcopy(value))
    return host,Adapter(),objects

def make_service(p,output,adapter,*,budget=30.):
    output.mkdir(parents=True,exist_ok=False)
    config=dict(schema_version='1.0',enabled=True,observe_on_prompt=False,project_root=str(p['repo']),
        state_file=str(output/'STATE.json'),audit_file=str(output/'AUDIT.jsonl'),request_budget_s=budget)
    save(output/'CONFIG.json',config)
    service=p['live_service'].LiveSpatialService(output/'CONFIG.json',host=adapter)
    server=p['live_spatial_mcp'].LiveSpatialMCPServer(service,source_region_measurement=True)
    return service,server

def request(boxes,*,batch,session='034-controls'):
    region=dict(object={'name':'Target'})
    region['world_boxes_m' if batch else 'world_box_m']=deepcopy(boxes if batch else boxes[0])
    return dict(jsonrpc='2.0',id='batch' if batch else 'single',method='tools/call',params=dict(name='human_eye_scene_observe',
        arguments=dict(session_id=session,include_image=False,query=dict(mode='source_region_measurement_batch' if batch else 'source_region_measurement',
            region=region,reference={'name':'Cube'},requested_facts=['surface_proximity']))))

def body(response):
    result=response['result'];assert 'error' not in response
    return json.loads(result['content'][0]['text']),result.get('isError',False)

def geometry_facts(value):
    keys=('status','measurement_scope','coordinate_frame','unit','world_box_m','selected_triangle_count','distance_m',
          'direction_a_to_b','direction_status','point_a_m','point_b_m','source_triangle_index_domain','source_triangle_a','source_triangle_b','exact_points_m','read_only')
    return {k:value[k] for k in keys if k in value}

def run_case(p,output,boxes,*,batch,host_options=None,budget=30.):
    host,adapter,objects=make_host(p,**(host_options or {}));service,server=make_service(p,output,adapter,budget=budget)
    requests=[request(boxes,batch=True)] if batch else [request([box],batch=False) for box in boxes]
    values=[]
    for i,req in enumerate(requests):
        req['id']=str(i);response=server.handle_jsonrpc_message(req);value,error=body(response)
        save(output/('RPC_'+str(i)+'.json'),dict(request=req,response=response));values.append(dict(value=value,error=error))
    counters=[dict(name=o.name,evaluated=o.eval_calls,to_mesh=o.mesh_calls,triangulations=o.triangulations,clears=o.clears,assignments=o.assignments) for o in objects]
    save(output/'HOST.json',dict(calls=adapter.calls,packets=adapter.packets,objects=counters))
    return dict(values=values,calls=adapter.calls,packets=adapter.packets,objects=counters),service,server,host,adapter

def preflight(loaded,output,*,legacy=False):
    result={}
    for arm in loaded:
        raw,*_=run_case(loaded[arm],output/arm,BOXES,batch=arm=='B' and not legacy)
        assert not any(row['error'] for row in raw['values']),raw['values']
        result[arm]=raw
    if 'B' in result:
        aa=[geometry_facts(r['value']) for r in result['A']['values']]
        bb=[geometry_facts(r['value']) for r in result['B']['values']] if legacy else [geometry_facts(r) for r in result['B']['values'][0]['value']['regions']]
        assert aa==bb
        assert len(result['A']['calls'])==2 and len(result['B']['calls'])==(2 if legacy else 1)
        assert all(o['assignments']==0 for raw in result.values() for o in raw['objects'])
    return dict(status='PASS',arms=result,Blender_started=False,original_single_region_compatibility=legacy)

def semantics(loaded,output):
    empty=dict(min=[10.,10.,10.],max=[11.,11.,11.])
    outside_boundary=dict(min=[math.nextafter(0.,math.inf),0.,0.],max=[math.nextafter(0.,math.inf),1.,1.])
    union=dict(min=[0.,0.,0.],max=[.1,3.,1.])
    cases=[('reversed',BOXES[::-1],{}),('overlap',[union,BOXES[1]],{}),('identical',[BOXES[0],BOXES[0]],{}),
        ('one_ULP_outside_closed_face',[outside_boundary,BOXES[1]],{}),('empty_first',[empty,BOXES[1]],{}),
        ('both_empty',[empty,empty],{}),('zero_contact',BOXES,dict(reference_vertices=tuple((0.,p[1],p[2]) for p in REF_VERTICES))),
        ('original_uncached_fallback',BOXES,dict(resident=False))]
    rows=[]
    for label,boxes,opts in cases:
        folder=output/label;folder.mkdir();data={}
        for arm,p in loaded.items():data[arm]=run_case(p,folder/arm,boxes,batch=arm=='B',host_options=opts)[0]
        a,b=data['A'],data['B'];bv=b['values'][0]
        assert not bv['error'] and len(bv['value']['regions'])==2
        for i,(av,row) in enumerate(zip(a['values'],bv['value']['regions'])):
            assert row['index']==i and row['world_box_m']==boxes[i]
            if av['error']:
                assert row['status']=='unmeasured' and row['reason'] in av['value']['error']
                assert not any(k in row for k in ('distance_m','point_a_m','source_triangle_a'))
            else:assert geometry_facts(av['value'])==geometry_facts(row)
        complete=sum(row['status']=='complete' for row in bv['value']['regions'])
        assert bv['value']['status']==('complete' if complete==2 else 'partial' if complete else 'unmeasured')
        assert len(a['calls'])==2 and len(b['calls'])==1
        assert all(o['assignments']==0 for v in data.values() for o in v['objects'])
        if label=='overlap':assert [r['selected_triangle_count'] for r in bv['value']['regions']]==[2,1]
        if label=='zero_contact':assert bv['value']['regions'][0]['distance_m']==0. and bv['value']['regions'][0]['direction_status']=='not_applicable'
        if label=='original_uncached_fallback':assert b['packets'][0]['work']['mode']=='uncached_capture'
        ref=save(folder/'COMPARISON.json',dict(status='PASS',case=label,A=[v['value'] for v in a['values']],B=bv['value'],
            same_per_region_success_facts=True,independent_failure_status=True,host_calls=[2,1],
            source_work={arm:[pkt['work'] for pkt in v['packets']] for arm,v in data.items()}))
        rows.append(dict(case=label,raw=ref))
    return dict(status='PASS',cases=rows,all_use_original_closed_compactor_solver_projection=True)

def frozen_input_viability(loaded,output):
    frozen_path=HERE/'private/inputs/FROZEN.json';frozen=json.loads(frozen_path.read_bytes())
    terminal_ref=frozen['terminal'];assert artifact(terminal_ref['path'])==terminal_ref
    doc=json.loads(Path(terminal_ref['path']).read_bytes());objects={obj['name']:obj for obj in doc['objects']}
    target=objects[frozen['target']]['evaluated'];reference=objects[frozen['reference']]['evaluated']
    mesh=dict(vertices=target['vertices_world_m'],faces=target['triangles'])
    p=loaded['B'];compactor=p['blender_host'].BlenderSceneHost._compact_source_region_pair;rows=[];regions=[]
    for label in frozen['labels']:
        spec=frozen['regions'][label];region=compactor(mesh,spec['box_m'],lambda:None)
        assert region['source_triangle_indices']==spec['triangle_ids']
        assert len(region['faces'])==spec['triangle_count'] and len(region['vertices'])==spec['associated_vertex_count']
        assert len(region['faces'])<=4096 and len(region['faces'])+len(reference['triangles'])<=4096
        assert len(region['faces'])*len(reference['triangles'])<=16384
        rows.append(dict(label=label,vertices=len(region['vertices']),triangles=len(region['faces']),
            combined_solver_faces=len(region['faces'])+len(reference['triangles']),
            Cartesian_pairs=len(region['faces'])*len(reference['triangles'])))
        regions.append(region)
    geometry=dict(regions=regions,reference=dict(vertices=reference['vertices_world_m'],faces=reference['triangles']))
    byte_count=len(json.dumps(geometry,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode())
    assert byte_count+65536<64*1024*1024
    assert p['scoped_batch'].validate_batch_arguments(frozen['request_B']['arguments'])['mode']=='source_region_measurement_batch'
    return dict(status='PASS',source_manifest=artifact(frozen_path),terminal=terminal_ref,regions=rows,
        actual_compact_geometry_JSON_bytes=byte_count,shared_reference_vertices=8,shared_reference_triangles=12,
        original_capture_max_bytes=64*1024*1024,conservative_fixed_metadata_margin=65536,
        per_region_selector_limit=4096,per_solver_face_limit=4096,per_solver_narrow_limit=16384,
        production_budget_s=frozen['production_budget_s'],scope='read-only archived-world selector/size/work-domain viability; actual Blender/transport wall-clock feasibility remains the live preflight')

def failure_limits(loaded,output):
    p=loaded['B'];checks=[]
    def setup(label,opts=None,budget=30.):
        host,adapter,objects=make_host(p,**(opts or {}));folder=output/label
        service,server=make_service(p,folder,adapter,budget=budget)
        return folder,host,adapter,objects,service,server
    def invoke(folder,server,boxes=BOXES,label='result'):
        req=request(boxes,batch=True);response=server.handle_jsonrpc_message(req);value,error=body(response)
        save(folder/(label+'_RPC.json'),dict(request=req,response=response))
        return value,error
    # Actual tools/list must admit the new region branch, including the exact
    # nested oneOf that ordinary dispatch tests alone cannot exercise.
    folder,host,adapter,objects,service,server=setup('published_schema')
    listing=server.handle_jsonrpc_message(dict(jsonrpc='2.0',id='list',method='tools/list'))
    tool=next(x for x in listing['result']['tools'] if x['name']=='human_eye_scene_observe')
    q=tool['inputSchema']['properties']['query'];region=q['properties']['region']
    assert 'source_region_measurement_batch' in q['properties']['mode']['enum']
    actual=request(BOXES,batch=True)['params']['arguments']['query']['region']
    matches=[row for row in region['oneOf'] if set(row.get('required',[]))<=set(actual)]
    assert len(matches)==1 and matches[0]['required']==['world_boxes_m']
    assert region['properties']['world_boxes_m']['minItems']==region['properties']['world_boxes_m']['maxItems']==2
    save(folder/'TOOLS.json',listing)
    for count in (0,1,3):
        value,error=invoke(folder,server,(BOXES*2)[:count],label='count_'+str(count));assert error
    assert adapter.calls==[]
    checks.append(dict(check='tools_list_nested_region_oneOf_and_fixed_two_slots',passed=True))
    # Global source and binding failure must fail the whole request even when
    # one or both selections are empty. These are original current-source
    # validators, not fabricated success facts.
    empty=dict(min=[10.,10.,10.],max=[11.,11.,11.])
    def same_instance(packet):packet['binding']['reference']['instance_id']=packet['binding']['target']['instance_id']
    def bad_host(packet):packet['binding']['host_source_sha256']='0'*64
    def signed_zero(packet):packet['binding']['world_boxes_m'][0]['min'][0]=-0.
    def bad_mapping(packet):packet['regions'][0]['region']['source_triangle_vertices'][0][0]+=1
    for label,change,boxes,rehash in (
        ('invalid_source_hash',bad_host,BOXES,True),('same_name_instance_conflict',same_instance,BOXES,True),
        ('all_empty_instance_invalid',same_instance,[empty,empty],True),('signed_zero_binding_mismatch',signed_zero,BOXES,True),
        ('source_mapping_invalid',bad_mapping,BOXES,True),('digest_invalid',lambda packet:packet.update(payload_sha256='0'*64),BOXES,False)):
        folder,host,adapter,objects,service,server=setup(label)
        def mutate(packet):
            change(packet)
            if rehash:packet['payload_sha256']=p['blender_host']._digest({k:packet[k] for k in ('schema','binding','regions','reference')})
            return packet
        adapter.mutate_packet=mutate
        value,error=invoke(folder,server,boxes);assert error and 'regions' not in value and 'distance_m' not in value
        checks.append(dict(check=label,passed=True,actual_error=value.get('error')))
    # Change actual dependencies during the single host acquisition. Its final
    # source recheck rejects all stale facts, including after a prior success.
    for label in ('frame_changes_in_flight','instance_changes_in_flight','resource_generation_changes_in_flight'):
        folder,host,adapter,objects,service,server=setup(label)
        before,error=invoke(folder,server,label='before');assert not error
        original=host._compact_source_region_pair;injected=False
        def compact(mesh,box,checkpoint):
            nonlocal injected
            region=original(mesh,box,checkpoint)
            if not injected:
                injected=True
                if label=='frame_changes_in_flight':host.scene.frame_current+=1
                elif label=='instance_changes_in_flight':objects[0].session_uid+=100
                else:host._residency.serial+=1
            return region
        host._compact_source_region_pair=compact
        try:value,error=invoke(folder,server,label='after')
        finally:host._compact_source_region_pair=original
        assert injected and error and 'source_changed' in value['error'] and 'regions' not in value
        checks.append(dict(check=label,passed=True,prior_success_not_returned_as_current=True,actual_error=value['error']))
    folder,host,adapter,objects,service,server=setup('same_name_new_instance_next_request')
    before,error=invoke(folder,server,label='before');assert not error
    replacement=type(objects[0])('Target',201,TARGET_VERTICES,TARGET_FACES,True)
    host.scene.objects[0]=replacement
    after,error=invoke(folder,server,label='after');assert not error
    assert before['binding']['target']['instance_id']=='101' and after['binding']['target']['instance_id']=='201'
    assert replacement.mesh_calls==1
    checks.append(dict(check='same_name_replacement_fresh_instance',passed=True,new_instance='201',new_mesh_reads=1))
    # Original closed compactor limit is independent for both boxes. A source
    # selection may be admitted then fail the unchanged exact face limit.
    for count in (4094,4096,4097):
        opts=dict(target_faces=[(0,1,2)]*count+[(3,4,5)])
        folder,host,adapter,objects,service,server=setup('fixed_quota_'+str(count),opts)
        value,error=invoke(folder,server);assert not error and value['regions'][1]['status']=='complete'
        row=value['regions'][0]
        if count==4094:assert row['status']=='complete' and row['selected_triangle_count']==4094
        elif count==4096:assert row['status']=='unmeasured' and row['reason']=='surface_geometry_work_limit'
        else:assert row['status']=='unmeasured' and row['reason']=='source_region_pair_triangle_limit'
        assert value['regions'][1]['source_triangle_a']==count
        assert adapter.packets[0]['work']['region_triangle_limit']==4096
        checks.append(dict(check='fixed_per_region_quota_'+str(count),passed=True,first_status=row['status'],
                           first_reason=row.get('reason'),second_original_native_row=count))
    folder,host,adapter,objects,service,server=setup('source_document_budget')
    for limit in (1,64*1024*1024+1):
        try:host.capture_source_region_batch({'name':'Target'},{'name':'Cube'},BOXES,time.perf_counter_ns()+10**9,limit)
        except p['blender_host'].BlenderHostError as exc:
            assert 'document_budget' in str(exc)
            checks.append(dict(check='original_source_document_limit_'+str(limit),passed=True,error=str(exc)))
        else:raise AssertionError('source transport limit not enforced')
    # Common absolute deadline: no completed first-region facts escape when
    # the batch expires in flight or just before publication.
    for stage in ('after_source_region_batch_region','before_task_publication'):
        folder,host,adapter,objects,service,server=setup('deadline_'+stage,budget=.1)
        original=service._check_request_budget;triggered=False;deadlines=[]
        with service._request_budget() as request_budget:
            fixed=request_budget['deadline']
            def check(actual,**kwargs):
                nonlocal triggered
                deadlines.append(request_budget['deadline'])
                if actual==stage and not triggered:
                    triggered=True
                    while time.monotonic()<fixed:pass
                return original(actual,**kwargs)
            service._check_request_budget=check
            try:value,error=invoke(folder,server)
            finally:service._check_request_budget=original
            assert triggered and error and value['code']=='live_request_expired' and 'regions' not in value
            assert all(deadline==fixed for deadline in deadlines)
        checks.append(dict(check='original_absolute_deadline_'+stage,passed=True,deadline_reset=False,
            first_region_not_delivered_on_expired_batch=True,actual_error=value['code']))
    # Contrast the real per-request admission boundary: A's first separate
    # result can be available even though its second independent request expires.
    a=loaded['A'];host,adapter,objects=make_host(a);folder=output/'A_separate_deadlines'
    service,server=make_service(a,folder,adapter,budget=.1)
    r0=server.handle_jsonrpc_message(request([BOXES[0]],batch=False));first,e0=body(r0);assert not e0
    original=service._check_request_budget
    with service._request_budget() as current:
        fixed=current['deadline']
        def expire(actual,**kwargs):
            if actual=='after_selective_source_region_capture':
                while time.monotonic()<fixed:pass
            return original(actual,**kwargs)
        service._check_request_budget=expire
        try:r1=server.handle_jsonrpc_message(request([BOXES[1]],batch=False));second,e1=body(r1)
        finally:service._check_request_budget=original
    assert e1 and second['code']=='live_request_expired'
    save(folder/'BOUNDARY.json',dict(first_response=r0,second_response=r1,first_still_available=True))
    checks.append(dict(check='two_A_requests_vs_one_common_B_deadline_boundary',passed=True,A_first_available=True,
                       A_second='live_request_expired',B_expired_aggregate_delivers_neither=True))
    return dict(status='PASS',checks=checks,global_failures_never_publish_oldfacts=True,
        per_region_quotas=[4096,4096],original_exact_face_limit=4096,source_document_max_bytes=64*1024*1024,
        deadline_control_scope='offline original service/host checkpoints; deliberately wait until the original absolute deadline; no extension or performance claim',
        actual_Blender=False,real_client_wire_cancel=False)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase',choices=('A_smoke','preflight','legacy_single','semantics','viability','failure_limits'),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    with (args.output/'RUNNER_SOURCE.py').open('xb') as out:out.write(Path(__file__).read_bytes())
    started=time.perf_counter_ns();cpu=time.process_time_ns()
    receipt=dict(schema='m6-034-offline-controls-v1',status='RUNNING',source=artifact(__file__),
        runner_source=artifact(args.output/'RUNNER_SOURCE.py'),started_at=datetime.now(timezone.utc).isoformat(),
        fixture=prepare_fixture(),Blender_started=False,sections={},errors=[])
    try:
        loaded={arm:product(arm) for arm in (('A',) if args.phase=='A_smoke' else ('A','B'))}
        receipt['runtime_sources']={arm:{key:artifact(module.__file__) for key,module in p.items() if hasattr(module,'__file__')} for arm,p in loaded.items()}
        if args.phase in ('A_smoke','preflight'):value=preflight(loaded,args.output)
        elif args.phase=='legacy_single':value=preflight(loaded,args.output,legacy=True)
        elif args.phase=='semantics':value=semantics(loaded,args.output)
        elif args.phase=='viability':value=frozen_input_viability(loaded,args.output)
        elif args.phase=='failure_limits':value=failure_limits(loaded,args.output)
        else:raise NotImplementedError('branch controls pending stable B')
        receipt['sections'][args.phase]=value
    except BaseException as exc:
        receipt['errors'].append(dict(type=type(exc).__name__,message=str(exc),traceback=traceback.format_exc()))
    receipt['status']='PASS' if not receipt['errors'] else 'FAIL'
    receipt['elapsed_ns']=time.perf_counter_ns()-started;receipt['cpu_ns']=time.process_time_ns()-cpu
    ref=save(args.output/'RESULT.json',receipt)
    print(json.dumps(dict(status=receipt['status'],result=ref,wall_s=receipt['elapsed_ns']/1e9),indent=2))
    raise SystemExit(0 if receipt['status']=='PASS' else 1)

if __name__=='__main__':main()
