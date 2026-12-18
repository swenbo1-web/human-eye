"""Resolve the middle 868 interval using the already-tested lamps plus a closed split."""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import edge_branch as eb
from paths import ensure_isolated,pin,save,need,loaded,HERE,sources_lock,verify_sources

A='8d4947ea402454c70febb95f78cda32af76592403e16c0c7aa1e7153deee896b'
B='18baad711d7e347c7a6a0b2921305be751f6d6d41176811687f13be91906ee63'
EARLY='23104e3a290cab0b84ab1e39563bf340a31fe467457932b66ef274bb7c99c596'
DENSE='9ad18c1e07f1fc7228c76764122bab3c32f9ce12bccd59026d8ca35678c807c1'
SPLIT=[868,-1,15100]


def stage(root,folder,digest):
    p=pin(root/folder/'END.json')
    need(p['sha256']==digest)
    return loaded(p)


def run(root,dep,dst):
    need(dst.name.startswith('traced_edges_')and dst.parent==root)
    dst.mkdir()
    t=time.perf_counter()
    lock=sources_lock([HERE/n for n in ('edge_last.py','edge_branch.py','edge_more.py','edge_design.py','edge_cover.py')])
    j,a,left=eb.el.sp.remaining()
    eb.el.ui.cones.runtime(dep)
    controls=eb.et.baseline(root)
    states=eb.seeds(root,6)
    prior=stage(root,'traced_edges_001',A)
    for item in loaded(prior['results']['6_low'])['items']:
        for v in loaded(item).get('series',[]):
            for g in v['price']['images']:
                d=dict(point=g['point'],samples=g['samples'])
                if g['weight']>.001 and d not in states:
                    states.append(d)
    steps=loaded(prior['results']['6_low'])['route']
    start=save(dst/'START.json',dict(methods=lock,states=states,parent=A,old=steps,test=SPLIT))
    out={}
    for key,sign in [('le',1),('ge',-1)]:
        out[key]=eb.entry(root,j,a,left[6],controls[6],6,steps+[[*SPLIT,sign]],
                  dst/key,states,[(.009,7,24),(.004,6,32)])
    verify_sources(lock)
    print(save(dst/'END.json',dict(steps=out,first=start,elapsed_s=time.perf_counter()-t)))


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    run(q,Path(sys.argv[2]).resolve(),(q/sys.argv[3]).resolve())
