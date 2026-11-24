"""037 exact private native inputs, frozen edit choice and owned QA launches."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
RAW=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/native').resolve()
BLENDER=Path('D:/Tools/blender5.2/blender.exe')
BLENDER_SHA='284f4041f98e113f3dc10654a7193ffaaa9bfdfec8b87fa116620a48b5f6d4cb'
ASSEMBLY_REF='96fce78b98cb749885792112e039a406744d282b:verification/m4_surface_scan_001/qualification/assembly.blend'
ASSEMBLY_SHA='7f6452d1d706a9f2db31126eb3aa7d08622e37a28abb9610992006bad5f5ad66'
D48_SHA='8729d98bcbcc774b36b69e7df73ac48c5ec09553df27e55bb24b6fbce28bc431'
D48_PRIOR=Path('D:/HumanEye/runs/M6-036-POST032-PROFILE/slots/d48_A_01/D48')


def artifact(path):
    path=Path(path).resolve(strict=True)
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return {'path':str(path),'bytes':path.stat().st_size,'sha256':digest}


def write(path,doc=None,*,raw=None):
    path=Path(path).resolve();assert path.is_relative_to(RAW)
    path.parent.mkdir(parents=True,exist_ok=True)
    if raw is None:raw=json.dumps(doc,indent=2,ensure_ascii=False,allow_nan=False).encode()+b'\n'
    if path.exists():assert path.read_bytes()==raw,('retained native output differs',path)
    else:
        with path.open('xb') as stream:stream.write(raw)
    return artifact(path)


def checked(ref):
    now=artifact(ref['path']);assert all(now[key]==ref[key] for key in ('bytes','sha256'))
    return now


def select_d48():
    r=json.loads((D48_PRIOR/'RESULT.json').read_bytes());assert r['status']=='pass'
    inp=json.loads((D48_PRIOR/'INPUT.json').read_bytes());checked(inp['terminal']);checked(inp['asset'])
    assert inp['asset']['sha256']==D48_SHA
    archived=json.loads(Path(inp['terminal']['path']).read_bytes())
    by_id={'blender:'+hashlib.sha256(json.dumps(['',row['name']],sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest():row['name'] for row in archived['objects']}
    assert len(by_id)==48
    focal=r['rows'][0]['result']['focal'];assert by_id[focal['id']]==focal['name']=='Target'
    audit=[json.loads(line) for line in (D48_PRIOR/'client/AUDIT.jsonl').read_bytes().splitlines() if line]
    cold=[row for row in audit if row.get('event')=='observe' and row.get('task_work',{}).get('kernel_calls')==47]
    assert len(cold)==1
    rows=[]
    for oid,row in cold[0]['task_work']['pairs'].items():
        name=by_id[oid];count=row['surface_work']['narrow_phase_pairs']
        assert type(count) is int and count>=0
        rows.append({'name':name,'object_id':oid,'narrow_phase_pairs':count})
    assert len(rows)==47 and 'Target' not in [r['name'] for r in rows]
    rows.sort(key=lambda row:(-row['narrow_phase_pairs'],row['name']))
    tied=[row for row in rows if row['narrow_phase_pairs']==rows[0]['narrow_phase_pairs']]
    result={'status':'pass','rule':'highest actual cold narrow_phase_pairs; equal maxima use original native name ascending',
        'selected':rows[0],'max_count_unambiguous':len(tied)==1,'ties':tied,'all_candidates':rows,
        'source_refs':{key:artifact(path) for key,path in {'audit':D48_PRIOR/'client/AUDIT.jsonl',
            'verified_result':D48_PRIOR/'RESULT.json','prior_input':D48_PRIOR/'INPUT.json',
            'archived_initial':inp['terminal']['path']}.items()},'asset':inp['asset'],
        'edit':{'world_axis':'Z','numerator':1,'denominator':1024},'before_any_037_write':True}
    assert result['max_count_unambiguous']
    return result


def prepare():
    marker=RAW/'PLAN.json'
    if marker.exists():
        doc=json.loads(marker.read_bytes())
        for ref in doc['sources'].values():checked(ref)
        return artifact(marker)
    assembly=subprocess.check_output(['git','show',ASSEMBLY_REF],cwd=ROOT)
    assert hashlib.sha256(assembly).hexdigest()==ASSEMBLY_SHA
    assembly_ref=write(RAW/'input/assembly_original.blend',raw=assembly)
    selection=select_d48()
    selection_ref=write(RAW/'D48_EDIT_SELECTION.json',selection)
    d48=Path(selection['asset']['path']).read_bytes();assert hashlib.sha256(d48).hexdigest()==D48_SHA
    d48_ref=write(RAW/'input/D48_original.blend',raw=d48)
    binary=artifact(BLENDER);assert binary['sha256']==BLENDER_SHA
    operations={
        'assembly_rotate':{'action':'rotate','input':assembly_ref['path'],'directory':'assembly/rotated',
            'names':['Obj_014','Obj_003'],'degrees':30,'output_blend':'assembly/rotated/model.blend'},
        'assembly_rotated_read':{'action':'capture','input':'assembly/rotated/model.blend','directory':'assembly/rotated/fresh_read',
            'writer':'assembly_rotate'},
        'assembly_edit':{'action':'translate','input':'assembly/rotated/model.blend','directory':'assembly/edited',
            'names':['Obj_014'],'delta_numerator':1,'delta_denominator':4096,'output_blend':'assembly/edited/model.blend'},
        'assembly_edited_read':{'action':'capture','input':'assembly/edited/model.blend','directory':'assembly/edited/fresh_read',
            'writer':'assembly_edit'},
        'd48_base_read':{'action':'capture','input':d48_ref['path'],'directory':'D48/base'},
        'd48_edit':{'action':'translate','input':d48_ref['path'],'directory':'D48/edited',
            'names':[selection['selected']['name']],'delta_numerator':1,'delta_denominator':1024,'output_blend':'D48/edited/model.blend'},
        'd48_edited_read':{'action':'capture','input':'D48/edited/model.blend','directory':'D48/edited/fresh_read','writer':'d48_edit'},
    }
    return write(marker,{'status':'frozen','cycle_id':'M6-037-BVH-DIRECTIONAL-BOUND','sources':{
        'assembly':assembly_ref,'D48':d48_ref,'Blender':binary,'worker':artifact(HERE/'native_worker.py'),
        'controller':artifact(__file__),'edit_selection':selection_ref},
        'assembly_git_ref':ASSEMBLY_REF,'operations':operations,'no_alternate_angle_or_object':True,
        'NPZ':'per actual object oNNNN_(native|evaluated)_vertices[_world_m]_f64; triangles_i64; triangle_polygons_i64; native loops/edges/sourceIDs; object_manifest_json_utf8',
        'inputs_are_owned_private_copies':True,'Blender_started':False})


def scene_stable(doc):
    return {'scene':doc['scene'],'objects':[{key:row[key] for key in (
        'name','name_full','object_id','source_object_index','matrix_world','native_matrix_world','native','evaluated')}
        for row in doc['objects']]}


def validate_npz(snapshot,path):
    with np.load(path,allow_pickle=False) as archive:
        manifest=json.loads(archive['object_manifest_json_utf8'].tobytes())
        assert len(manifest)==len(snapshot['objects'])
        for row,obj in zip(manifest,snapshot['objects'],strict=True):
            assert row['name']==obj['name'] and row['object_id']==obj['object_id']
            prefix=row['prefix'];assert np.array_equal(archive[prefix+'_matrix_world_f64'],np.asarray(obj['matrix_world'],dtype='<f8'))
            for kind in ('native','evaluated'):
                for key in ('vertices','vertices_world_m'):
                    assert archive[prefix+'_'+kind+'_'+key+'_f64'].tobytes()==np.asarray(obj[kind][key],dtype='<f8').tobytes()
                for key in ('triangles','triangle_polygons','source_vertex_ids','source_triangle_ids',
                            'polygon_loop_start','polygon_loop_total','loop_vertex_indices','edges'):
                    assert np.array_equal(archive[prefix+'_'+kind+'_'+key+'_i64'],np.asarray(obj[kind][key],dtype='<i8'))


def run(name,window_path):
    from native_window import process_check
    plan=json.loads(Path(prepare()['path']).read_bytes());op=plan['operations'][name]
    for ref in plan['sources'].values():checked(ref)
    directory=RAW/op['directory'];directory.mkdir(parents=True,exist_ok=True)
    complete=directory/'LAUNCH_RECEIPT.json'
    if complete.exists():
        old=json.loads(complete.read_bytes())
        for ref in old['outputs'].values():checked(ref)
        return artifact(complete)
    assert not (directory/'RUNNING.json').exists(),'ambiguous/unfinished owned job must not be replayed'
    window=json.loads(Path(window_path).read_bytes())
    assert window['status']=='available' and window['cycle_id']=='M6-037-BVH-DIRECTIONAL-BOUND'
    assert time.time()-window['checked_unix_s']<300
    before=process_check();assert not before['conflicting_processes']
    source=Path(op['input']);source=source if source.is_absolute() else RAW/source
    input_ref=artifact(source)
    output=RAW/op['output_blend'] if 'output_blend' in op else None
    if output is not None:assert not output.exists(),'actual write is retained; never blindly repeat a completed save'
    job={**{key:value for key,value in op.items() if key not in ('input','directory','writer')},
        'input':input_ref,'snapshot':str(directory/'CAPTURE.json'),'npz':str(directory/'ARRAYS.npz'),
        'worker_receipt':str(directory/'WORKER_RECEIPT.json')}
    if output is not None:job.update(output_blend=str(output),before_snapshot=str(directory/'BEFORE.json'))
    job_ref=write(directory/'JOB.json',job)
    write(directory/'RUNNING.json',{'window':artifact(window_path),'job':job_ref,'before_processes':before})
    args=[str(BLENDER),'--factory-startup','--disable-autoexec','--background',str(source),
        '--python-exit-code','1','--python',str(HERE/'native_worker.py'),'--',job_ref['path']]
    started,cpu=time.perf_counter_ns(),time.process_time_ns()
    with (directory/'STDOUT.txt').open('xb') as stdout,(directory/'STDERR.txt').open('xb') as stderr:
        process=subprocess.Popen(args,cwd=directory,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        write(directory/'SPAWN.json',{'pid':process.pid,'command':args,'input':input_ref,'started_ns':started})
        try:code=process.wait(timeout=120)
        except BaseException:
            if process.poll() is None:process.kill();process.wait(timeout=15)
            write(directory/'FAILED_CLOSE.json',{'pid':process.pid,'exit_code':process.returncode,'owned_Popen_only':True})
            raise
    after=process_check()
    write(directory/'EXIT.json',{'pid':process.pid,'exit_code':code,'reaped':process.poll() is not None,
        'after_processes':after,'wall_ns':time.perf_counter_ns()-started})
    assert code==0,(directory/'STDERR.txt').read_text(encoding='utf8')
    assert not after['conflicting_processes'] and not any(row['pid']==process.pid for row in after['all_Blender'])
    worker=json.loads((directory/'WORKER_RECEIPT.json').read_bytes());assert worker['status']=='pass' and worker['pid']==process.pid
    for ref in (worker['snapshot'],worker['npz']):checked(ref)
    snapshot=json.loads((directory/'CAPTURE.json').read_bytes());validate_npz(snapshot,directory/'ARRAYS.npz')
    assert snapshot['source']['blend']['sha256']==(worker['output_blend']['sha256'] if output else input_ref['sha256'])
    reopened=None
    if op.get('writer'):
        prior=plan['operations'][op['writer']];writer=json.loads((RAW/prior['directory']/'WORKER_RECEIPT.json').read_bytes())
        assert writer['pid']!=process.pid and worker['input']==writer['output_blend']
        previous=json.loads(Path(writer['snapshot']['path']).read_bytes());assert scene_stable(snapshot)==scene_stable(previous)
        reopened={'writer_receipt':artifact(RAW/prior['directory']/'WORKER_RECEIPT.json'),
            'writer_PID':writer['pid'],'reader_PID':process.pid,'independent_process':True,'exact_full_native_scene_match':True}
    outputs={'snapshot':artifact(directory/'CAPTURE.json'),'npz':artifact(directory/'ARRAYS.npz'),
        'worker':artifact(directory/'WORKER_RECEIPT.json'),'exit':artifact(directory/'EXIT.json')}
    if output:outputs['saved_blend']=artifact(output)
    return write(complete,{'status':'pass','name':name,'job':job_ref,'window':artifact(window_path),
        'pid':process.pid,'exit_code':code,'outputs':outputs,'fresh_reopen':reopened,
        'npz_exact_JSON_native_rows':True,'input_file_unchanged':checked(input_ref)==input_ref,
        'wall_ns':time.perf_counter_ns()-started,'parent_CPU_ns':time.process_time_ns()-cpu,'Blender_processes':1})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('prepare','run'))
    parser.add_argument('--name');parser.add_argument('--window',type=Path)
    args=parser.parse_args()
    print(json.dumps(prepare() if args.action=='prepare' else run(args.name,args.window)))
