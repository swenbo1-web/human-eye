"""Diagnostics-only verified private-copy adapter; normal production main and budgets."""
from __future__ import annotations
import builtins
from contextvars import ContextVar
from fractions import Fraction
import functools
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import sys
import time
import traceback

NOW=time.perf_counter_ns
ACTIVE=ContextVar('m6_pair_active',default=None)
PAIRS=[];STAGES=[];PACKETS=[];RANKS=[];ARRAYS={};ERRORS=[]

def serial(value):
    if isinstance(value,Fraction):return {'rational':str(value)}
    if type(value).__module__.startswith('numpy'):
        return value.tolist() if hasattr(value,'tolist')else value.item()
    if isinstance(value,dict):return {str(k):serial(v)for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [serial(v)for v in value]
    if type(value)in(str,int,float,bool)or value is None:return value
    return {'opaque_type':type(value).__module__+'.'+type(value).__qualname__}

def artifact(p):
    b=p.read_bytes();return dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest())

def save(p,x):
    with p.open('x',encoding='utf8',newline='\n')as f:json.dump(serial(x),f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')
    return artifact(p)

def mesh(mesh):
    import numpy as np
    oid=mesh.object_id;key=hashlib.sha256((str(oid)+str(id(mesh))).encode()).hexdigest()[:16]
    if key not in ARRAYS:
        ARRAYS[key]=(mesh.vertices,mesh.faces)
    return dict(object_id=oid,name=getattr(mesh,'name',None),array_key=key,vertices_count=len(mesh.vertices),faces_count=len(mesh.faces),
        vertices_f64_sha256=hashlib.sha256(np.asarray(mesh.vertices,dtype='<f8').tobytes()).hexdigest(),
        faces_i64_sha256=hashlib.sha256(np.asarray(mesh.faces,dtype='<i8').tobytes()).hexdigest(),
        vertices_readonly=not mesh.vertices.flags.writeable,faces_readonly=not mesh.faces.flags.writeable)

def native(module,pair,best):
    current=ACTIVE.get()
    if current is not None:
        current.setdefault('native_tree_returns',[]).append(dict(module=module,native_pair=pair,integer_best=best,
            integer_distance_numerator=best[0]if best else None,integer_distance_denominator=best[1]if best else None))

def wrap_stage(module,name,kind):
    if not hasattr(module,name):return
    original=getattr(module,name)
    @functools.wraps(original)
    def wrapped(*args,**kwargs):
        start=NOW();error=None;value=None
        try:
            value=original(*args,**kwargs)
            return value
        except BaseException as exc:
            error=type(exc).__name__+': '+str(exc);raise
        finally:
            end=NOW();active=ACTIVE.get()
            row=dict(module=module.__name__,function=name,kind=kind,start_ns=start,end_ns=end,inclusive_ns=end-start,
                task_id=active.get('task_id')if active else None,error=error)
            STAGES.append(row)
            if active is not None and value is not None:
                if name=='_integer_frame':active['integer_frame']=dict(origin=value[0],factor=value[1])
                if name=='_pair_from_mesh_cache':active['integer_frame']=dict(origin=value[2],factor=value[3])
                if name=='_publish_points':
                    active['integer_witness']=dict(points=args[0],origin=args[1],factor=args[2])
                    active['publication_return']=value
            if kind=='capture'and isinstance(value,dict):PACKETS.append(dict(stage=row,packet=value))
            if name=='_rank_surface_results'and isinstance(value,dict):RANKS.append(dict(stage=row,result=value))
    setattr(module,name,wrapped)

def install():
    import human_eye_plugin.task_query as tq
    import human_eye_plugin.surface_proximity as sp
    import human_eye_plugin._surface_proximity_032 as old
    import human_eye_plugin.auto_router as auto
    import human_eye_plugin.surface_scan as scan
    import human_eye_plugin.blender_mcp_host as host
    original=sp.measure_surface_proximity
    @functools.wraps(original)
    def measure(left,right,checkpoint,**kwargs):
        row=dict(task_id=f'pair_{len(PAIRS)+1:04d}',ordinal=len(PAIRS),left_ref=left,right_ref=right,
            raw_options=dict(kwargs),original_checkpoint_type=type(checkpoint).__qualname__,start_ns=NOW())
        row['entry_option_state']={k:({'type':type(v).__qualname__,'keys_at_entry':list(v.keys()),
            'sealed_query_meshes':v.get('__sealed_query_meshes__')}if isinstance(v,dict)else serial(v))for k,v in kwargs.items()}
        import human_eye_plugin.live_service as live
        budget=live._REQUEST_BUDGET.get()
        row['original_request_budget']={k:v for k,v in budget.items()if k in ('deadline','started','seconds','request_id')} if isinstance(budget,dict)else None
        token=ACTIVE.set(row);value=None;error=None
        try:
            value=original(left,right,checkpoint,**kwargs);return value
        except BaseException as exc:
            error=type(exc).__name__+': '+str(exc);raise
        finally:
            row.update(end_ns=NOW(),result=value,error=error);row['wall_ns']=row['end_ns']-row['start_ns']
            ACTIVE.reset(token);PAIRS.append(row)
    sp.measure_surface_proximity=tq.measure_surface_proximity=measure
    for module in (sp,old):
        for name in ('_admit','_integer_frame','_pair_from_mesh_cache','_distance_roots','_nearest','_nearest_tree','_nearest_linear','_publish_points','_exact_distance_key','_witness_triangle_provenance'):
            wrap_stage(module,name,'solver_stage')
    wrap_stage(auto,'_validated_scene','validation_normalization')
    wrap_stage(tq,'_rank_surface_results','rank_merge')
    for name in ('surface_nearest_result','task_result'):wrap_stage(tq,name,'reducer')
    wrap_stage(scan,'surface_scan_result','reducer')
    for name in ('capture_nearest_candidates','capture_surface_scan','capture_task_scene'):
        wrap_stage(host.BlenderMCPHost,name,'capture')
    builtins._M6_PAIR_NATIVE_RETURN=native

def main():
    entry=Path(sys.argv[1]).resolve();args=sys.argv[2:];config=Path(args[args.index('--config')+1]).resolve();folder=config.parent/'DIAGNOSTIC'
    folder.mkdir();spec=importlib.util.spec_from_file_location('_m6_verified_diagnostic_entry',entry);boot=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=boot;spec.loader.exec_module(boot)
    proof=boot.validate_binding(expected_python=sys.executable);sys.path.insert(0,proof['module_root']);identity,origins=boot.verify_imported_runtime(proof)
    install();boot.verify_imported_runtime(proof)
    import human_eye_plugin.production_server as prod
    status=None
    try:
        assert args[0]=='serve';status=prod.main(args[1:]);return status
    except BaseException:
        ERRORS.append(traceback.format_exc());raise
    finally:
        boot.verify_imported_runtime(proof)
        import numpy as np
        tasks=[]
        for row in PAIRS:
            left,right=mesh(row.pop('left_ref')),mesh(row.pop('right_ref'));options=row.pop('raw_options');descriptors={k:serial(v)for k,v in options.items()}
            actual={k:v for k,v in options.items()if type(v)in(str,int,float,bool)or v is None}
            row.update(left=left,right=right,options=actual,original_options_descriptor=descriptors,
                expected_result=row.pop('result'),native_pair_scope='actual tree terminal best_pair; no added witness request or charged source checks')
            tasks.append(row)
        arrays={}
        for key,(vertices,faces)in ARRAYS.items():arrays[key+'_vertices']=np.asarray(vertices,dtype='<f8');arrays[key+'_faces']=np.asarray(faces,dtype='<i8')
        np.savez(folder/'ARRAYS.npz',**arrays)
        packet_refs=[]
        for i,row in enumerate(PACKETS,1):packet_refs.append(save(folder/f'PACKET_{i:03d}.json',row))
        save(folder/'PAIR_BUNDLE.json',dict(schema='m6-r3-pair-parallel-actual-solver-feed-v1',status='closed',tasks=tasks,arrays=artifact(folder/'ARRAYS.npz'),
            ranks=RANKS,stages=STAGES,packets=packet_refs,identity=identity,proof=proof,adapter=artifact(Path(__file__).resolve()),
            diagnostic_only=True,original_main_status=status,errors=ERRORS,original_budget_s=30,clocks='perf_counter_ns',
            timing_semantics='Nested inclusive spans never summed; pair window excludes EOF serialization and mesh hashing',
            mesh_cache='Original object passed unchanged; only serializable semantic options replayable. Opaque cache retained as descriptor, not fabricated None.'))

if __name__=='__main__':raise SystemExit(main())
