"""Normal-shape library feasibility check on analytic height fields, independent of all M4 assets."""
import numpy as np,math
import json
A=np.linspace(-1.,1.,25);x,y=np.meshgrid(A,A);spacing=A[1]-A[0];grid=np.linspace(-.60,.60,5);cent=[(a,b) for a in grid for b in grid]
def field(r,f):
 a=r.uniform(-math.pi,math.pi);u=x*math.cos(a)+y*math.sin(a);v=-x*math.sin(a)+y*math.cos(a)
 z=r.uniform(-.07,.07)*u+r.uniform(-.07,.07)*v+r.uniform(-.06,.06)*u*v
 if f==1:z+=r.uniform(.03,.10)*np.cos(r.uniform(2.,4.)*u+r.uniform(-math.pi,math.pi))
 if f==2:z+=r.uniform(.04,.1)*u*u+r.uniform(-.10,.06)*v*v
 if f==3:z+=r.uniform(.07,.13)*np.exp(-((u-r.uniform(-.15,.15))/r.uniform(.11,.19))**2)
 return z
def feat(z):
 gy,gx=np.gradient(z,spacing);n=np.stack((-gx,-gy,np.ones_like(x)),axis=-1);n/=np.linalg.norm(n,axis=-1)[...,None]
 out=[]
 for a,b in cent:
  rad=np.hypot(x-a,y-b);inner=n[rad<=.16];outer=n[(rad>=.19)&(rad<=.31)];c=inner.mean(0);c/=np.linalg.norm(c)
  out.append([*np.quantile(1-inner@c,[.25,.5,.85]),*np.quantile(1-outer@c,[.25,.5,.85])])
 return np.array(out)
def main():
 bank=np.concatenate([feat(field(np.random.default_rng(100+i),i%3)) for i in range(45)])
 scale=np.quantile(bank,.9,axis=0)-np.quantile(bank,.1,axis=0)+1e-6
 def score(z):
  f=feat(z);ds=np.linalg.norm((f[:,None,:]-bank[None,:,:])/scale,axis=-1);return np.partition(ds,4,axis=1)[:,4]
 calibration=[float(score(field(np.random.default_rng(300+i),i%3)).max()) for i in range(40)]
 thr=float(np.quantile(calibration,.95))
 groups={}
 for regime in ('in_family','unseen_fold'):
  rows=[]
  for i in range(36):
   r=np.random.default_rng(1000+100*(regime=='unseen_fold')+i);z=field(r,3 if regime=='unseen_fold' else i%3);u,v=r.uniform(-.48,.48,2)
   sc0=score(z);zd=z+(-1 if i%2 else 1)*r.uniform(.045,.095)*np.exp(-((x-u)**2+(y-v)**2)/(2*r.uniform(.12,.18)**2))
   sc=score(zd);ids=np.argsort(-sc)[:3];near=lambda j: math.dist(cent[int(j)],(u,v))<=.24
   rows.append({'normal_alarm':bool(sc0.max()>thr),'changed_top1':bool(near(ids[0]) and sc[ids[0]]>thr),'changed_top3':any(near(j) and sc[j]>thr for j in ids)})
  groups[regime]={'pairs':len(rows),**{k:sum(z[k] for z in rows) for k in rows[0]}}
 return ({'training_surfaces':45,'normal_calibration':40,'threshold':thr,'grid_cells':25,'groups':groups,'truth':'injected analytic center within radius .24; never counted as real material precision','distortion':'normal training excludes narrow folds; no real normal bank used'})
if __name__=='__main__':print(json.dumps(main(),sort_keys=True))
