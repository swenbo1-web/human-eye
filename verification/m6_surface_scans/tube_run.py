"""Try the same matrix construction on all residual uncertain-light cases."""
from pathlib import Path
import sys,os,time
os.environ['OPENBLAS_NUM_THREADS']='1'
sys.path.insert(0,str(Path(__file__).resolve().parent))
import several as ms,tube_fit,pack
from paths import HERE,save,pin,verify_sources,sources_lock,ensure_isolated,need

PRE='45605be04deb7c561df1c4a2675695fc0dd87b6fdf5afe4f47b671a77fc15e44'


def run(q,d):
    need(q==d.parent and d.name.startswith('tube_'))
    d.mkdir()
    pending=ms.io.unbox(HERE/'sky_attack.json.gz',PRE)['records']
    specs={k:(dict(steps=40,starts=12)if k.startswith('P230')else {})for k,f in pending.items()if f['status']=='open'}
    spec=sources_lock([HERE/file for file in ('tube_run.py','tube_fit.py','ray_tubes.py','lamp_proof.py','ray_space.py','ray_split.py')])
    start=save(d/'PLAN.json',dict(prior=PRE,search=specs,source=spec))
    rows={v[0]:v for v in ms.cases()}
    begin=time.perf_counter()
    values={}
    for k,s in specs.items():
        name,r=k.rsplit('_',1)
        z=tube_fit.fit(rows[name],int(r),**s)
        save(d/(k+'.json'),z)
        values[k]=z
        print(k,z.get('check',z),round(time.perf_counter()-begin,3),flush=True)
    verify_sources(spec)
    stop=save(d/'RESULTS.json',dict(start=start,cases=values,elapsed=time.perf_counter()-begin))
    p=d/'tube.json.gz'
    pack.export(p,dict(schema=1,units='metres',prior=PRE,values=values,source=stop['sha256']))
    return pin(p)


if __name__=='__main__':
    ensure_isolated()
    q=Path(sys.argv[1]).resolve()
    print(run(q,(q/sys.argv[2]).resolve()))
