"""Read-only independent D48 archive/identity and cache-expectation review."""
from fractions import Fraction as Q
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
spec=importlib.util.spec_from_file_location('_038_review_archive',HERE/'archive_search.py')
archive=importlib.util.module_from_spec(spec);sys.modules[spec.name]=archive;spec.loader.exec_module(archive)
RAW037=Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND')
PRODUCT=Path('D:/he_m3_bvh032_private_654c1f69/.human-eye/releases/9.7.2+b32g/site-packages/human_eye_plugin')

def packed(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()

def run():
 native_refs={name:archive.artifact(RAW037/'native'/rel)for name,rel in {
  'base':'D48/base/CAPTURE.json','edited':'D48/edited/fresh_read/CAPTURE.json',
  'reader':'D48/edited/fresh_read/LAUNCH_RECEIPT.json','selection':'D48_EDIT_SELECTION.json'}.items()}
 before=archive.read(native_refs['base']['path']);after=archive.read(native_refs['edited']['path'])
 a,b=({o['name']:o for o in doc['objects']}for doc in(before,after));assert set(a)==set(b)and len(a)==48
 selection=archive.read(native_refs['selection']['path']);assert selection['selected']['name']=='Near_038'
 changed=[]
 for name,old in a.items():
  new=b[name]
  for kind in('native','evaluated'):
   assert packed({k:v for k,v in old[kind].items()if k!='vertices_world_m'})==packed({k:v for k,v in new[kind].items()if k!='vertices_world_m'})
  if packed(old['matrix_world'])!=packed(new['matrix_world']):changed.append(name)
  if name!='Near_038':
   assert packed(old['native'])==packed(new['native'])and packed(old['evaluated'])==packed(new['evaluated'])
  else:
   for r in range(4):
    for c in range(4):assert Q(new['matrix_world'][r][c])-Q(old['matrix_world'][r][c])==(Q(1,1024)if(r,c)==(2,3)else 0)
 assert changed==['Near_038']
 reader=archive.read(native_refs['reader']['path']);assert reader['status']=='pass'and reader['fresh_reopen']['independent_process']
 assert reader['fresh_reopen']['writer_PID']!=reader['fresh_reopen']['reader_PID']
 assert reader['fresh_reopen']['exact_full_native_scene_match']
 truth_refs={name:archive.artifact(RAW037/'oracle'/name/'RESULT.json')for name in('d48_actual_cold','d48_actual_edited')}
 truths={name:archive.read(ref['path'])for name,ref in truth_refs.items()}
 for truth in truths.values():
  assert truth['status']=='pass'and truth['candidate_count']==47 and truth['strict_unique_global_winner']=='Peer_000'
  exact=truth['winner_fraction_oracle'];assert exact['full_pair_count']==3600
  assert exact['exact_feature_pairs']+exact['independent_AABB_proved_pairs']==3600
  assert exact['canonical_native_triangle_rows']==[14,36]
 assert truths['d48_actual_cold']['winner_fraction_oracle']['distance_squared']==truths['d48_actual_edited']['winner_fraction_oracle']['distance_squared']
 old_ref=archive.artifact('D:/HumanEye/runs/M6-036-POST032-PROFILE/slots/d48_A_01/D48/RESULT.json')
 observed=archive.read(old_ref['path']);counts={}
 for row in observed['rows']:
  rec=row['observe_records'];assert len(rec)==1
  counts[row['step']]=rec[0]['task_work']
 assert counts['cold']['kernel_calls']==47 and counts['cold']['cache_hits']==0
 assert counts['warm']['kernel_calls']==0 and counts['warm']['result_cache_hit']
 sources={}
 for file in('scene_cache.py','read_context.py','task_query.py','live_service.py'):
  path=PRODUCT/file;raw=path.read_bytes();git=subprocess.check_output(['git','show','6c93f237:human_eye_plugin/'+file],cwd=ROOT)
  assert raw==git;sources[file]=archive.artifact(path)
 return archive.save(archive.OUT/'D48_NATIVE_CACHE_REVIEW.json',{
  'schema':'m6-038-independent-D48-native-cache-review-v1','status':'pass','source':archive.artifact(__file__),
  'native_sources':native_refs,'truth_sources':truth_refs,'fixed_product_sources':sources,'old_actual_A_result':old_ref,
  'actual_only_changed_name':'Near_038','world_Z_delta_exact':'1/1024','full_directory_objects':48,
  'cold_and_edited_global_truth':'same unique Peer_000; exact Q2 and canonical native [14,36] revalidated',
  'actual_036_cold':{'kernel_calls':47,'pair_calls':47,'pair_cache_hits':0},
  'actual_036_natural_warm':{'kernel_calls':0,'result_cache_hit':True,'pair_LRU_accesses':0},
  'cache_source_facts':{
   'ReadContext_scene_cache_max_bytes':2097152,'SpatialSceneCache_default_max_measurements':256,
   'versioned_mesh_key':'(ReadContext selection key, object_id); selection includes entry, (instance_id,epoch,revision,selection_key), canonical query',
   'edit_version_change':'resets retained result/normalized selection but keeps measurement table; new version changes all bound pair keys',
   'unversioned_mesh_key':'full normalized mesh serialization including geometry, identity, axes, pivot, provenance',
   'pair_key_parameters':'algorithm task-surface-proximity-exact-world-rank-v3; source blender; world/metres; collision tolerance; retain_exact_rank true',
   'LRU':'actual hit promotes; valid encoded result writes and trims by bytes/items; unknown/exception do not memoize',
   'warm_zero_kernel_does_not_prove':'47 pair-cache hits, because upper result cache bypasses the pair loop'},
  'expectation_limits':{
   'versioned_legal_edit':'with unchanged 47 retained pairs and a new capture generation/version, expect 47 new keys/misses rather than 1; must verify actual packet and byte-LRU prefix',
   'unversioned_legal_edit':'one changed mesh can instead permit 46 same full-mesh keys only if identities/provenance and real retained LRU entries all survive; cannot assume',
   '038_counts':'not asserted before its original A preflight; exact source/key and all LRU writes/evictions are authoritative'},
  'Blender':0,'product_solver_calls':0,'candidate_imports':0})

if __name__=='__main__':print(json.dumps(run()))
