"""Frozen native-source interpretations of the unchanged 032 nearest capture rule.

These are offline capture inputs, never historical answers or a live host claim.
"""
from __future__ import annotations
import copy
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/capture').resolve()
SITE=Path('D:/he_m3_bvh032_private_654c1f69/.human-eye/releases/9.7.2+b32g/site-packages')
BINDING=SITE.parent/'admin/RUNTIME_BINDING.json'
PRIOR=Path('D:/HumanEye/runs/M6-036-POST032-PROFILE/slots/d48_A_01/D48')
NATIVE=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/native')
HISTORY=Path('D:/he_b32g_release_acceptance/matrix/B_D48/state.json')
ASSEMBLY_WIRE=HERE.parent/'m6_bounded_surface_scan_027/private/inputs/BASE_WIRE_RESPONSE.bin'
ASSEMBLY_BASE=HERE.parent/'m4_surface_scan_001/qualification/BASE_SNAPSHOT.json'


def artifact(path):
    path=Path(path).resolve(strict=True);raw=path.read_bytes()
    return {'path':str(path),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}


def verify(ref):
    now=artifact(ref['path']);assert all(now[k]==ref[k] for k in ('bytes','sha256')),ref['path']
    return now


def save(path,value=None,*,raw=None):
    path=Path(path).resolve();assert path.is_relative_to(RAW)
    path.parent.mkdir(parents=True,exist_ok=True)
    if raw is None:raw=json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()+b'\n'
    if path.exists():assert path.read_bytes()==raw,('retained capture differs',path)
    else:
        with path.open('xb') as stream:stream.write(raw)
    return artifact(path)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()


def original():
    sys.path.insert(0,str(SITE))
    from human_eye_plugin import blender_host, scene_residency
    binding=json.loads(BINDING.read_bytes());assert binding['identity']['source_sha256']=='0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241'
    expected={row['path']:row['sha256'] for row in binding['source_files']}
    for module in (blender_host,scene_residency):
        path=Path(module.__file__).resolve();relative=path.relative_to(SITE).as_posix()
        assert artifact(path)['sha256']==expected[relative]
    return blender_host,scene_residency


def restore_d48_metadata():
    state=json.loads(HISTORY.read_bytes())['runtime']['router']['scene_memory']
    blobs={}
    for key,encoded in state['blobs'].items():
        assert hashlib.sha256(encoded.encode('utf8')).hexdigest()==key
        blobs[key]=json.loads(encoded)
    frame=json.loads(state['frames'][-1]);result={}
    for oid,key in frame['objects']:
        node=blobs[key];geometry=blobs[node['geometry']]
        mesh={**geometry,**node['metadata']};assert mesh['object_id']==oid
        result[mesh['name']]=mesh
    assert len(result)==48
    return result


def restore_assembly_metadata(residency):
    raw=ASSEMBLY_WIRE.read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='64500fca63c66a1c0982166ba7e6140ea2490770f82b58c183651e11a9d73a96'
    outer=json.loads(raw);assert outer['status']=='success' and outer['result']['executed'] is True
    text=outer['result']['result'];assert text.startswith('HUMAN_EYE_BLENDER_MCP:')
    delta=json.loads(text.split(':',1)[1])['result']
    packet=residency.SceneDeltaDecoder().apply(delta)
    assert packet['protocol']=='single-read-surface-scan-v1' and not packet['scope_issues']
    assert len(packet['coverage'])==24 and all(row['source_status']=='supported' for row in packet['coverage'])
    result={row['name']:row for row in packet['capture']['meshes']}
    assert len(result)==24,'complete archived capture required; never fill missing meshes'
    return result


def source_objects(doc):return {row['name']:row for row in doc['objects']}


