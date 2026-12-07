"""Compare authorized registered corresponding surfaces. m, right-handed rigid transforms, no ICP, landmarks or labels."""
import numpy as np,math
from collections import defaultdict
def fit(ref,now,idx,keep=.82):
 a=np.asarray(ref,dtype=np.float64);b=np.asarray(now,dtype=np.float64);use=np.asarray(idx);base=use.copy()
 for it in range(4):
  x=a[use];y=b[use];cx=x.mean(0);cy=y.mean(0);u,s,vt=np.linalg.svd((x-cx).T@(y-cy),full_matrices=False)
  if s[1]<=max(1e-15,1e-9*s[0]):raise ValueError('insufficient_independent_registration_axes')
  if np.linalg.det(u@vt)<0:u[:,-1]*=-1
  R=u@vt;t=cy-cx@R
  if it!=3:
   ds=np.linalg.norm(a[base]@R+t-b[base],axis=1);use=base[np.argsort(ds,kind='stable')[:max(4,math.ceil(keep*len(base)))]]
 return R,t
def split(n):
 # Coverage test vertices are never used in rigid fitting. Fixed hash of row index independent of geometry.
 ids=np.arange(n,dtype=np.uint64);h=(ids+1)*np.uint64(2654435761)%np.uint64(4294967291);order=np.argsort(h,kind='stable');n0=min(12000,max(4,round(.62*n)))
 if n<8:raise ValueError('too_few_corresponding_samples')
 return order[:n0],order[n0:n0+min(12000,n-n0)]
def displacement(v,c):
 fitset,test=split(len(v));R,t=fit(v,c,fitset);mapped=v@R+t
 return c-mapped,mapped,R,t,test
def pose(err,limit,test):
 within=np.linalg.norm(err[test],axis=1)<=2.5*limit[test]
 return {'held_out':len(test),'held_out_inlier':int(within.sum()),'held_out_fraction':float(within.mean()),'p50_residual_m':float(np.median(np.linalg.norm(err[test],axis=1))),'p90_residual_m':float(np.quantile(np.linalg.norm(err[test],axis=1),.9))}
def idscheck(cur,ref):
 if ref is None:return 'reference_missing'
 if not cur['lineage'] or cur['lineage']!=ref['lineage']:return 'reference_lineage_mismatch'
 if cur['units']!=ref['units'] or cur['units']!=1:return 'metric_units_not_registered'
 if len(cur['v'])!=len(ref['v']) or not np.array_equal(cur['f'],ref['f']) or not np.array_equal(cur['pol'],ref['pol']) or not np.array_equal(cur['loops'],ref['loops']):return 'ordered_topology_mismatch'
 if not cur['materials_known'] or not ref['materials_known'] or not np.array_equal(cur['mat'],ref['mat']):return 'material_correspondence_unknown'
 if not (np.isfinite(cur['v']).all() and np.isfinite(ref['v']).all()):return 'nonfinite_surface'
 return None
def components(F,flag,mat,sign):
 ids=np.flatnonzero(flag);par={int(i):int(i) for i in ids};edges={}
 def find(a):
  while a!=par[a]:par[a]=par[par[a]];a=par[a]
  return a
 for i in map(int,ids):
  a,b,c=map(int,F[i])
  for j,k in ((a,b),(b,c),(c,a)):
   h=(min(j,k),max(j,k),int(mat[i]),int(sign[i]));m=edges.get(h)
   if m is None:edges[h]=i
   else:
    u,v=find(i),find(m)
    if u!=v:par[max(u,v)]=min(u,v)
 groups=defaultdict(list)
 for i in map(int,ids):groups[find(i)].append(i)
 return [np.array(z,dtype=int) for z in groups.values() if len(z)>=6]
def surface(cur,ref,pitch,validated=True):
 reason=idscheck(cur,ref)
 if reason:return {'status':reason,'fallback':True},[]
 v,c,F=ref['v'],cur['v'],cur['f'];tau=max(2*pitch,.001*float(np.linalg.norm(np.ptp(v,axis=0))),1e-6)
 err,mp,R,t,hold=displacement(v,c);limit=np.full(len(v),tau);checks=pose(err,limit,hold)
 info={'tau_m':tau,'pose':checks,'R':R.tolist(),'t':t.tolist(),'max_vertex_change_m':float(np.max(np.linalg.norm(err,axis=1)))}
 if validated and checks['held_out_fraction']<.8:return {**info,'status':'pose_outside_reference_support','fallback':True},[]
 normals=np.cross(mp[F[:,1]]-mp[F[:,0]],mp[F[:,2]]-mp[F[:,0]]);size=np.linalg.norm(normals,axis=1);normals/=np.maximum(size,1e-20)[:,None]
 sd=np.einsum('ij,ij->i',err[F].mean(axis=1),normals)
 flag=(np.abs(sd)>=tau)&(size>1e-20)&np.isin(cur['mat'],cur['slots'])
 groups=components(F,flag,cur['mat'],np.sign(sd));pool=[]
 for ids in groups:
  if len(np.unique(F[ids]))<6:continue
  energy=float(((np.abs(sd[ids])-tau)*size[ids]*.5).sum());order=ids[np.lexsort((ids,-np.abs(sd[ids])))]
  pool.append((energy,int(ids.min()),order))
 pool.sort(key=lambda a:(-a[0],a[1]))
 info.update(status='localized_surface_difference' if pool else 'no_supported_change',fallback=False,components=len(pool),candidate_faces=int(sum(len(x[2]) for x in pool)),faces_over_3mm=int((np.abs(sd)>=.003).sum()),greatest_normal_m=float(np.max(np.abs(sd))))
 return info,pool
def markers(current,earlier,step,aware):
 # earlier are three observed normal frames in monotonically increasing time, all at the same interval.
 n=len(current);fitset,test=split(n);e,p,R,t,test=displacement(earlier[-1],current);lim=np.full(n,.003)
 if aware:
  speeds=[np.linalg.norm(displacement(x,y)[0],axis=1) for x,y in zip(earlier,earlier[1:])]
  lim=np.maximum(lim,1.5*np.maximum.reduce(speeds))
 diag=pose(e,lim,test);metric=np.linalg.norm(e,axis=1);sc=metric/lim
 if aware and diag['held_out_fraction']<.8:return 'pose_outside_reference_support',[],diag
 kept=np.flatnonzero(sc>=1);order=kept[np.lexsort((kept,-sc[kept]))][:3]
 return ('propose' if len(order) else 'no_supported_change'),order.tolist(),diag
