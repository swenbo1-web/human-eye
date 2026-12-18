"""Close the two residual placement questions. Fixed retrospective lists, no new readings."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify_posterior as pv
import retrospective as rx
from paths import need,loaded,save,ensure_isolated,verify_sources
pr=pv.pr
POST='554cdbd61fe2d87819761a55c570d54fffa7b04d4f79fb807f2b07792355fa65'

# This incumbent was first obtained in 22 s. It is replayed as a list of
# 16 positions, independent of re-solving a MILP on different hardware.
SAVED=[2658,2754,2755,2776,2778,2787,2881,2893,2897,2915,2917,2994,3012,3034,3095,3117]


def binary(c,cap=16):
    lp=c.lp
    seq=c.pricer.selectable
    for i in seq:
        need(lp.changeColIntegrality(c.q[i],c.api.HighsVarType.kInteger)==c.ok)
        need(lp.changeColCost(c.q[i],0.)==c.ok)
    need(lp.changeColBounds(c.slack,-.03,1.)==c.ok)
    c.add([(c.q[i],1.)for i in seq],cap,True)
    for opt,val in [('time_limit',22.),('mip_rel_gap',.01),('mip_feasibility_tolerance',1.e-8),('solver','choose')]:
        need(lp.setOptionValue(opt,val)==c.ok)
    t=time.perf_counter()
    c.flush()
    rc=lp.run()
    status=lp.getModelStatus()
    sol=lp.getSolution()
    x=np.array(sol.col_value)
    q=[i for i in seq if x[c.q[i]]>.5]if sol.value_valid else []
    info=lp.getInfo()
    return dict(elapsed_s=time.perf_counter()-t,return_value=str(rc),status=str(status),
                heuristic=[lp.getObjectiveValue(),info.mip_dual_bound]if q else None,
                indices=q,nodes=info.mip_node_count)


def seed(jobs,page):
    j=jobs[0]
    key=pv.io.key(j.xyz,page['test']['decision']['key'])
    return (key.astype(float)-j.xyz[:,2].astype(float))*j.sign*1000


def run(root,dep,label):
    a,b,names,registry,lock,path=pr.settings(root,dep,label)
    source=pr.pin(root/'POSTERIOR_RECHECK.json')
    need(source['sha256']==POST)
    _,_,order,pages=pv.inputs()
    need(order==names)
    records={}
    for k in names:
        pair=pages[k]
        if pair[1]['test']['status']=='constructed':
            records[k]=dict(first_pass=2)
            continue
        current=pr.inf.view(root,registry,k)
        jobs,truth=pr.inf.setup(a,b,k)
        t=time.perf_counter()
        eng=rx.Solve(jobs,truth,1,seed(jobs,pair[0]))
        plan=eng.compute(15 if k=='M150v-smooth'else 28)
        decision=pr.fm.minimum(eng.pricer.proof(plan['prices']),eng.pricer.out)
        row=dict(plan=plan,lower=decision,elapsed_s=time.perf_counter()-t)
        row['top']=pr.answer(jobs,truth,plan['ranked'][:16],current)
        if k=='M270v-split':
            row['binary']=binary(eng)
            if len(row['binary']['indices'])==16:
                row['actual']=pr.answer(jobs,truth,row['binary']['indices'],current)
            row['replay']=pr.answer(jobs,truth,SAVED,current)
        print(k,row['lower']['minimum'],row['top']['status'],row.get('binary'),
              row.get('replay',{}).get('status'),flush=True)
        save(path/(k+'.json'),row)
        records[k]=row
    verify_sources(loaded(lock)['scripts'])
    mark=save(path/'RESULTS.json',dict(prior=source,lock=lock,cases=records))
    pr.pack.export(path/'placement.json.gz',dict(schema=1,source=mark['sha256'],posterior=pv.POSTERIOR,
                   cases=records))
    print(mark)


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3])