def data_adapter(mesh):
    polygons=mesh['polygons'];flat=[index for face in polygons for index in face]
    starts=[];start=0
    for face in polygons:
        starts.append(SimpleNamespace(loop_start=start,loop_total=len(face)));start+=len(face)
    return SimpleNamespace(vertices=[SimpleNamespace(co=point) for point in mesh['vertices']],
        polygons=starts,loops=[SimpleNamespace(vertex_index=index) for index in flat])


def canonical_world(obj,host,metadata):
    mesh=obj['evaluated'];matrix=obj['matrix_world']
    world=[[(sum(matrix[r][c]*p[c] for c in range(3))+matrix[r][3]) for r in range(3)] for p in mesh['vertices']]
    assert np.asarray(world,dtype='<f8').tobytes()==np.asarray(mesh['vertices_world_m'],dtype='<f8').tobytes()
    faces=copy.deepcopy(mesh['triangles'])
    edges=[list(edge) for edge in sorted({tuple(sorted((face[a],face[b]))) for face in faces for a,b in ((0,1),(1,2),(2,0))})]
    axes,confidence,reason,_=host._frame(matrix)
    result={key:copy.deepcopy(value) for key,value in metadata.items() if key not in ('vertices','faces','edges','local_axes','pivot_world','mark_label')}
    result.update(vertices=world,faces=faces,edges=edges,local_axes=axes,
        pivot_world=[matrix[r][3] for r in range(3)],axes_source='host',axes_confidence=confidence,axes_reason=reason)
    assert result['name']==obj['name'] and result['object_id']==obj['object_id']
    return result


def static_guard():
    return {'parent':None,'children':[],'constraints':0,'modifiers':[],'animation':False,
        'data_animation':False,'rigid_body':False,'rigid_body_constraint':False,'shape_keys':False,
        'linked':False,'edit_mode':False,'locks':[False]*9}


