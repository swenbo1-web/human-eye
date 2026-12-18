"""Separate narrow, moderate and wide exposures. Save every unresolved result."""
from pathlib import Path
import itertools,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,sources_lock,verify_sources,save,ensure_isolated,pin
import mixture_seek as s
import mixed_bounds as b
import pack


def run(q,d):
    need(d.parent==q and d.name.startswith('mixed_'))
    d.mkdir()
    t=time.perf_counter()
    methods=sources_lock([HERE/n for n in ('MULTIPLE.md','several.py','mixed_bounds.py','mixture_seek.py',
                     'mixture_run.py','lamp_challenge.py','lighting_sources.py','one_more.py','lamp_proof.py')])
    before=save(d/'PRIOR.json',dict(paths=methods,program=[1,2,3],iterations=10,keep=15))
    rows={}
    for row in s.ms.cases():
        cases=[]
        for exact in [True,False]:
            g=s.ms.trial(row,exact)
            for width in [1,2,3]:
                n,k=s.ms.whole(row,width,exact)
                # Rigidly translated faces contribute equal intensities to both
                # states. The exact light cut omits them, the search retains them.
                shift=(row[4][:,2]-row[2].xyz[:,2])[g.tri]
                need(len(g.tri)-n==int((shift==shift[:,:1]).all(axis=1).sum()))
                status='linear'
                branch=None
                if k:
                    trial=s.seek(g,width,exact,steps=10,keep=15)
                    branch=dict(search=trial)
                    if trial['value']<0.:
                        branch['validation']=b.verify(row,trial,width,exact)
                        status='adverse'
                    else:
                        status='unresolved'
                cases.append(dict(known=exact,n=n,shading=k,width=width,claim=status,data=branch))
        doc=dict(variant=row[1],rows=cases)
        rows[row[0]]=doc
        save(d/(row[0]+'.json'),doc)
        print(row[0],*[z['claim'][0]for z in cases],round(time.perf_counter()-t,3),flush=True)
    verify_sources(methods)
    summary=save(d/'RESULT.json',dict(plan=before,values=rows,elapsed_s=time.perf_counter()-t))
    out=d/'cross_lights.json.gz'
    pack.export(out,dict(schema=1,units='metres',source=summary['sha256'],values=rows))
    return pin(out)


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    print(run(q,(q/sys.argv[2]).resolve()))
