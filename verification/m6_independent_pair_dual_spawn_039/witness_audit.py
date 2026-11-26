"""039 separated observation-only canonical native-face proof for original032.

One untimed original47-pair nearest reduction, original options unchanged.
The trace observes existing return-frame locals; no extra kernel/witness calls.
"""
from __future__ import annotations
import argparse,copy,hashlib,importlib.util,json,struct,sys,traceback
from fractions import Fraction as Q
from pathlib import Path
HERE=Path(__file__).resolve().parent
RAW=Path('D:/HumanEye/runs/M6-039-INDEPENDENT-PAIR-DUAL-SPAWN/witness')
BASE=Path('D:/he_m3_bvh032_private_654c1f69/.human-eye/releases/9.7.2+b32g')
SHA='0f9e6336ec54adf9e7b9a5379b02d2c2cab9f6d1f734138c3fde29e08ccee241'
PACKET=Path('D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/capture/D48/cold.json')
ORIGINAL=Path('D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/slots/D48/recovery_01/A/cold/RUN.json')
ORACLE=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/oracle/d48_actual_cold/RESULT.json')
SOURCES=ORACLE.with_name('SOURCE.json')
PINS={str(PACKET):'48be8da1f4fc408efc2f7c592475bc1e093a98640d8d62b951b15df9f8c5d863',
 str(ORIGINAL):'1c3f57320c62226f186b46d3e5bf31a142682e8d04ad919ea1c190046bc48c3f',
 str(ORACLE):'3f8896693860fe328a89dc9e507ebe8403aa57ec32a15059677465019dfd53c4',
 str(SOURCES):'7481e2f08aae20de552ef47745d41fa087e1a3e7422b650e72acc9bfe474dbd0'}