def build_packet(case,doc,metadata,host,*,real=None,bounds_source=None):
    objects=source_objects(doc);focal_name='Target' if case=='D48' else 'Obj_014'
    ordered=sorted(objects.values(),key=lambda row:row['object_id'])
    assert set(objects)==set(metadata)
    for name,obj in objects.items():
        assert obj['native']['vertices']==obj['evaluated']['vertices']
        assert obj['native']['triangles']==obj['evaluated']['triangles']
        assert metadata[name]['faces']==obj['evaluated']['triangles']
        if real is not None or case=='Assembly':
            assert np.asarray(metadata[name]['vertices'],dtype='<f8').tobytes()==np.asarray(obj['evaluated']['vertices_world_m'],dtype='<f8').tobytes()
    rows={};source_vertices=source_faces=0
    for obj in ordered:
        name=obj['name'];mesh=obj['evaluated'];matrix=obj['matrix_world']
        assert all(len(face)==3 for face in mesh['polygons'])
        if bounds_source is not None:
            corners=bounds_source[name]['evaluated_bound_box_local']
        else:
            points=mesh['vertices'];low=[min(p[k] for p in points) for k in range(3)];high=[max(p[k] for p in points) for k in range(3)]
            corners=list(itertools.product(*zip(low,high)))
        bound=host._acquisition_bounds(corners,matrix,1.)
        witness=host._acquisition_witness(data_adapter(mesh),matrix,1.)
        assert bound is not None and witness is not None
        assert all(bound[0][k]<=p[k]<=bound[1][k] for p in mesh['vertices_world_m'] for k in range(3))
        rows[obj['object_id']]={'object_id':obj['object_id'],'bounds_world_m':bound,'witness':witness}
        source_vertices+=len(mesh['vertices']);source_faces+=len(mesh['triangles'])
    focal=objects[focal_name]['object_id'];upper=math.inf;seed=None;fi=si=0
    for obj in ordered:
        oid=obj['object_id']
        if oid==focal:continue
        for a,pa in enumerate(rows[focal]['witness']['triangle_world_m']):
            for b,pb in enumerate(rows[oid]['witness']['triangle_world_m']):
                value=host._acquisition_upper(pa,pb)
                if value<upper:upper,seed,fi,si=value,oid,a,b
                if upper==0:break
            if upper==0:break
    for oid,offset in ((focal,fi),(seed,si)):
        for field in ('triangle_world_m','triangle_vertex_indices'):
            value=rows[oid]['witness'][field];rows[oid]['witness'][field]=value[offset:]+value[:offset]
        rows[oid]['witness']['point_world_m']=rows[oid]['witness']['triangle_world_m'][0]
    coverage=[];selected=[]
    for obj in ordered:
        oid=obj['object_id'];row=rows[oid]
        lower=host._acquisition_lower(rows[focal]['bounds_world_m'],row['bounds_world_m'])
        excluded=oid not in (focal,seed) and row['witness'] is not None and lower>upper
        row.update(lower_bound_m=lower,disposition='excluded_strict_bound' if excluded else 'retained',bounds_status='enclosed')
        coverage.append(row)
        if not excluded:selected.append(obj)
    epoch=(real['binding']['document_epoch'] if real else digest(['038-offline-native-source',doc['source']['blend']]))
    instances={obj['object_id']:str(obj['instance_id']) for obj in ordered}
    if real is not None:instances={objects[name]['object_id']:str(real['before']['geometry'][name]['instance']) for name in objects}
    identity={'schema_version':'1.0','document_epoch':epoch,'object_instances':instances,'capture_scope':'complete_scene_meshes'}
    capture_identity={**identity,'capture_scope':'surface_nearest_candidates','object_instances':{obj['object_id']:instances[obj['object_id']] for obj in selected}}
    meshes=[]
    for ordinal,obj in enumerate(selected,1):
        mesh=canonical_world(obj,host,metadata[obj['name']]);mesh['mark_label']='#B%04d'%ordinal;meshes.append(mesh)
    scene={'unit':'m','coordinate_frame':'world','source':'blender','meshes':meshes,
        'capture_scope':'surface_nearest_candidates','execution_authority':False,'host_identity':capture_identity}
    scene['revision']='blender:'+host._digest({'scene':scene,'scale_length':1.,'frame':1,
        'guards':[[obj['object_id'],static_guard()] for obj in selected]})
    selection_key=host._digest(['nearest',focal])
    if real is not None:
        generation=real['after']['resident'][0]['resource_generation']
        token={**generation,'selection_key':selection_key}
    else:token={'instance_id':digest(['offline-residency',doc['source']['blend']])[:32],'epoch':1,'revision':1,'selection_key':selection_key}
    scene['capture_state']=token
    source_sha=artifact(host.__file__)['sha256']
    packet={'protocol':'single-read-surface-candidates-v1','capture':scene,'focal_id':focal,'coverage':coverage,
        'scope':'independent_static_triangle_meshes_current_evaluated_surfaces','bound_method':'outward_evaluated_local_box_affine_linf',
        'upper_method':'outward_L1_real_triangle_vertex_pair','M3_qualification_performed':False,
        'witness_upper_bound_m':upper,'upper_seed_id':seed,'unresolved_bounds_ids':[],'unresolved_witness_ids':[],
        'binding':{'host_source_sha256':source_sha,'host_identity':identity,'frame':1,'scale_length':1.,
            'coordinate_frame':'world','unit':'m','same_main_thread_read':True,'external_edit_history_proven':False,
            'directory_sha256':host._digest(coverage)},
        'work':{'directory_objects':len(ordered),'source_vertices':source_vertices,'source_faces':source_faces,
            'expanded_objects':len(selected),'expanded_vertices':sum(len(m['vertices']) for m in meshes),
            'expanded_faces':sum(len(m['faces']) for m in meshes)},
        'result_kind':'acquisition_only_not_nearest_result','execution_authority':False}
    checks={'focal':focal_name,'directory_objects':len(ordered),'retained_candidates':len(selected)-1,
        'excluded':len(ordered)-len(selected),'seed_name':next(obj['name'] for obj in ordered if obj['object_id']==seed),
        'upper_m':upper,'directory_sha256':packet['binding']['directory_sha256'],'scene_revision':scene['revision'],
        'all_native_rows_unchanged':True,'viewport_sidecar':'not retained; omitted from no-image archive replay'}
    if real is not None:
        checks['actual036_directory_digest_match']=packet['binding']['directory_sha256']==real['binding']['directory_sha256']
        checks['actual036_scene_revision_match']=scene['revision']==real['binding']['scene_revision']
        assert checks['actual036_directory_digest_match']
    return packet,checks


