"""Freeze and independently qualify the sole original assembly24 global case.

The historical Obj_014 focal is fixed before any worker timing. This is a
complete-archive reconstruction, not a historical global-nearest invocation.
Only acquisition helper AST and the independent 029 Fraction oracle execute.
"""
from fractions import Fraction as Q
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
OUT=Path('D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/archive')
spec=importlib.util.spec_from_file_location('_038_archive_search',HERE/'archive_search.py')
search=importlib.util.module_from_spec(spec);sys.modules[spec.name]=search;spec.loader.exec_module(search)
QUAL=ROOT/'verification/m4_surface_scan_001/qualification'
ACTUAL=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/native/assembly/rotated/BEFORE.json')
ORACLE=ROOT/'verification/m6_bvh_witness_projection_029/oracle.py'
ORACLE_SHA='eb64ddf535747c05c3c26589b84a62f689a13de668cbdccfa2fe86e3c1b8a04d'
FOCAL='Obj_014'

def packed(rows,fmt):return hashlib.sha256(b''.join(struct.pack(fmt,*r)for r in rows)).hexdigest()
def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def exact(v):
 if isinstance(v,Q):return str(v)
 if isinstance(v,dict):return{k:exact(x)for k,x in v.items()if k!='hulls'}
 if isinstance(v,(list,tuple)):return[exact(x)for x in v]
 return v
def save(path,value):return search.save(path,exact(value))

def freeze():
 asset=search.artifact(QUAL/'assembly.blend');assert asset['sha256']=='7f6452d1d706a9f2db31126eb3aa7d08622e37a28abb9610992006bad5f5ad66'
 git=subprocess.check_output(['git','show','96fce78b98cb749885792112e039a406744d282b:verification/m4_surface_scan_001/qualification/assembly.blend'],cwd=ROOT)
 assert hashlib.sha256(git).hexdigest()==asset['sha256']
 actual=search.read(ACTUAL);old=search.read(QUAL/'BASE_SNAPSHOT.json');old_rows={o['name']:o for o in old['objects']}
 assert len(old_rows)==len(actual['objects'])==24
 ns=search.helpers();rows=search.objects(actual)
 by_name={r['name']:r for r in rows};audit=[]
 for obj in actual['objects']:
  source=old_rows[obj['name']];ev=obj['evaluated'];row=by_name[obj['name']]
  assert obj['matrix_world']==source['matrix_world']
  assert packed(ev['vertices'],'<3d')==packed(source['vertices_local'],'<3d')
  assert packed(ev['vertices_world_m'],'<3d')==packed(source['vertices_world'],'<3d')
  assert ev['triangles']==source['triangles']
  assert source['parent']is None and source['constraints']==source['modifiers']==[]
  assert not source['animation_present']and not source['shape_keys_present']and not source['hidden_viewport']
  assert set(map(tuple,source['evaluated_bound_box_local']))==set(row['corners'])
  observed=ns['_acquisition_bounds'](source['evaluated_bound_box_local'],source['matrix_world'],1.)
  derived=ns['_acquisition_bounds'](row['corners'],row['matrix'],1.)
  assert observed==derived and observed is not None
  assert all(all(observed[0][k]<=p[k]<=observed[1][k]for k in range(3))for p in ev['vertices_world_m'])
  audit.append({'name':obj['name'],'object_id':obj['object_id'],'vertices':len(ev['vertices']),
    'triangles':len(ev['triangles']),'local_f64_sha256':packed(ev['vertices'],'<3d'),
    'world_f64_sha256':packed(ev['vertices_world_m'],'<3d'),'native_tri_i64_sha256':packed(ev['triangles'],'<3q'),
    'actual_evaluated_bound_box_local':source['evaluated_bound_box_local'],'outward_bounds_world_m':observed,
    'static_guards_exported_pass':True})
 screen=search.screen(actual,ns);assert screen['all_native_triangles']
 focal=next(r for r in screen['focals']if r['focal']==FOCAL)
 assert focal['directory_candidates']==23 and focal['retained_candidates']==10 and focal['seed']=='Obj_013'
 retained=[r['name']for r in focal['pairs']if r['retained']]
 order=sorted(retained,key=lambda name:by_name[name]['object_id'])
 wire_path=ROOT/'verification/m6_bounded_surface_scan_027/private/inputs/BASE_WIRE_RESPONSE.bin'
 wire=search.read(wire_path);assert wire['status']=='success'and wire['result']['executed']
 wrapped=json.loads(wire['result']['result'].split('HUMAN_EYE_BLENDER_MCP:',1)[1]);capture=wrapped['result']['capture']
 assert not capture['scope_issues']and len(capture['coverage'])==24
 assert {r['name']for r in capture['coverage']}==set(old_rows)
 assert all(r['source_status']=='supported'and r['source_mode']=='evaluated_static'for r in capture['coverage'])
 for name in old_rows:
  assert by_name[name]['all_native_polygons_triangular']
 refs={'actual_native_original':search.artifact(ACTUAL),'original_bound_box_and_guards':search.artifact(QUAL/'BASE_SNAPSHOT.json'),
  'original_independent_truth':search.artifact(QUAL/'BASE_TRUTH.json'),'original_asset':asset,
  'historical_scan_source_qualification_wire':search.artifact(wire_path),'host':search.artifact(search.HOST),
  'independent_Fraction_source':search.artifact(ORACLE)}
 assert refs['independent_Fraction_source']['sha256']==ORACLE_SHA
 return save(OUT/'ASSEMBLY_FROZEN.json',{'schema':'m6-038-independent-assembly-input-v1','status':'frozen',
  'category':'complete_existing_original_native_archive_reconstructed_global_acquisition',
  'historical_global_call_claimed':False,'original_asset_git':'96fce78b98cb749885792112e039a406744d282b',
  'target':FOCAL,'selection_rule':'the already historical Obj_014 focal, fixed by root before S1 or any worker count timing; no replacement',
  'source_refs':refs,'source_script':search.artifact(__file__),'archive_search_source':search.artifact(search.__file__),
  'objects':audit,'original_scene_object_order':[o['name']for o in actual['objects']],
  'acquisition':focal,'original_sorted_ID_solve_order':order,
  'unchanged_from_original_world':True,'renamed_swapped_copied_or_added_objects':0,
  'Blender':0,'candidate_imports':0,'solver_calls_before_freeze':0,
  'concurrency_qualification':'not claimed; 4 independently valid misses is distinct from a legal concurrent window of 4'})

