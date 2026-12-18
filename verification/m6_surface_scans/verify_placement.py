"""All nine retrospective witnesses and cost lower bounds. Solver-free."""
from pathlib import Path
from fractions import Fraction as F
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,HERE,save,ensure_isolated
import verify_posterior as pv
import placement_run as run
import retrospective as rx
import factor_min as fm

PLACEMENT='9a15845b2293cf6349a13ad8d1dd9fef415fd362dd99bfbe51a35cfab0d3996b'


def inputs():
    a,b,order,base=pv.inputs()
    import gzip,hashlib,json
    raw=(HERE/'placement.json.gz').read_bytes()
    need(hashlib.sha256(raw).hexdigest()==PLACEMENT)
    # This supplemental package contains only changes against the base package in metres.
    extra=json.loads(gzip.decompress(raw))
    need(extra['schema']==1 and set(extra)=={'posterior','cases','source','schema'})
    need(extra['posterior']==pv.POSTERIOR and set(extra['cases'])==set(base))
    return a,b,order,base,extra['cases']


def audit():
    a,b,order,base,extra=inputs()
    reports={}
    for k in order:
        jobs,truth=pv.pr.inf.setup(a,b,k)
        e=extra[k]
        item=base[k][1]
        rec={}
        if 'first_pass'in e:
            need(e['first_pass']==2 and item['test']['status']=='constructed')
            table=pv.cc.Price(jobs,truth)
            minimum=fm.minimum(table.terms(item['plan']['prices']),table.out)
            need(minimum==item['proof'])
            primary=item['test']
            rec['method']='angular_and_truth'
        else:
            need(item['test']['status']=='excluded')
            plan=e['plan']
            table=rx.Costs(jobs,truth)
            minimum=fm.minimum(table.proof(plan['prices']),table.out)
            need(minimum==e['lower']and plan['prices']['arcs'])
            rec['fields']=len(plan['prices']['fields'])
            need(e['top']['ids']==pv.ordering(plan,table)[:16])
            primary=e['top']
            rec['method']='angular_and_tick_area'
            if 'binary'in e:
                rec['failed_relaxation']=pv.check_trial(primary,jobs,truth)
                need(primary['status']=='excluded')
                rec['method']='binary_and_tick_area'
                primary=e['replay']
                need(primary['ids']==run.SAVED)
                if 'actual'in e:
                    need(e['binary']['indices']==e['actual']['ids'])
                    rec['another_incumbent']=pv.check_trial(e['actual'],jobs,truth)
                    rec['solver_seconds']=e['binary']['elapsed_s']
        need(0<minimum['minimum']<=len(primary['ids'])==16)
        need(primary['status']=='constructed')
        rec['result']=pv.check_trial(primary,jobs,truth)
        rec['lower']=minimum['minimum']
        rec['ids']=primary['ids']
        reports[k]=rec
    return dict(prior=pv.POSTERIOR,post=PLACEMENT,primary_count=len(order),reports=reports)


if __name__=='__main__':
    ensure_isolated()
    z=audit()
    print({k:(r['lower'],round(r['result']['minimum_mm'],9))for k,r in z['reports'].items()})
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),z))
