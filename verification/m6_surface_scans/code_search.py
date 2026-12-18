"""Find examples of an output precision reversal. Inspection only."""
from pathlib import Path
import sys,os
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fractions import Fraction as F
import numpy as np
import sensor_projection as sp
import verify_pixel as vp
from paths import save,need,HERE,pin,sources_lock,verify_sources,ensure_isolated


def search(origin,y,L):
    s=sp.Sensor(origin,y,'front')
    waves=np.asarray(L,float)
    weights=waves[:,2]/np.linalg.norm(waves,axis=1)
    luminance=np.asarray([s.exposure(kk,L)for kk in (0,2)],float)/sp.D*weights[None,None,:]
    faces=np.array(s.mesh)
    nodes,dst=np.unique(faces,return_inverse=True)
    dst=dst.reshape(faces.shape)
    raw=origin[5][nodes]*1000
    pv=np.array(L,float)
    pv/=np.linalg.norm(pv,axis=1,keepdims=True)
    A=np.zeros((s.size,len(faces)))
    for f,Fc in enumerate(s.mesh):
     for p,a in vp.pixels(s,[s.xy[i]for i in Fc]):
        A[p,f]=a
    active=[]
    for i in range(len(nodes)):
        inc=np.flatnonzero(np.any(dst==i,axis=1))
        pix=np.flatnonzero(np.any(A[:,inc]!=0,axis=1))
        active.append((inc,pix,A[np.ix_(pix,inc)]))
    def grade(frac,scale=1.,level=255):
     power=np.asarray([frac,1.-frac])
     codes=luminance@power*level*scale
     c,b=np.floor(codes+.5).astype(int)
     weight=c-b
     constant=int(weight@(c+b))
     heights=(np.array([[(1 if k&l else -1) for l in (4,2,1)]for k in range(8)]))
     a=np.repeat(raw[dst][None],8,0)
     a[:,:,:,2]=np.asarray((a[:,:,:,2]+.007999*heights[:,None,:])/1000.,'<f4').astype(float)*1000.
     n=np.cross(a[:,:,1]-a[:,:,0],a[:,:,2]-a[:,:,0])
     eff=np.maximum(0.,n@pv.T/np.linalg.norm(n,axis=-1,keepdims=True))@power*level*scale
     perFace=A.T@weight
     index=np.arange(len(faces))
     def run(u,seed=0):
        rng=np.random.default_rng(seed)
        cursor=(u[dst]>0).astype(int)@np.array([4,2,1])
        signals=eff[cursor,index].copy()
        pix=A@signals
        def benefit():return int(constant-2*(weight@np.floor(pix+.5)))
        def linear():return float(np.sum((codes[0]-pix)**2-(codes[1]-pix)**2))
        first=benefit()
        for quan in (False,True):
            for rep in range(30):
                changes=0
                for i in rng.permutation(len(nodes)):
                    inc,idx,coeff=active[i]
                    if not np.any(weight[idx]):continue
                    cursor2=cursor[inc]^((dst[inc]==i)@np.array([4,2,1]))
                    delta=eff[cursor2,inc]-signals[inc]
                    if quan:
                        pr=coeff@delta
                        change=weight[idx]@(np.floor(pix[idx]+pr+.5)-np.floor(pix[idx]+.5))
                    else:
                        change=perFace[inc]@delta
                    if change>1.e-9:
                        u[i]=-u[i];cursor[inc]=cursor2;pix[idx]+=coeff@delta;signals[inc]+=delta;changes+=1
                if not changes:break
        return benefit(),linear(),u,first
     return run

    report={}
    for b in (8,9,10):
        best=None
        location={}
        for k in range(48900,50601,5):
            run=grade(k/100000,level=(1<<b)-1)
            q=run(np.ones(len(nodes),int),0)
            location[k]=q[0]
            if best is None or q[0]<best[0]:
                best=q[0],q[1],q[2],k,0
        for k in sorted(location,key=location.get)[:10]:
            for i in range(k-4,k+5):
                run=grade(i/100000,level=(1<<b)-1)
                for seed in range(4):
                    q=run(np.ones(len(nodes),int)*(1-2*(seed%2)),seed)
                    if q[0]<best[0]:
                        best=q[0],q[1],q[2],i,seed
        val,cost,sign,u,sd=best
        print(b,int(val),cost,u,sd,flush=True)
        example=dict(power=str(F(u,100000)),linear_sample=cost,
                     gain=int(val),seed=sd,nodes=nodes.tolist(),signs=sign.tolist())
        report[str(b)]=example
    return report


def main(q,sub):
    need(sub.startswith('quantized_')and Path(sub).name==sub)
    d=q/sub
    d.mkdir()
    files=sources_lock([HERE/p for p in ('ENCODING.md','encoded_camera.py','code_budget.py','code_search.py',
           'sensor_projection.py','sensor_target.py','verify_pixel.py')])
    x=save(d/'PLAN.json',dict(files=files,reference=sp.RIG,method=vp.FILE,revealed=True))
    rows=search(*sp.jobs())
    verify_sources(files)
    print(save(d/'QUANTIZED.json',dict(cases=rows,plan=x['sha256'],method=vp.FILE)))


if __name__=='__main__':
    ensure_isolated()
    main(Path(sys.argv[1]).resolve(),sys.argv[2])