def prepare():
    marker=RAW/'INPUTS.json'
    if marker.exists():
        value=json.loads(marker.read_bytes())
        for ref in value['sources'].values():verify(ref)
        for row in value['cases'].values():
            for phase in row['phases'].values():verify(phase['packet']);verify(phase['request'])
        return artifact(marker)
    host,residency=original()
    native=json.loads((NATIVE/'INPUTS.json').read_bytes());assert native['status']=='pass'
    d48_ref=native['cases']['D48']['snapshot'];edited_ref=native['cases']['D48_edited']['snapshot']
    for ref in (d48_ref,edited_ref):verify(ref)
    assembly_ref=artifact(NATIVE/'assembly/rotated/BEFORE.json')
    assert assembly_ref['sha256']=='d9359bbbaf009d621bd8da3e5d5bd14e898f47b591c06d797a5ce0f20f2c51c5'
    d48=json.loads(Path(d48_ref['path']).read_bytes());edited=json.loads(Path(edited_ref['path']).read_bytes());assembly=json.loads(Path(assembly_ref['path']).read_bytes())
    before=json.loads((PRIOR/'BEFORE.json').read_bytes());after=json.loads((PRIOR/'AFTER.json').read_bytes());result=json.loads((PRIOR/'RESULT.json').read_bytes());assert result['status']=='pass'
    for obj in d48['objects']:
        old=before['geometry'][obj['name']]
        for field,dtype,expected in (('vertices','<f8','local_sha256'),('triangles','<i4','triangles_sha256')):
            assert hashlib.sha256(np.asarray(obj['evaluated'][field],dtype=dtype).tobytes()).hexdigest()==old[expected]
        assert obj['matrix_world']==old['matrix']
        # 036's outside-business snapshot explicitly uses this NumPy pipeline.
        # Its world hashes are not the actual host's Python-sum geometry bytes.
        v=np.asarray(obj['evaluated']['vertices'],dtype='<f8');m=np.asarray(obj['matrix_world'],dtype='<f8')
        qa_world=(((v[:,0,None]*m[None,:3,0]+v[:,1,None]*m[None,:3,1])+v[:,2,None]*m[None,:3,2])+m[None,:3,3])
        assert hashlib.sha256(qa_world.astype('<f8').tobytes()).hexdigest()==old['world_sha256']
    d48_metadata=restore_d48_metadata();assembly_metadata=restore_assembly_metadata(residency)
    assembly_raw=json.loads(ASSEMBLY_BASE.read_bytes());bounds={row['name']:row for row in assembly_raw['objects']}
    for obj in assembly['objects']:
        row=bounds[obj['name']]
        assert row['matrix_world']==obj['matrix_world'] and row['vertices_local']==obj['evaluated']['vertices']
        assert row['vertices_world']==obj['evaluated']['vertices_world_m'] and row['triangles']==obj['evaluated']['triangles']
    actual={'before':before,'after':after,'binding':result['rows'][0]['result']['binding']}
    cold,dc=build_packet('D48',d48,d48_metadata,host,real=actual)
    edit,ec=build_packet('D48',edited,d48_metadata,host)
    acold,ac=build_packet('Assembly',assembly,assembly_metadata,host,bounds_source=bounds)
    assert dc['retained_candidates']==47 and dc['excluded']==0
    assert ac['retained_candidates']==10 and ac['excluded']==13
    cases={}
    for case,focal,data,checks,source in (('D48','Target',cold,dc,d48_ref),('Assembly','Obj_014',acold,ac,assembly_ref)):
        if case=='D48':
            request_ref=save(RAW/'requests/D48_cold.TX.bin',raw=(PRIOR/'client/004.TX.bin').read_bytes())
            warm_ref=save(RAW/'requests/D48_warm.TX.bin',raw=(PRIOR/'client/005.TX.bin').read_bytes())
        else:
            ask={'jsonrpc':'2.0','id':'assembly-cold','method':'tools/call','params':{'name':'human_eye_scene_observe',
                'arguments':{'include_image':False,'query':{'mode':'surface_nearest','objects':[{'name':focal}]},'session_id':'038-offline'}}}
            request_ref=save(RAW/'requests/Assembly.json',ask);warm_ref=request_ref
        packet_ref=save(RAW/(case+'/cold.json'),data)
        provenance='native_rule_interpretation_with_actual036_directory_and_source_checks' if case=='D48' else 'offline_native_rule_interpretation_no_prior_live_global_query'
        common={'packet':packet_ref,'actual_source_snapshot':source,'provenance_class':provenance,
            'binding_generation':data['capture']['capture_state'],'classification':'offline capture replay; not actual native wire bytes or live Blender'}
        phases={'cold':dict(common,request=request_ref),'warm':dict(common,request=warm_ref)}
        if case=='D48':
            edit_ref=save(RAW/'D48/edited.json',edit)
            edit_request=copy.deepcopy(json.loads((PRIOR/'client/004.TX.bin').read_bytes()));edit_request['id']='edited-native-replay'
            phases['edited']={'packet':edit_ref,'request':save(RAW/'requests/D48_edited.json',edit_request),
                'actual_source_snapshot':edited_ref,'provenance_class':'actual037_fresh_saved_edit_new_offline_generation',
                'binding_generation':edit['capture']['capture_state'],'classification':'offline independent source; not an observed036 live edit cache transition'}
        cases[case]={'focal':focal,'phases':phases,'checks':checks,'edited_checks':ec if case=='D48' else None}
    sources={name:artifact(path) for name,path in {'native_inputs':NATIVE/'INPUTS.json','D48_history':HISTORY,
        'D48_real_result':PRIOR/'RESULT.json','D48_real_before':PRIOR/'BEFORE.json','D48_real_after':PRIOR/'AFTER.json',
        'D48_real_audit':PRIOR/'client/AUDIT.jsonl','assembly_complete_capture':ASSEMBLY_WIRE,'assembly_native_API':ASSEMBLY_BASE,
        'host_source':Path(host.__file__),'residency_source':Path(residency.__file__),'baseline_binding':BINDING,'capture_builder':Path(__file__)}.items()}
    return save(marker,{'schema':'038-fixed-capture-manifest-v1','status':'pass','cases':cases,'sources':sources,
        'no_answers_in_packets':True,'geometry_read_only':True,'Blender_started':False,
        'scope':'archived complete native acquisition interpreted by pinned032 source; no replay of prior solver answers',
        '036_QA_world_hash_scope':'NumPy left-associative map verified separately; host-sum actual geometry is byte-equal to recovered historical cache and037 fresh data',
        'unobserved_viewport_sidecar_omitted':True})


def load():return json.loads(Path(prepare()['path']).read_bytes())


def packet(name,phase='cold'):
    ref=load()['cases'][name]['phases'][phase]['packet'];verify(ref)
    return copy.deepcopy(json.loads(Path(ref['path']).read_bytes()))


def request(name,phase='cold'):
    ref=load()['cases'][name]['phases'][phase]['request'];verify(ref)
    return copy.deepcopy(json.loads(Path(ref['path']).read_bytes()))


if __name__=='__main__':print(json.dumps(prepare()))
