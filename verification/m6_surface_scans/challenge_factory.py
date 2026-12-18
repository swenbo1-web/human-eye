"""Generate a new registered current scene and a new, signed anisotropic target."""
from pathlib import Path
import sys
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,GEN,need,read,save,pin,verify


def graph_pair(data):
    source = verify(data["specimen"])
    with np.load(source,allow_pickle=False) as received:
        xyz,t = received["xyz"],received["faces"]
    p = xyz.astype(float)*1000.
    x,y,z = p.T
    norm = np.linalg.norm(p,axis=1)
    allowed = np.where(norm<=12.)[0]
    far = np.where(norm>19.)[0]
    pins = []
    for d in (x,-x,y,-y):
        for v in far[np.argsort(d[far],kind="stable")[::-1]]:
            if int(v) not in pins:
                pins.append(int(v))
                break
    need(len(pins)==4 and np.linalg.matrix_rank(p[pins]-p[pins[0]])>=2)
    site = data["key"]
    sign = 1 if (int(site[1:3])+int(site[-1]))%2==0 else -1
    a,b = (.8*x+.6*y-.4)/8.1,(-.6*x+.8*y+.25)/5.7
    field = .225*np.maximum(0.,1.-a*a-b*b)**2*(1+.18*np.sin(.72*x+.3*y))*np.clip(1-(norm-6.)/3.,0.,1.)

    def graph(name):
        need(name in ("current","base"))
        vertices = xyz.copy()
        if name=="base":
            vertices[:,2] = xyz[:,2].astype(float)+sign*field*.001
        return vertices.tolist(),t.tolist()

    return graph,dict(held=pins,licensed=allowed.tolist(),polarity=sign)


if __name__=="__main__":
    import bpy
    need(not bpy.data.filepath)
    source,code = sys.argv[sys.argv.index("--")+1:]
    root = Path(source).resolve(strict=True)
    f = root/'BUILD_PLAN.json'
    plan=read(f)
    need(pin(f)["sha256"]==code and verify(plan["factory"])==Path(__file__).resolve())
    sys.path.insert(0,str(GEN))
    import generate
    graph,meta = graph_pair(plan)
    save(root/'SCOPE.json',meta)
    generate.graph = graph
    generate.FIXTURES = {k:k for k in ("current","base")}
    generate.main(root,code)
