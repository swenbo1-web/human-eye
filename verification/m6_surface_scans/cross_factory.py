"""Three new references. Reproduce the fourth without copying an old document ticket."""
import sys
from pathlib import Path
import numpy as np
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,read,pin,verify,GEN,save,loaded
from shape import fields


def design(data):
    site=data['key']
    with np.load(verify(data['specimen']),allow_pickle=False) as z:
        xyz,tri=z['xyz'],z['faces']
    scope=loaded(data["scope"])
    sign=scope["polarity"]
    p=xyz.astype(float)*1000.
    x,y,_=p.T
    norm=np.linalg.norm(p,axis=1)
    need(np.where(norm<=12.)[0].tolist()==scope['licensed'])
    need(min(norm[scope["held"]])>19 and len(scope['held'])==4)
    need(sign==(1 if (int(site[1:-1])+int(site[-1]))%2==0 else -1))
    a,b=(.8*x+.6*y-.4)/8.1,(-.6*x+.8*y+.25)/5.7
    wave=1+.18*np.sin(.72*x+.3*y)
    q=fields(xyz,tri,sign)['base']*sign
    e=.225*np.maximum(0.,1.-a*a-b*b)**2
    tail=np.clip(1-(norm-6.)/3.,0.,1.)
    choices=dict(Q=q,W=q*wave,E=e*tail,T=e*wave*tail)
    def vertices(name):
        out=xyz.copy()
        if name!='current':
            out[:,2]=xyz[:,2].astype(float)+sign*choices[name]*.001
        return out
    for label,role in (('current','current'),('historical',data['prior'])):
        with np.load(verify(data['original'][label]['native']),allow_pickle=False) as z:
            need(np.array_equal(z['triangles'],tri) and np.array_equal(z['world'],vertices(role)),
                 "source reproduction failed")
    need(set(data["roles"].values())=={"current","Q","E","W","T"}-{data["prior"]})
    def graph(which):
        return vertices(data['roles'][which]).tolist(),tri.tolist()
    return graph,dict(held=scope['held'],licensed=scope['licensed'],polarity=sign)


if __name__=="__main__":
    import bpy
    need(not bpy.data.filepath)
    source,sig=sys.argv[sys.argv.index("--")+1:]
    p=Path(source).resolve(strict=True)
    lock=p/'BUILD_PLAN.json'
    need(pin(lock)['sha256']==sig and verify(read(lock)['factory'])==Path(__file__).resolve())
    sys.path.insert(0,str(GEN))
    import generate
    spec=read(lock)
    generate.graph,scope=design(spec)
    save(p/'SCOPE.json',scope)
    generate.FIXTURES={v:v for v in spec["shapes"]}
    generate.main(p,sig)