def ref(path):
    p=Path(path).resolve(strict=True);b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def save(path,value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8',newline='\n')as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
    return ref(p)
def checked(path):
    r=ref(path)
    if str(path)in PINS:assert r['sha256']==PINS[str(path)],str(path)
    return r
def load_product():
    entry=BASE/'admin/target_runtime_entry.py';assert ref(entry)['sha256']=='9d1c899abaaf199f4bc19e231d5232853baf7d353f3ff681080a7c20c4768cf6'
    spec=importlib.util.spec_from_file_location('_039_fixed_witness_bootstrap',entry);m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
    proof=m.validate_binding(expected_python=sys.executable);sys.path.insert(0,proof['module_root']);identity,origins=m.verify_imported_runtime(proof)
    assert identity['source_sha256']==SHA and identity['source_kind']=='installed_distribution'and len(identity['source_files'])==143
    from human_eye_plugin import surface_proximity,task_query,read_context,auto_router
    return m,proof,identity,surface_proximity,task_query,read_context,auto_router
def exact_json(value):
    if isinstance(value,Q):return dict(rational=str(value))
    if isinstance(value,(tuple,list)):return [exact_json(x)for x in value]
    if isinstance(value,dict):return {str(k):exact_json(v)for k,v in value.items()}
    assert value is None or type(value)in (str,int,float,bool),type(value)
    return value
def binary(value):
    if type(value)is float:return dict(binary64=value.hex())
    if isinstance(value,(list,tuple)):return [binary(x)for x in value]
    if isinstance(value,dict):return {k:binary(v)for k,v in value.items()}
    return value
def packed(rows,fmt):return hashlib.sha256(b''.join(struct.pack(fmt,*r)for r in rows)).hexdigest()
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def barycentric(point,triangle):
    a,b,c=[tuple(Q(float(x))for x in row)for row in triangle];u,v,w=sub(b,a),sub(c,a),sub(point,a)
    n=cross(u,v);assert any(n)and dot(n,w)==0
    k=max(range(3),key=lambda i:abs(n[i]));axes=[i for i in range(3)if i!=k];i,j=axes
    det=u[i]*v[j]-u[j]*v[i];s=(w[i]*v[j]-w[j]*v[i])/det;t=(u[i]*w[j]-u[j]*w[i])/det
    weights=(1-s-t,s,t);assert all(x>=0 for x in weights)
    assert tuple(sum(weights[r]*row[k]for r,row in enumerate((a,b,c)))for k in range(3))==tuple(point)
    return [str(x)for x in weights]
class NativeReturnObserver:
    """Separated proof only. Global call filtering; selected return events only.

    Do not attach this observer to a formal timing run. It changes observation
    overhead but neither function arguments nor kernel operations/options.
    """
    def __init__(self,surface):
        self.measure=surface.measure_surface_proximity.__code__;self.tree=surface._nearest_tree.__code__
        self.rows=[];self.stack=[];self.tree_returns=0;self.measure_returns=0
    def __enter__(self):
        assert sys.gettrace()is None and sys.getprofile()is None;sys.settrace(self.trace);return self
    def __exit__(self,*args):sys.settrace(None)
    def trace(self,frame,event,arg):
        if event=='call'and frame.f_code in (self.measure,self.tree):
            frame.f_trace_lines=False;frame.f_trace_opcodes=False
            if frame.f_code is self.measure:
                v=frame.f_locals;row=dict(index=len(self.rows),left=v['left'].object_id,right=v['right'].object_id,
                    options={k:v[k]for k in ('retain_exact_rank','retain_witness_triangles','_prepared_pair','_boundary_contact','_prepared_trees','_prepared_holder')},
                    original_call=dict(path=frame.f_code.co_filename,line=frame.f_code.co_firstlineno),tree_observation=None)
                assert row['options']==dict(retain_exact_rank=True,retain_witness_triangles=False,_prepared_pair=None,_boundary_contact=None,_prepared_trees=None,_prepared_holder=None)
                self.rows.append(row);self.stack.append(row)
            return self.trace
        if event=='return'and frame.f_code is self.tree:
            self.tree_returns+=1;v=frame.f_locals;assert self.stack and arg is not None
            row=self.stack[-1];assert row['tree_observation']is None
            row['tree_observation']=dict(best_pair=list(v['best_pair']),best=exact_json(v['best']),returned=exact_json(arg),
                queue_shift=v['shift'],completed_exact=v['completed_exact'],source=dict(path=frame.f_code.co_filename,line=frame.f_code.co_firstlineno))
            assert v['best']==arg
        elif event=='return'and frame.f_code is self.measure:
            self.measure_returns+=1;v=frame.f_locals;row=self.stack.pop();assert arg is not None and arg['measurement_valid']
            row.update(result=copy.deepcopy(arg),frame_origin=[str(x)for x in v['origin']],frame_factor=v['factor'],
                frame_factor_exponent=v['factor'].bit_length()-1,local_witness=tuple(tuple(Q(x)for x in p)for p in v['points']),
                exact_world=tuple(tuple(Q(x)for x in p)for p in v['exact_world']),
                descriptor=exact_json(v['descriptor']),exact_integer_squared=[v['numerator'],v['denominator']])
        return self.trace if frame.f_code in (self.measure,self.tree)else None
def main(output):
    output.mkdir(parents=True,exist_ok=False);refs={str(p):checked(p)for p in (PACKET,ORIGINAL,ORACLE,SOURCES)}
    packet=json.loads(PACKET.read_bytes());original=json.loads(ORIGINAL.read_bytes());oracle=json.loads(ORACLE.read_bytes());sources=json.loads(SOURCES.read_bytes())
    assert original['error']is None and original['public']['status']=='complete'and oracle['status']=='pass'and oracle['candidate_count']==47
    assert refs[str(SOURCES)]==oracle['source'];assert checked(sources['actual_native_snapshot']['path'])==sources['actual_native_snapshot']
    assert original['host'][0]['capture_sha256']==hashlib.sha256(json.dumps(packet,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    assert packet['capture']['capture_state']==original['host'][0]['generation']
    native={x['object_id']:x for x in sources['objects']};meshes={x['object_id']:x for x in packet['capture']['meshes']}
    for oid,m in meshes.items():
        assert m['name']==native[oid]['name']and packed(m['vertices'],'<3d')==native[oid]['world_f64_le_sha256']
        assert packed(m['faces'],'<3q')==native[oid]['triangles_i64_le_sha256']
        assert native[oid]['native_triangle_rows']==list(range(len(m['faces'])))
    bootstrap,proof,identity,surface,task,read_context,router=load_product()
    expected_order=[x['right']for x in original['work']];assert len(expected_order)==47 and expected_order==sorted(set(meshes)-{packet['focal_id']})
    plan=dict(schema='m6-039-native-witness-audit-plan-v1',scope='single separated untimed original47-call observation proof',
        inputs=refs,baseline_identity=proof,original_source_set=SHA,options=dict(retain_exact_rank=True,retain_witness_triangles=False),
        candidate_order=expected_order,profile_scope='selected original function return locals; no added witness or geometry calls',
        source=ref(__file__),formal_timing=False,Blender_started=0)
    save(output/'PLAN.json',plan)
    with (output/'SOURCE.py').open('xb')as f:f.write(Path(__file__).read_bytes())
    context=read_context.ReadContext();context.activate(packet['capture'],'surface_nearest',dict(focal_id=None,selector=dict(name='Target')))
    def normalize():return context.normalized(lambda:router._validated_scene(packet['capture'],_surface_nearest_capture=True,_annotate_scene=False))
    stages=[];work={}
    with NativeReturnObserver(surface)as observed:
        reduced=task.surface_nearest_result(packet,context.scene_cache,stages.append,diagnostics=work,_normalize=normalize,_identity=identity)
    assert not observed.stack and observed.tree_returns==observed.measure_returns==47
    assert work['kernel_calls']==work['pair_calls']==47 and work['cache_hits']==0 and work['exact_rank_calls']==1
    assert [x['right']for x in observed.rows]==expected_order
    baseline={x['right']:x for x in original['work']};cache_prefix={x['right']:x for x in original['pair_cache_prefix']};focal=packet['focal_id'];map_rows=[]
    all_cache=list(context.scene_cache._measurements.items());assert len(all_cache)==47
    for row,(key,cache_value)in zip(observed.rows,all_cache):
        rid=row['right'];old=baseline[rid];value=row.pop('result');left,right=meshes[row['left']],meshes[rid];pair_rows=row['tree_observation']['best_pair']
        assert row['left']==focal and work['pairs'][rid]==old['work']and value['work']==old['work']['surface_work']
        assert value['_exact_distance_sq']==old['exact_rank_key']and value['distance_m'].hex()==old['distance_m'].hex()
        assert key==old['key']and hashlib.sha256(cache_value[0]).hexdigest()==cache_prefix[rid]['retained_payload_sha256']
        q2=sum((a-b)**2 for a,b in zip(*row['exact_world']));N,D=row['exact_integer_squared'];factor=row['frame_factor']
        assert q2==Q(N,D*factor*factor)
        rank=value['_exact_distance_sq'];rankq=Q(rank[0],rank[1])*Q(2)**rank[2];assert q2==rankq
        for i in range(2):assert row['exact_world'][i]==tuple(Q(x)+Q(y,factor)for x,y in zip(map(Q,row['frame_origin']),row['local_witness'][i]))
        native_faces=[left['faces'][pair_rows[0]],right['faces'][pair_rows[1]]]
        triangles=[[m['vertices'][j]for j in face]for m,face in zip((left,right),native_faces)]
        bary=[barycentric(point,triangle)for point,triangle in zip(row['exact_world'],triangles)]
        row.update(task_id='D48:Target:'+right['name']+':'+str(row['index']).zfill(3),left_name=left['name'],right_name=right['name'],
            canonical_native_triangle_rows=pair_rows,canonical_native_polygon_ids=[native[oid]['native_polygon_ids'][r]for oid,r in zip((focal,rid),pair_rows)],
            native_face_vertex_rows=native_faces,native_world_triangles=triangles,exact_barycentric_on_original_faces=bary,
            exact_world=[[str(x)for x in p]for p in row['exact_world']],local_witness=[[str(x)for x in p]for p in row['local_witness']],
            exact_world_squared_distance=str(q2),exact_rank_key=rank,original_result=copy.deepcopy(value),cache_key=key,
            original038_payload_sha256=cache_prefix[rid]['retained_payload_sha256'],actual_payload_sha256=hashlib.sha256(cache_value[0]).hexdigest(),
            point_pair_binary64_hex=[[x.hex()for x in value[k]]for k in ('point_a_world','point_b_world')],
            source_identity={name:{k:native[oid][k]for k in ('name','object_id','instance_id','world_f64_le_sha256','triangles_i64_le_sha256')}for name,oid in (('left',focal),('right',rid))},
            canonical_evidence_scope='original032 best_pair observed at exact tree return; exact native membership independently checked; all47 full canonical minima not re-enumerated')
        map_rows.append(row)
    winner_id=reduced['nearest_ids'][0];winner=next(x for x in map_rows if x['right']==winner_id);truth=oracle['winner_fraction_oracle']
    assert reduced['nearest_ids']==[winner_id]and winner['right_name']==oracle['strict_unique_global_winner']=='Peer_000'
    assert winner['canonical_native_triangle_rows']==truth['canonical_native_triangle_rows']==[14,36]
    assert Q(winner['exact_world_squared_distance'])==Q(truth['distance_squared'])
    assert winner['point_pair_binary64_hex']==truth['point_pair_binary64_hex']
    named=copy.deepcopy(reduced);names={k:v['name']for k,v in meshes.items()};name=lambda oid:dict(id=oid,name=names[oid])
    named['focal']=name(named.pop('focal_id'));named['nearest_objects']=[name(x)for x in named.pop('nearest_ids')];named['best_known_objects']=[name(x)for x in named.pop('best_known_ids')]
    named['best_known_evidence']=[dict(candidate=name(x['object_id']),**{k:v for k,v in x.items()if k!='object_id'})for x in named['best_known_evidence']]
    named['unresolved']=[dict(name(oid),reason=reason)for oid,reason in sorted(named['unresolved'].items())];named.pop('excluded')
    expected=copy.deepcopy(original['public']);expected.pop('trace_id');assert binary(named)==binary(expected)
    bootstrap.verify_imported_runtime(proof)
    result=dict(schema='m6-039-frozen-observed-native-canonical-map-v1',status='pass',plan=ref(output/'PLAN.json'),inputs=refs,
        task_count=47,tasks=map_rows,source_sha256=SHA,source_count=143,kernel_options_unchanged=True,
        tree_return_observations=47,measure_return_observations=47,extra_kernel_calls=0,extra_original_witness_calls=0,
        original038_order_equal=True,original038_full_work_equal=True,original038_cache_keys_and_payloads_equal=True,original038_public_binary64_equal=True,
        global037_independent_canonical_match=dict(name='Peer_000',native_rows=[14,36],exact_squared=truth['distance_squared'],oracle=refs[str(ORACLE)]),
        reduction=named,work=work,stage_checkpoint_count=len(stages),source=ref(__file__),observation_only=True,
        formal_timing=False,Blender_started=0,package_edits=0,
        use_limit='Expected deterministic original032 map bound to these exact inputs/options; not47 independent exhaustive canonical oracles and not an observed trace from any future timing run')
    save(output/'CANONICAL_MAP.json',result)
    save(output/'RESULT.json',{k:v for k,v in result.items()if k not in ('tasks','work','reduction')})
    print(json.dumps(ref(output/'CANONICAL_MAP.json')))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--output',type=Path,default=RAW/'attempt_001');args=a.parse_args()
    try:main(args.output)
    except BaseException as exc:
        if args.output.exists()and not(args.output/'FAILURE.json').exists():save(args.output/'FAILURE.json',dict(type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc(),source=ref(__file__)))
        raise
