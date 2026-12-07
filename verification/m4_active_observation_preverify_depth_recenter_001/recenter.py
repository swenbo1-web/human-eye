"""Bounded two-scale center selection on a registered orthographic depth image."""
from collections import deque
from math import hypot,isfinite
import numpy as np

R,PAD=8,16
DIRECTIONS=((0,1),(1,0),(1,1),(1,-1))
DY,DX=np.mgrid[-R:R+1,-R:R+1]
DISK=DY*DY+DX*DX<=R*R
def projected_strength(buffer,step,row,col,recess):
 """Compute depth residuals relative to opposing finite, continuous endpoints."""
 start_y=row+PAD-R;start_x=col+PAD-R;win=2*R+1
 def at(a,b):return buffer[start_y+a:start_y+a+win,start_x+b:start_x+b+win]
 mid=at(0,0)
 assert mid.shape==(win,win) and step>0
 if not np.isfinite(mid[R,R]):return None
 connected=np.zeros_like(mid,dtype=bool);connected[R,R]=True;todo=deque([(R,R)])
 while todo:
  y,x=todo.popleft();d=mid[y,x]
  for u,v in ((0,1),(0,-1),(1,0),(-1,0),(1,1),(1,-1),(-1,1),(-1,-1)):
   a,b=y+u,x+v
   if 0<=a<win and 0<=b<win and DISK[a,b] and not connected[a,b] and isfinite(mid[a,b]) and abs(d-mid[a,b])<=4*step*hypot(u,v):
    connected[a,b]=True;todo.append((a,b))
 cyc={t:{s:[] for s in (1,-1)} for t in (0,1)}
 with np.errstate(invalid='ignore',divide='ignore',over='ignore'):
  for u,v in DIRECTIONS:
   unit=hypot(u,v);n1,n2=(4,8) if unit==1 else (3,6)
   valid=np.isfinite(mid);l=h=mid
   for n in range(1,n2+1):
    lo,hi=at(-u*n,-v*n),at(u*n,v*n)
    valid=valid & np.isfinite(lo)&np.isfinite(hi)&(np.abs(lo-l)<=4*step*unit)&(np.abs(hi-h)<=4*step*unit)
    l,h=lo,hi
    if n!=n1 and n!=n2:continue
    d=(mid-.5*(lo+hi))/(step*np.hypot(1.,(hi-lo)/(2*n*step*unit)))
    for s in (1,-1):cyc[int(n==n2)][s].append(np.where(valid,d*s,-np.inf))
 def resp(s):
  a,b=(np.sort(np.stack(cyc[n][s]),axis=0)[1] for n in (0,1))
  return np.minimum(a,.5*b)
 strength=resp(1)
 if not recess:strength=np.maximum(strength,resp(-1))
 return np.where(connected,np.maximum(strength,0.),-np.inf)

def fit(proposals,cameras,depth_by_view):
 """Compare only old raw proposal keys, depth and camera pitch. Resolve collisions in original order."""
 keys=[tuple(v['key']) for v in proposals]
 if len(keys)!=len(set(keys)):raise ValueError('duplicate original key')
 reserved=set(keys);taken=set();out=[];padded={}
 for i,k in enumerate(keys,1):
  yaw,kind,y,x,source=k;cam=cameras[str(yaw)];t=depth_by_view[str(yaw)]
  if t.shape!=(cam['height'],cam['width']) or not(0<=y<t.shape[0] and 0<=x<t.shape[1]):raise ValueError('wrong projection')
  if yaw not in padded:padded[yaw]=np.pad(np.asarray(t,dtype=np.float64),PAD,constant_values=np.inf)
  s=projected_strength(padded[yaw],cam['world_step_per_pixel'],y,x,kind=='local_recess_of_visible_surface')
  if s is None:out.append({'ordinal':i,'key':list(k),'new_rc':[y,x],'old_score':None,'new_score':None,'eligible':0,'decision':'no_finite_seed'});continue
  old=float(s[R,R]);assert np.isfinite(old)
  viable=np.argwhere((s>=old+.5)&(s>=1.25*old)&(s>old)&(s>=.5))
  opt=sorted(((-float(s[a,b]),(int(a)-R)**2+(int(b)-R)**2,y+int(a)-R,x+int(b)-R) for a,b in viable))
  val=old;yy,xx=y,x;reason='no_gain' if not opt else 'collision'
  for neg,ds,ty,tx in opt:
   new=(yaw,kind,ty,tx,source)
   if new in reserved or new in taken:continue
   taken.add(new);val=-neg;yy,xx=ty,tx;reason='move';break
  out.append({'ordinal':i,'key':list(k),'new_rc':[yy,xx],'old_score':old,'new_score':val,'eligible':len(opt),'decision':reason})
 return out

def samples(key,samples,new_rc):
 budget=7 if key[1]=='localized_outline_turn' else 11
 if list(key[2:4])==list(new_rc):return list(samples)
 old=[tuple(x) for x in samples];n=len(set(old[:budget]))
 if n==0:raise ValueError('no funded direct sample')
 result=list(dict.fromkeys([tuple(new_rc),tuple(key[2:4]),*old]))[:n]
 assert len(result)<=len(set(old[:budget])) and len(result)==len(set(result))
 return [list(x) for x in result]
