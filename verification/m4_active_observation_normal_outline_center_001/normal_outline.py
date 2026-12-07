"""Select centers using only a registered depth, normal field and subject silhouette."""
import math
from collections import deque
import numpy as np

R=8
HALO=R+16+1
Y,X=np.mgrid[-R:R+1,-R:R+1]
DISK=(Y*Y+X*X)<=R*R
DIRECTIONS=((0,1),(1,0),(1,1),(1,-1))
ADJ=tuple((dy,dx) for dy in (-1,0,1) for dx in (-1,0,1) if dy or dx)
def inset_band(x):return 0 if x<=2 else 1 if x<=8 else 2
def normalize(a):
 return a/np.maximum(1e-15,np.linalg.norm(a,axis=-1,keepdims=True))
def perimeter(depth):
 f=np.isfinite(depth);H,W=f.shape;outline=np.zeros((H,W),float);inset=np.full((H,W),max(H,W),np.int32)
 for fs,sc,gap in ((f,outline,inset),(f.T,outline.T,inset.T)):
  n,m=fs.shape
  for rev in (False,True):
   line=np.argmax(fs[:,::-1] if rev else fs,axis=1)
   line=np.asarray(m-1-line if rev else line,float);line[~fs.any(axis=1)]=np.nan
   vals=np.convolve(line,np.array([1,4,6,4,1])/16.,'same')
   for i,v in enumerate(line):
    if not np.isfinite(v):continue
    u=int(v); cols0=np.nonzero(fs[i])[0];gap[i,cols0]=np.minimum(gap[i,cols0],abs(cols0-u))
    if i<26 or i+26>=n:continue
    segment=line[i-26:i+27]
    if not np.all(np.isfinite(segment)) or np.max(abs(np.diff(segment)))>4:continue
    ds=[]
    for r in (8,12):
     a=(vals[i-r]+vals[i+r])*.5;b=(vals[i-2*r]+vals[i+2*r])*.5
     slope=(vals[i+r]-vals[i-r])/(2*r);ds.append((vals[i]-(4*a-b)/3)/math.hypot(1.,slope))
    if ds[0]*ds[1]<=0:continue
    strength=min(map(abs,ds))/1.5
    for j in range(9):
     x=u-j if rev else u+j
     if 0<=x<m and fs[i,x]:sc[i,x]=max(sc[i,x],strength/(1+abs(j-2)/6))
 return outline,inset
def prepare(depth,norm,pitch):
 d=np.asarray(depth,dtype=float);n=np.asarray(norm)
 if pitch<=0 or n.shape!=(*d.shape,3):raise ValueError('different registered projection')
 finite=np.isfinite(d);length=np.linalg.norm(n[finite],axis=1)
 if not np.all(np.isfinite(length)&(np.abs(length-1)<.0005)):raise ValueError('invalid visible normal')
 o,i=perimeter(d);p=HALO;return (np.pad(d,p,constant_values=np.inf),np.pad(n,((p,p),(p,p),(0,0)),constant_values=0),np.pad(o,p),np.pad(i,p,constant_values=max(d.shape)),float(pitch))
def connected(mid,pitch):
 todo=deque([(R,R)]);c=np.zeros_like(DISK)
 if not math.isfinite(mid[R,R]):return c
 c[R,R]=True
 while todo:
  i,j=todo.popleft()
  for dy,dx in ADJ:
   a,b=i+dy,j+dx
   if 0<=a<=2*R and 0<=b<=2*R and DISK[a,b] and not c[a,b] and math.isfinite(mid[a,b]) and abs(mid[a,b]-mid[i,j])<=4*pitch*math.hypot(dx,dy):
    c[a,b]=True;todo.append((a,b))
 return c
