"""Surface coverage after two measured looks. Coverage predictions grant no material credit."""
from collections import defaultdict
from math import dist, fsum
import numpy as np

def address(p):return p['yaw'],*p['pixel_rc']
def physical(p):return p['source_object_id'],str(p['source_uid']),int(p['triangle']),*p['xyz_world']
def samples(g):return [*g['witnesses'],*g['cross_view_witnesses']]
def elect(options,old_cent,old_patch,visited,weights):
 if old_patch is None or old_cent is None:return None,[]
 incumbent=set(old_patch)-visited;result=[]
 for ordinal,pc in options:
  if pc is None:continue
  ids=set(pc)-visited
  c={'ordinal':ordinal,'incumbent_anchor_preserved':old_cent in visited or old_cent in pc,
     'old_new_sites':len(incumbent),'challenger_new_sites':len(ids),'sacrificed_sites':len(incumbent-ids),
     'added_sites':len(ids-incumbent),'new_site_area_weight':fsum(weights[i] for i in sorted(ids))}
  c['dominates']=c['incumbent_anchor_preserved'] and not c['sacrificed_sites'] and c['added_sites']>0
  result.append(c)
 possible=[x for x in result if x['dominates']]
 return (max(possible,key=lambda x:(x['new_site_area_weight'],x['challenger_new_sites'],-x['ordinal']))['ordinal'] if possible else None),result

def policy(pool,pl,prefix,record,domain,exact_center,verify):
 # All inputs are available when the third view is requested. 'prefix' contains only returned first layers.
 views=pool['camera'];gs=pool['groups'];inc=pl[2].get('reference')
 if inc is None:return {'reason':'unknown_incumbent','winner':None,'rows':[],'preselection_rays':0}
 verify(inc,record);instances={};members=[];byadr=defaultdict(set);byface=defaultdict(set);sigs=[];pitch={};faces={};coordinates={}
 def register(p):
  verify(p,record);key=physical(p);idx=instances.get(key)
  if idx is None:idx=len(instances);instances[key]=idx;sigs.append(key);faces[idx]=p['triangle'];byface[p['triangle']].add(idx);coordinates[idx]=p['xyz_world']
  byadr[address(p)].add(idx);sz=views[str(p['yaw'])]['world_step_per_pixel'];pitch[idx]=min(pitch.get(idx,sz),sz)
  return idx
 for g in gs:
  for w in samples(g):register(w)
  w,ok=exact_center(g)
  if w and ok:members.append((g,w))
 incumbent_id=register(inc);visited=set();nreads=0
 for look in prefix:
  for z in look:
   nreads+=1;face=z['triangle'];apitch=views[str(z['yaw'])]['world_step_per_pixel']
   for i in byface.get(face,()):
    if dist(coordinates[i],z['xyz_world'])<=min(apitch,pitch[i]):visited.add(i)
 v,f,_=record['geometry'];xyz=v[f];area=np.linalg.norm(np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]),axis=1)*.5
 weights={i:float(area[tf])/len(byface[tf]) for i,tf in faces.items()}
 offsets=[(0,0),*domain.support_offsets()[:domain.BUDGET['support_exact_rays_per_arm']]]
 footprints={};limits={};cost={'patch_builds':0,'face_box_tests':0,'local_faces':0,'budget_refusals':0}
 def footprint(w):
  k=address(w),physical(w)
  if k in footprints:return footprints[k]
  y,r,c=address(w);s=views[str(y)]['world_step_per_pixel'];ref=dict(w,meters_per_pixel=s)
  paths,work,status=domain.local_paths(record,ref)
  cost['patch_builds']+=1;cost['face_box_tests']+=work['topology_faces_under_test'];cost['local_faces']+=work['local_topology_faces']
  if status!='complete':
   cost['budget_refusals']+=1;footprints[k]=None;return None
  indices={i for dy,dx in offsets for i in byadr.get((y,r+dy,c+dx),()) if faces[i] in paths and max(abs(a-b) for a,b in zip(coordinates[i],w['xyz_world']))<=s*domain.BUDGET['support_scope_radius_px']}
  assert instances[physical(w)] in indices;footprints[k]=indices;return indices
 old=footprint(inc);options=[];foot_counts={};fixedkeys={tuple(z['original_region_key']) for z in pl if z.get('original_region_key') is not None};fixedpts={physical(z['reference']) for z in pl if z.get('reference') is not None}
 for g,w in members:
  if tuple(g['key']) in fixedkeys or physical(w) in fixedpts:continue
  val=footprint(w);n=g['ordinal'];options.append((n,val));foot_counts[n]=sorted(val) if val is not None else None
 win,records=elect(options,incumbent_id,old,visited,weights)
 return {'winner':win,'reason':'strict_coverage_superset' if win is not None else ('incumbent_topology_unknown' if old is None else 'no_strict_coverage_superset'),'eligible_options':len(options),'source_sites':sigs,'visited':sorted(visited),'prefix_sample_count':nreads,'old_center':incumbent_id,'old_footprint':sorted(old) if old is not None else None,'footprints':foot_counts,'rows':records,'cost':cost,'preselection_rays':0}
