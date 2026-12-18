"""Close remaining five-point cases by a decision tree checked node by node."""
from pathlib import Path
import time,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,read,pin,loaded,sources_lock,verify_sources,ensure_isolated
import price_table as pt
import cost_tree as ct
import certified_band as cb
import band_run as br
import uncertainty_run as study
import proof_io as io
import ask_refine as ar
import cones
import intake
import pack


def search(jobs,view):
    nodes,left=ct.tree(jobs,5)
    need(not left)
    for item in nodes:
        if item['state']=='capacity':
            proposal=br.attempt(cb.Band(jobs,item['yes']),view,1024)
            if proposal.get('status')=='unknown' and 'energy'in proposal.get('proof',{}):
                proposal['refutation']=ar.supplement(jobs,dict(**proposal,pins=item["yes"]))
            item['check']=proposal
        if item['state']=='bound':
            bounds=pt.conditional(jobs,item['price'])
            n=ct.lower(bounds,set(item['yes']),set(item['no']))
            need(n>5*pt.UNIT)
            item.update(lower=n)
    return nodes


def run(root,dep,name,keys):
    need(name.startswith("five_")and Path(name).name==name)
    out=root/name
    out.mkdir()
    cases=[(k,jobs)for k,jobs,v in study.inputs()if k in keys]
    need([k for k,j in cases]==keys)
    rules=sources_lock([HERE/'FIVE.md']+list(HERE.glob('*.py')))
    lock=save(out/'LOCK.json',dict(start=time.time_ns(),methods=rules,order=keys,budget=5,posthoc=True))
    cones.runtime(dep)
    intake.install(read(root/'runtime/DEPLOY.json'))
    rows={}
    start=time.perf_counter()
    for k,jobs in cases:
        r=search(jobs,study.snapshot(root,k))
        rows[k]=save(out/(k+'.json'),r)
        print(k,len(r),[(c['state'],c.get('check',{}).get("status"))for c in r if c['state']not in ['branch','bound']],flush=True)
    verify_sources(rules)
    index=save(out/'RESULTS.json',dict(lock=lock,rows=rows,seconds=time.perf_counter()-start))
    pack.export(out/'five.json.gz',dict(schema=1,units='metres',source=index['sha256'],cases={k:loaded(r)for k,r in rows.items()}))
    return index


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3],sys.argv[4:]))