def window(pre,row,col):
 dp,npad,op,ip,pitch=pre;size=2*HALO+1;d=dp[row:row+size,col:col+size];n=npad[row:row+size,col:col+size].astype(float)
 if d.shape!=(size,size):raise ValueError('outside registered pixels')
 def sub(x,dy=0,dx=0,margin=HALO-R):
  return x[margin+dy:margin+dy+2*R+1,margin+dx:margin+dx+2*R+1]
 mid=sub(d);conn=connected(mid,pitch)
 ol=op[row+HALO-R:row+HALO+R+1,col+HALO-R:col+HALO+R+1];inset=ip[row+HALO-R:row+HALO+R+1,col+HALO-R:col+HALO+R+1]
 # Smooth in a 3x3 current-depth neighborhood, bring normals into a common hemisphere.
 ref=n[1:-1,1:-1];mz=d[1:-1,1:-1];total=np.where(np.isfinite(mz)[...,None],ref,0.)
 with np.errstate(invalid='ignore',over='ignore'):
  for dy,dx in ADJ:
   nn=n[1+dy:size-1+dy,1+dx:size-1+dx];dd=d[1+dy:size-1+dy,1+dx:size-1+dx]
   ok=np.isfinite(mz)&np.isfinite(dd)&(abs(dd-mz)<=4*pitch*math.hypot(dx,dy))
   sign=np.where(np.einsum('...i,...i->...',nn,ref)>=0,1.,-1.)
   total+=np.where(ok[...,None],nn*sign[...,None],0.)
  sm=normalize(total);ctr=sub(sm,margin=HALO-R-1);ds=[]
  for dy,dx in DIRECTIONS:
   u=math.hypot(dy,dx);r1,r2=(8,16) if u==1 else (6,11);ok=np.isfinite(mid);lo=hi=mid;sc=[];res=[]
   for j in range(1,r2+1):
    l,h=sub(d,-j*dy,-j*dx),sub(d,j*dy,j*dx)
    ok=ok&np.isfinite(l)&np.isfinite(h)&(abs(l-lo)<=4*pitch*u)&(abs(h-hi)<=4*pitch*u);lo,hi=l,h
    if j not in (r1,r2):continue
    a=sub(sm,-j*dy,-j*dx,HALO-R-1);b=sub(sm,j*dy,j*dx,HALO-R-1)
    dot=(a*b).sum(axis=-1);b=b*np.where(dot>=0,1.,-1.)[...,None];bis=normalize(a+b)
    cd=(ctr*bis).sum(axis=-1);bis*=np.where(cd>=0,1.,-1.)[...,None];co=np.clip(abs(cd),0.,1.)
    tang=bis-co[...,None]*ctr;res.append(tang)
    angle=np.degrees(np.arctan2(np.linalg.norm(tang,axis=-1),co))
    sc.append(np.where(ok&(abs(dot)>=math.cos(math.pi/4)),angle,0.))
   ds.append(np.where((res[0]*res[1]).sum(axis=-1)>0,np.minimum(sc[0],sc[1]),0.))
 ns=np.sort(np.stack(ds),axis=0)[-2]/6.
 return ns,ol,inset,conn
def admits(new,old):return (new>=1)&(new>=old+.4)&(new>=1.25*old)&(new>old)
def fit(raw,cameras,depths,normals):
 keys=[tuple(z['key']) for z in raw];reserved=set(keys);taken=set();out={}
 if len(keys)!=len(reserved):raise ValueError('duplicate seed')
 # Collisions only within yaw, so original-ordinal processing inside yaw preserves global order.
 for sy,cam in cameras.items():
  d=depths[sy];n=normals[sy]
  if d.shape!=(cam['height'],cam['width']):raise ValueError('camera dimensions')
  pp=prepare(d,n,cam['world_step_per_pixel'])
  for idx,k in enumerate(keys,1):
   yaw,kind,r,c,source=k
   if str(yaw)!=sy:continue
   ns,ol,ins,conn=window(pp,r,c);score=np.maximum(ns,ol);orig=float(score[R,R]);i=j=R
   opt=sorted((-float(score[a,b]),(int(a)-R)**2+(int(b)-R)**2,int(a),int(b)) for a,b in np.argwhere(conn&admits(score,orig)))
   why='no_finite_seed' if not conn[R,R] else 'collision' if opt else 'no_gain'
   for _,dist,a,b in opt:
    key=(yaw,kind,r+a-R,c+b-R,source)
    if key in reserved or key in taken:continue
    taken.add(key);i,j=a,b;why='move';break
   out[idx]={'ordinal':idx,'key':list(k),'new_rc':[r+i-R,c+j-R],'old_score':orig,'new_score':float(score[i,j]),'old_channels':[float(ns[R,R]),float(ol[R,R])],'new_channels':[float(ns[i,j]),float(ol[i,j])],'eligible':len(opt),'channel_eligible':[int((conn&admits(s,s[R,R])).sum()) for s in (ns,ol)],'decision':why}
 return [out[i] for i in range(1,len(keys)+1)]
