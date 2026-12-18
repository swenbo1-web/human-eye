"""For an unclosed case, try an allowed, concrete adverse reference."""
from pathlib import Path
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,need,loaded,save,sources_lock,verify_sources,ensure_isolated
import uncertainty_run as study
import proof_io as io
import ribs
import band_finish as ext
import certified_band as cb
import cones
import transition_search as tr
import pack


def stress(jobs,layout,r):
    loc,count=ribs.subspace(jobs[0],ribs.PRIMARY+ribs.POLICIES[layout])
    need(count==r['rank']and count['latent']==0 and r['status']=='unknown')
    m=cb.Band(jobs,set(loc).intersection(jobs[0].patch.ravel().tolist()))
    probe=io.key(jobs[0].xyz,r['key'])
    side=min((v['proof']['margin_mm4'],i)for i,v in enumerate(r['proof']['energy']))[1]
    adverse=ext.field(m,side,probe)
    # ext.field only fixes the known vertices in the scoring domain.
    # Outside the domain set the actual challenge to nominal as well.
    j=jobs[side]
    z=io.key(j.xyz,adverse)
    include=set(m.base)-m.known
    p=j.target[:,2].copy()
    ids=sorted(include)
    p[ids]=z[ids]
    adverse=pack.change(j,p)
    test,info=ext.shifted(jobs,m.known,side,adverse)
    tray=cb.Strict(test)
    q=tr.outer(test,4096,tray)
    actual=cb.dual(test,q['price'])
    return dict(status='excluded'if actual['upper_mm']<=.021 else 'unknown',
                side=side,perturbation=info,field=adverse,price=q['price'],upper=actual)


def run(root,dep,which,stamp):
    need(Path(which).name==which and which.startswith('ribs_close'))
    dest=root/which
    dest.mkdir()
    previous=io.unbox(HERE/'ribs.json.gz',stamp)['cases']
    cones.runtime(dep)
    methods=sources_lock([HERE/'LINES.md']+list(HERE.glob("*.py")))
    plan=save(dest/'LOCK.json',dict(source=stamp,started=time.time_ns(),method=methods))
    table={}
    for k,jobs,v in study.inputs():
        for p,r in previous[k].items():
            if r['status']!='unknown':
                continue
            result=stress(jobs,p,r)
            table[k,p]=save(dest/(k+'_'+p+'.json'),result)
            print(k,p,result['status'],result['upper']['upper_mm'],flush=True)
    verify_sources(methods)
    allpins={k+'_'+p:u for (k,p),u in table.items()}
    dst=save(dest/'RESULTS.json',dict(lock=plan,rows=allpins))
    pack.export(dest/'ribs_close.json.gz',dict(schema=1,units='metres',source=dst['sha256'],
        cases={k:loaded(v)for k,v in allpins.items()}))
    return dst


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),*sys.argv[3:]))