def qualify():
 if not(OUT/'ASSEMBLY_FROZEN.json').exists():freeze()
 start,cpu=time.perf_counter(),time.process_time();manifest=search.read(OUT/'ASSEMBLY_FROZEN.json')
 for ref in manifest['source_refs'].values():assert search.artifact(ref['path'])==ref
 spec=importlib.util.spec_from_file_location('_038_independent_fraction029',ORACLE);solver=importlib.util.module_from_spec(spec)
 sys.modules[spec.name]=solver;spec.loader.exec_module(solver)
 actual=search.read(ACTUAL);table={o['name']:o for o in actual['objects']}
 left=SimpleNamespace(vertices=table[FOCAL]['evaluated']['vertices_world_m'],faces=table[FOCAL]['evaluated']['triangles'])
 original_truth=search.read(QUAL/'BASE_TRUTH.json')
 history={frozenset((r['object_a'],r['object_b'])):r for r in original_truth['pairs']}
 rows=[]
 for name in manifest['original_sorted_ID_solve_order']:
  obj=table[name]['evaluated'];right=SimpleNamespace(vertices=obj['vertices_world_m'],faces=obj['triangles'])
  reference=solver.exhaustive(left,right,use_bounds=True)
  solver.validate_exact_witness(reference,reference['input_pair'],reference['one_independent_witness'],left,right)
  old=history[frozenset((FOCAL,name))]['exact_squared_distance_m2']
  assert reference['distance_squared']==Q(int(old['numerator']),int(old['denominator']))
  reference['correctly_rounded_distance_m']=solver.nearest_float_sqrt(reference['distance_squared'])
  reference['canonical_native_rows']=list(reference['input_pair'])
  ref=save(OUT/'assembly_truth'/f'{name}.json',{'status':'pass','pair':[FOCAL,name],'oracle':reference,
    'historical_exact_distance_reproduced':True})
  rows.append({'name':name,'object_id':table[name]['object_id'],'result':ref,'distance_squared':reference['distance_squared'],
    'distance_m':reference['correctly_rounded_distance_m'],'canonical_native_rows':reference['canonical_native_rows'],
    'full_pair_count':reference['full_pair_count'],'exact_feature_pairs':reference['exact_feature_pairs'],
    'strict_integer_AABB_proved_pairs':reference['independent_AABB_proved_pairs']})
  print(json.dumps({'independent_truth_pair':name,'complete':True,'full_pair_count':reference['full_pair_count']}),flush=True)
 best=min(row['distance_squared']for row in rows);winners=[r for r in rows if r['distance_squared']==best]
 excluded=[r for r in manifest['acquisition']['pairs']if not r['retained']]
 assert len(excluded)==13
 upper=Q(manifest['acquisition']['first_face_real_vertex_L1_upper_m']);assert best<=upper*upper
 assert all(Q(r['lower'])>upper for r in excluded)
 return save(OUT/'ASSEMBLY_TRUTH.json',{'schema':'m6-038-independent-global-assembly-truth-v1','status':'pass',
  'frozen_input':search.artifact(OUT/'ASSEMBLY_FROZEN.json'),'oracle_source':search.artifact(__file__),
  'directory_candidates':23,'host_retained_pairs':10,'strict_whole_source_bound_exclusions':13,
  'full_global_coverage':23,'retained_pair_truth':rows,'global_distance_squared':best,
  'global_distance_m':solver.nearest_float_sqrt(best),'nearest_names':[r['name']for r in winners],
  'nearest_object_ids':[r['object_id']for r in winners],
  'all_retained_exact_primitive_pair_coverage':sum(r['full_pair_count']for r in rows),
  'wall_s':time.perf_counter()-start,'CPU_s':time.process_time()-cpu,'Blender':0,'product_calls':0,'candidate_imports':0,
  'precision_miss_qualification':'all ten are independent exact source pairs; original A entry must separately verify valid/cached/bypass obligations one by one',
  'concurrency_qualification':'none; truth/admission metadata does not prove original future checkpoint or exception obligations'})

if __name__=='__main__':print(json.dumps(qualify()))
