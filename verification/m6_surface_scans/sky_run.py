"""Certify by moments, then by all extreme rays on the disclosed reference."""
from pathlib import Path
import os,sys,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,verify_sources,sources_lock,need,ensure_isolated
import several
import sky_bound,ray_space,ray_split,ray_check,pack
import mixed_bounds as mb

GRID='d95ffc716095e74c04653fb5f28753b3d1746c920326f8d777825ed560da9751'


def field(rows,r):
    return next(row for row in rows if row['known']and row['width']==r)


def solve(row,test):
    if test['claim']!='unresolved':
        return dict(status=test['claim'],method='prior')
    r,known=test['width'],test['known']
    moment=sky_bound.compute(row,r,known)
    if moment['status']=='covered' or not known:
        return dict(status=moment['status'],method='first',report=moment)
    n,u,h=ray_space.from_real(row,r)
    a,b=ray_space.responses(n,u,h)
    item=ray_split.fit(a,b,h)
    claim=item['status']
    if claim=='covered':
        proof=ray_check.audit(row,r,item)
    elif claim=='adverse':
        i,j,job,ans,on,c,rad,real=row
        ids={v for f in job.patch.tolist()if any(job.xyz[k,2]!=on[k,2]for k in f)for v in f}
        item['flags']=[0]*len(ids)
        proof=mb.verify(row,item,r,True)
    else:
        proof=None
    return dict(status=claim,method='extreme',note=item,validation=proof)


def run(q,d):
    need(d.parent==q and d.name.startswith('sun_'))
    d.mkdir()
    t=time.perf_counter()
    methods=sources_lock([HERE/n for n in ('MULTIPLE.md','several.py','mixed_bounds.py','ray_space.py',
             'sky_run.py','ray_check.py','ray_split.py','sky_bound.py','sky_target.py','lamp_proof.py')])
    before=save(d/'PRIOR.json',dict(methods=methods,inputs=GRID))
    first=several.io.unbox(HERE/'cross_lights.json.gz',GRID)['values']
    results={}
    for row in several.cases():
        k=row[0]
        results[k]=[solve(row,z)for z in first[k]['rows']]
        save(d/(k+'.json'),results[k])
        print(k,*[z['status'][0]for z in results[k]],round(time.perf_counter()-t,3),flush=True)
    verify_sources(methods)
    end=save(d/'RESULT.json',dict(plan=before,values=results,elapsed_s=time.perf_counter()-t))
    path=d/'sky.json.gz'
    pack.export(path,dict(schema=1,units='metres',prior=GRID,values=results,source=end['sha256']))
    return pin(path)


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    print(run(q,(q/sys.argv[2]).resolve()))
