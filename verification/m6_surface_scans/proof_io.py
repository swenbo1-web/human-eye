"""Reader and independent triangle checks for the local precision study."""
from pathlib import Path
import base64
import gzip
import json
import math
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,hashed
from stroke import Problem


def unbox(path,sha=None):
    payload=Path(path).read_bytes()
    if sha is not None:
        need(hashed(payload)==sha,"changed archive")
    with gzip.open(path,'rb')as f:
        text=f.read(96*1024**2)
        need(not f.read(1),"overlength")
    out=json.loads(text)
    need(out['schema']==1 and out['units']=='metres')
    return out


def unpack(item,kind):
    data=base64.b64decode(item["data"].encode("ascii"),validate=True)
    need(hashed(data)==item["sha256"])
    return np.frombuffer(data,dtype=kind)


def restore(s):
    a=unpack(s["xyz"],'<f4').reshape(-1,3).astype(float)
    t=unpack(s["tri"],'<i4').reshape(-1,3)
    need(0<=t.min() and t.max()<len(a) and np.isfinite(a).all())
    return a,t


def key(a,change):
    ids=change['positions']
    need(ids==sorted(set(ids)) and all(i>=0 and i<len(a)for i in ids))
    z=a[:,2].astype('<f4')
    z[ids]=unpack(change['z'],'<f4')
    need(hashed(z.tobytes())==change['sha256']and np.isfinite(z).all())
    return z


def parse(scene,tag):
    a,t=restore(scene)
    src=scene['targets'][tag]
    end=a.copy()
    end[:,2]=key(a,src["depth"])
    j=Problem(a,end,t,src["active"],src["footprint"],src["sign"])
    i,w=scene["anchor"]
    j.anchor=i,np.asarray(w)
    need(0<=i<len(t)and len(w)==3 and min(w)>=0 and abs(sum(w)-1.)<1e-10)
    roi=np.linalg.norm((a-a[t[i]].T@w)*1000,axis=1)
    need(max(roi[j.moving])<=15.)
    return j


def endpoint(j,v):
    """Evaluate the relative key with round-to-nearest after the subtraction and addition."""
    a=j.xyz[:,2]
    return (a+(v.astype('d')-a).astype('<f4').astype('d')).astype('<f4').astype('d')


def quadrature(j,z):
    """Three edge midpoints integrate a squared affine function exactly.

    Coordinates, directions and areas are recomputed independently. No
    element-mass matrix, optimizer or nominal step length enters here.
    """
    a,b,c=j.target[j.patch].transpose(1,0,2)
    A=np.linalg.norm(np.cross(c-a,b-a),axis=1)/2
    values=(z-j.target[:,2])[j.patch]*1000.
    u=(values+np.roll(values,1,axis=1))*.5
    return math.sqrt(math.fsum(np.ravel(A[:,None]*u*u))/(3*math.fsum(A)))


def chart_normal(records,tri):
    i,j,k=tri
    p,q,r=records[i],records[j],records[k]
    a,b,c=(v-u for u,v in zip(p,q))
    d,e,f=(v-u for u,v in zip(p,r))
    det=a*e-b*d
    need(det>0)
    return b*f-c*e,c*d-a*f,det


def fixed_rows(j,z):
    """Convert binary32 world values into one integer lattice. No geometric epsilon."""
    xyz=np.column_stack((j.xyz[:,:2],z))
    live=np.unique(j.patch).tolist()
    vals={i:[float(v).as_integer_ratio()for v in xyz[i]]for i in live}
    d=max(q for row in vals.values()for _,q in row)
    return {i:tuple(p*(d//q) for p,q in val) for i,val in vals.items()}


def no_loss(before,after,target):
    """Compare the cosines as exact signed fractions without a trigonometric inversion."""
    def dot(p,q):
        return sum(a*b for a,b in zip(p,q))
    p=dot(before,target)
    q=dot(after,target)
    return q*abs(q)*dot(before,before)>=p*abs(p)*dot(after,after)


def adverse(j,z):
    e=fixed_rows(j,z)
    n=fixed_rows(j,j.xyz[:,2])
    t=fixed_rows(j,j.target[:,2])
    return [f for f,u in zip(j.support.tolist(),j.patch.tolist())if not
        no_loss(chart_normal(n,u),chart_normal(e,u),chart_normal(t,u))]


def independent(j,v):
    z=endpoint(j,v)
    a=quadrature(j,j.xyz[:,2])
    b=quadrature(j,z)
    motion=(z-j.xyz[:,2])*j.sign*1000.
    return dict(gain=a-b,prior=a,after=b,faces_worse=adverse(j,z),
        protected_motion=int(np.count_nonzero(motion[j.locked])),
        reversal=int(np.count_nonzero(motion<0)),
        overshoot=int(np.count_nonzero(motion[j.free]>j.hi)),
        key_reversal=int(np.count_nonzero((v-j.xyz[:,2])*j.sign<0)),
        key_overshoot=int(np.count_nonzero((v[j.free]-j.target[j.free,2])*j.sign>0)),
        changed=int(np.count_nonzero(motion)),total_mm=math.fsum(motion),
        peak_mm=float(motion.max(initial=0.)))
