"""038 archive discovery: original complete scenes, acquisition rules only.

No solver, benchmark, candidate, Blender or mutable product import. Original
032 bound/witness helper function bytes are extracted with AST. A derived box
is explicitly labeled as exact archived local-extrema enclosure, rather than
an observation of Blender's bound_box API in this batch.
"""
from __future__ import annotations
import ast
from fractions import Fraction
import hashlib
import itertools
import json
import math
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OUT=Path('D:/HumanEye/runs/M6-038-NEAREST-WINDOWS-SPAWN/archive')
PRODUCT='6c93f2375d1073b33e721a168f1fcf610ac6dbdc'
HOST=Path('D:/he_m3_bvh032_private_654c1f69/.human-eye/releases/9.7.2+b32g/site-packages/human_eye_plugin/blender_host.py')
ARCHIVE=Path('D:/HumanEye/runs/archive')
SCENES={
 'assembly24':Path('D:/HumanEye/runs/M6-037-BVH-DIRECTIONAL-BOUND/native/assembly/rotated/BEFORE.json'),
 'assembly28':ARCHIVE/'he_m4_assembly_cross_asset_product_native_001/slots/P1/TERMINAL_SOURCE.json',
 'dense_micro21':ARCHIVE/'he_perf050_dense_micro_surface_holdout_001/slots/QP/TERMINAL_SOURCE.json',
 'dense_panel14':ARCHIVE/'he_m4_dense_panel_sweep_001/slots/QP/TERMINAL_SOURCE.json',
 'cross_scale21':ARCHIVE/'he_m4_cross_scale_global_index_reuse_001/slots/A1/TERMINAL_SOURCE.json',
}

def artifact(path):
 p=Path(path).resolve(strict=True);data=p.read_bytes()
 return {'path':str(p),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}

def read(path):return json.loads(Path(path).read_bytes())

def save(path,value):
 path=Path(path).resolve();assert path.is_relative_to(OUT.resolve());path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('x',encoding='utf8',newline='\n')as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
 return artifact(path)

def helpers():
 raw=HOST.read_bytes();git=subprocess.check_output(['git','show',PRODUCT+':human_eye_plugin/blender_host.py'],cwd=ROOT)
 assert raw==git
 tree=ast.parse(raw);names={'_acquisition_bounds','_acquisition_lower','_acquisition_upper','_acquisition_witness'}
 nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef)and n.name in names]
 assert {n.name for n in nodes}==names
 ns={'math':math};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(HOST),'exec'),ns)
 return ns

def objects(doc):
 result=[];source=doc['source'];assert source['scale_length']==1.
 for obj in doc['objects']:
  ev=obj.get('evaluated',obj);vertices=ev.get('vertices',ev.get('vertices_local'));world=ev.get('vertices_world_m')
  polygons=ev.get('polygons');faces=ev.get('triangles',ev.get('faces'))
  if polygons is None:polygons=faces
  assert vertices and faces and world
  assert all(len(p)==3 and all(math.isfinite(v)for v in p)for p in vertices+world)
  matrix=obj['matrix_world'];projected=[[sum(matrix[r][c]*p[c]for c in range(3))+matrix[r][3]for r in range(3)]for p in vertices]
  assert projected==world
  loops=[];ps=[]
  for p in polygons:
   if isinstance(p,dict):p=p['vertices']
   ps.append(SimpleNamespace(loop_start=len(loops),loop_total=len(p)))
   loops.extend(SimpleNamespace(vertex_index=i)for i in p)
  data=SimpleNamespace(vertices=[SimpleNamespace(co=p)for p in vertices],polygons=ps,loops=loops)
  extrema=[(min(p[k]for p in vertices),max(p[k]for p in vertices))for k in range(3)]
  result.append({'name':obj['name'],'object_id':obj.get('object_id'),'vertices':len(vertices),'triangles':len(faces),
   'polygons':len(ps),'all_native_polygons_triangular':all(p.loop_total==3 for p in ps),
   'matrix':matrix,'data':data,'corners':list(itertools.product(*extrema)),
   'native_guards':{k:obj.get(k)for k in ['parent','modifiers','visible_get','instance_id']}})
 return result

def screen(doc,ns):
 rows=objects(doc)
 for row in rows:
  row['bounds']=ns['_acquisition_bounds'](row['corners'],row['matrix'],1.)
  row['witness']=ns['_acquisition_witness'](row['data'],row['matrix'],1.)
 results=[]
 for focal in rows:
  upper,seed=math.inf,None
  for candidate in rows:
   if candidate is focal:continue
   if focal['witness']and candidate['witness']:
    for a in focal['witness']['triangle_world_m']:
     for b in candidate['witness']['triangle_world_m']:
      value=ns['_acquisition_upper'](a,b)
      if value<upper:upper,seed=value,candidate['name']
  pair_rows=[]
  for candidate in rows:
   if candidate is focal:continue
   lower=ns['_acquisition_lower'](focal['bounds'],candidate['bounds'])
   excluded=candidate['name']!=seed and candidate['witness']is not None and lower>upper
   pair_rows.append({'name':candidate['name'],'native_triangles':candidate['triangles'],'lower':lower,
                    'retained':not excluded,'primitive_pair_domain':focal['triangles']*candidate['triangles']})
  results.append({'focal':focal['name'],'focal_triangles':focal['triangles'],'directory_candidates':len(rows)-1,
   'first_face_real_vertex_L1_upper_m':upper if math.isfinite(upper)else None,'seed':seed,
   'retained_candidates':sum(p['retained']for p in pair_rows),'pairs':pair_rows})
 return {'objects':[{k:v for k,v in row.items()if k not in ['data','corners','witness']}for row in rows],
         'all_native_triangles':all(r['all_native_polygons_triangular']for r in rows),
         'focals':results,'role':'acquisition admission screening only; not M3 validity, solver obligation, workload or timing qualification'}

def run():
 start=time.perf_counter();OUT.mkdir(parents=True,exist_ok=True)
 plan=save(OUT/'SCREEN_PLAN.json',{'source':artifact(__file__),'host':artifact(HOST),'product_git':PRODUCT,
  'scenes':{k:artifact(v)for k,v in SCENES.items()},'focal_screen_rule':'all original native names, acquisition metadata only, no solver or timing; report all outcomes',
  'bounds_provenance':'exact full archived local vertex extrema transformed by original outward acquisition helper; not a new Blender bound_box API observation',
  'candidate_imports':0,'Blender':0,'synthetic_objects':0})
 ns=helpers();results={}
 for name,path in SCENES.items():
  results[name]=screen(read(path),ns)
 return save(OUT/'SCREEN.json',{'status':'pass','plan':plan,'scenes':results,'wall_s':time.perf_counter()-start,
   'Blender':0,'candidate_imports':0,'solver_calls':0})

if __name__=='__main__':print(json.dumps(run()))
