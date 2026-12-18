"""Discover integer price arrays for the affine projection proof."""
from pathlib import Path
import os,sys,time
os.environ["OPENBLAS_NUM_THREADS"]="1"
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,pin,save,sources_lock,verify_sources,ensure_isolated
import sensor_projection as sp
import sensor_target as st
from fractions import Fraction as F
import numpy as np
import cones,pack,rig_price


class Directional(rig_price.Game):
    def __init__(self,field):
        self.grid=grid=np.array(field.grid,float)*(2/field.n)-1
        self.init=np.tile(np.min(abs(grid),1)>.9999,(len(field.rings),1))
        self.n=len(field.rings)
        self.layout=[]
        for i in np.unique(field.incidence):
            f,r=np.where(np.asarray(field.incidence)==i)
            self.layout.append(np.array(f*4+1+r,np.int32))


def solve(f):
    game=Directional(f)
    cache={}
    cells=[]
    active=None
    def price(x,y):
        nonlocal active
        if (x,y)not in cache:
            base,group=f.matrix(x,y)
            lower,upper,sol,w,active=game.price(group.astype(float)/1.e8,active)
            prices=pack.frame(np.rint(sol[:,1:]*1.e8).astype('<i8'),'<i8')
            floor=f.check(x,y,prices)
            cache[x,y]=(floor,prices)
        return cache[x,y]
    def region(x,y,depth=0):
        l=price(x,x)
        r=price(y,y)
        need(l[0]>0 and r[0]>0,(float(x),float(y),l[0],r[0]))
        c=price(x,y)
        if c[0]<=0:
            need(depth<16)
            m=(x+y)/2
            region(x,m,depth+1)
            region(m,y,depth+1)
            return
        cells.append(dict(end=str(y),prices=[p[1]for p in (l,c,r)],lower=min(l[0],c[0],r[0])))
    region(F(0),F(1))
    return dict(bins=f.n,cells=cells)


def run(root,dep,sub):
    need(sub.startswith('sensor_run_')and Path(sub).name==sub)
    d=root/sub
    d.mkdir()
    cones.runtime(dep)
    lock=sources_lock([HERE/f for f in ('SENSOR.md','sensor_projection.py','sensor_target.py','rig_price.py',
                  'sensor_build.py','rig_proof.py','mixed_bounds.py','rig.json.gz')])
    guide=pin(root/'prospect/validation/trial01/P180v/sources/current/SOURCE.json')
    need(guide['sha256']==sp.CAMERA_SHA256)
    start=save(d/'START.json',dict(source=guide,methods=lock,views=list(sp.VIEW),study=sp.RIG))
    p,y,L=sp.jobs()
    allproof={}
    for v in sp.VIEW:
        t=time.perf_counter()
        sensor=sp.Sensor(p,y,v)
        field=st.Balance(sensor,2,L,4)
        info=allproof[v]=solve(field)
        costs=dict(seconds=time.perf_counter()-t,cells=len(info['cells']),min_pm=min(x['lower']for x in info['cells']))
        print(v,costs,flush=True)
        save(d/(v+'.json'),dict(values=info,plan=start,summary=costs))
    verify_sources(lock)
    path=d/'pixel.json.gz'
    pack.export(path,dict(schema=1,units='metres',plan=start['sha256'],rig=sp.RIG,proof=allproof))
    print(pin(path))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3])
