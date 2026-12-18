"""Independent solver-free replay of M. Validate host receipts, all offers and proof statuses."""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import hashlib,sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,save,hashed,HERE,ensure_isolated
import proof_io as io
import response_trial as rt
import response_score as effect
import verify_responses as check
import next_read as nr
import verify_band as vb
import height_proof as hp
import museum_worker as mw
import museum_plan as mp

CHARTS='a2f34c01a80feb638a6680ec72484aeea7ece872f53b706db210bc2f383a8801'
MEASUREMENTS='02cfaf9398027896667a72e60c0cafb59b95776e696bcfaa3d305ea31a25b6b7'
SEAL='7ef463fb4f129bde30cd7dbe731823cd423edf603a4192bf484c129c0de95285'
SECRET='c5aae141f2bce3bb1f6af18a7cce152c8307430d823d51876ba392a1766a47d6'


def inputs():
    a=io.unbox(HERE/'museum.json.gz',CHARTS)
    b=io.unbox(HERE/'measurements.json.gz',MEASUREMENTS)
    need(MEASUREMENTS and CHARTS==b['charts']and SEAL==b['planned'])
    need(a['schema']==b['schema']==1 and a['units']==b['units']=='metres')
    need(len(a['statuses'])==54 and set(a['ordered'])==set(a['pairs'])==
         set(b['cases'])==set(b['heldout'])==set(b['scores']))
    need(hashed(('{"generation":1,"randomness":"'+b['salt']+'"}\n').encode())==SECRET)
    return a,b


def actual(name,jobs,seed,record):
    truth=effect.realized(jobs,record)
    need(len(seed)==64 and record['call']=='reveal-'+name)
    a,b=jobs
    pts=[i for i in range(a.n)if a.moving[i]and b.moving[i]and min(a.demand[i],b.demand[i])>.04]
    for side,(pred,target,rep)in enumerate(zip(jobs,truth,record['answers'],strict=True)):
        s=pred.target.copy()
        for i in pts:
            val=hashlib.sha256(f'{seed}/{name}/{side}/{i}'.encode()).digest()[0]
            s[i,2]+=(.006 if val%2 else -.006)*.001
        need(sorted(rep['indices'])==pts and len(pts)==rep['count'])
        need(np.array_equal(s.astype('f'),target.target)and np.array_equal(pred.free,target.free))
        need(np.array_equal(pred.moving,target.moving)and np.array_equal(pred.support,target.support))
        need(max(abs(pred.target[:,2]-target.target[:,2]))<.00601/1000)
    return truth


def proposed(arm,jobs,prior,row):
    q=row['selection']['result']
    src=jobs if prior is None else rt.pending(jobs,prior['values'],prior['ticket'])
    seen=[] if prior is None else prior['ticket']['ids']
    need(not seen or (arm=='R'and len(seen)==8))
    a,b=src
    # Reconstruct the eligible support and both deterministic controls.
    ids=set(int(i)for f in a.actual_faces for i in a.tri[f])
    eligible=[i for i in ids if a.moving[i]and b.moving[i]and i not in seen and
              min(a.demand[i],b.demand[i])>.030]
    quota=min(8 if arm=='R'else 16,len(eligible))
    need(set(eligible)==set(nr.available(src,seen)))
    if q['status']!='proposed':
        need('choice'not in row and 'response'not in row)
        need((q['status']=='no_question'and not eligible)or q['status']=='unverified')
        return None
    need(q['arm']==arm and q['round']==1+int(bool(seen))and q['batch']==quota>0)
    top=q['plan']['top']
    need(len(set(top))==len(top)==quota and set(top)<=set(eligible)and q['ids']==seen+top)
    need(q['count_protected']==sum(int(a.protected[i])for i in q['ids'])and
         q['count_immobile']==sum(int(a.locked[i])for i in q['ids']))
    if arm in ('C','D')or quota==len(eligible):
        key=(lambda i:(-min(float(a.demand[i]),float(b.demand[i])),i))if arm=='D'else(
            lambda i:(float(np.linalg.norm(a.mm[i,:2])),i))
        need(sorted(eligible,key=key)[:quota]==top)
    else:
        # The ranking used unrounded masses. The portable audit permits ties
        # within the precision of the recorded masses, retaining the real IDs.
        logs=q['plan']['trace']
        need(logs and not any('abort'in x for x in logs))
        weights=dict(logs[-1]['additional'])
        need(len(weights)==len(logs[-1]['additional'])and set(weights)<=set(eligible))
        need(all(-1.e-7<=x<=1+1.e-7 for x in weights.values())and sum(weights.values())<=quota+1.e-6)
        remaining=[weights.get(i,0.)for i in eligible if i not in top]
        need(min(weights.get(i,0.)for i in top)+1.e-8>=max(remaining,default=0.))
    return seen+top


def dual(row,pair,ids,truth,result):
    state=row['status']
    if state=='unverified':
        need(result is None and 'error'in row)
        return dict(status=state,why=row['error'])
    need(row['locations']==list(ids))
    m=rt.fr.reading(pair,ids,rt.R)
    rec=row['row']
    if 'supplement'in row:
        extra=row['supplement']
        need(state==extra['status']and rt.gate(rec)=='unknown')
        if state=='unknown':
            need(result is None)
            return dict(status='unknown')
        y,_=hp.check(m,rec,rt.R,extra)
        need(state=='constructed')
        report=dict(status=state,extra=True)
    else:
        need(state==rt.gate(rec))
        if state=='unknown':
            need(result is None)
            return dict(status='unknown')
        y,report=check.check_decision(m,ids,rec)
    if y is None:
        need(state=='excluded'and result is None)
        return report
    return real(y,truth,rec,report,result)


def real(y,truth,rec,report,result=None):
    test=effect.effect(truth,y)
    need(test['passes']and not any(q['faces_worse']for q in test['sides']))
    need(test['minimum_mm']>.021)
    if result is not None:
        need(result['passes']and result['worse']==0 and abs(test['minimum_mm']-result['minimum_mm'])<1.e-11)
        for a,b in zip(test['sides'],result['sides'],strict=True):
            need(not b['faces_worse']and abs(a['gain']-b['gain'])<1.e-11)
    j=truth[0]
    shift=(io.endpoint(j,y)-j.xyz[:,2])*1000
    need(not np.any(shift[j.locked]))
    return dict(report,key=rec['key']['sha256'],minimum_mm=test['minimum_mm'],
         actual_mm=[q['gain']for q in test['sides']],vertices=int(np.count_nonzero(shift)),
         peak_mm=float(max(abs(shift))),dose_mm=float(sum(abs(shift))))


def oracle(truth,rec):
    box=rt.cb.Band(truth,sorted(set(truth[0].patch.ravel().tolist())))
    state=rec['status']
    if state=='constructed':
        y,_=vb.result_key(box,rec,False)
        return real(y,truth,rec,dict(status=state))
    if state=='excluded':
        return dict(status=state,upper_mm=vb.disprove(box,rec))
    need(state in ('unknown','unverified'))
    return dict(status=state)


def inspect():
    a,z=inputs()
    calls=set()
    heights=0
    results={}
    for name in a['ordered']:
        jobs=mw.jobs(a,name)
        entry=z['cases'][name]
        held=z['heldout'][name]
        true=actual(name,jobs,z['salt'],held)
        score=z['scores'][name]
        code=entry['baseline']['result']
        need(entry['baseline']['code']==name)
        base=dual(code,jobs,[],true,score['baseline'])
        best=oracle(true,score['perfect'])
        arms={}
        for arm in ('C','D','B','R'):
            seq=entry['arms'][arm]
            need(1<=len(seq)<=(2 if arm=='R'else 1))
            prior=None
            selected=[]
            times=[]
            for n,(row,target)in enumerate(zip(seq,score['actual'][arm],strict=True)):
                need(row['selection']['code']==name+'~'+arm)
                order=proposed(arm,jobs,prior,row)
                cost=row['selection']['seconds']
                if order is None:
                    selected.append(dict(status=row['selection']['result']['status'],ids=[]))
                    times.append((cost,0))
                    need(target is None)
                    continue
                outcome=row['choice']
                need(outcome['code']==row['selection']['code'])
                times.append((cost,outcome['seconds']))
                reply=row['response']
                ticket=reply['ticket']
                need(ticket['ids']==order and ticket['call']not in calls)
                calls.add(ticket['call'])
                if n:
                    need(order[:8]==prior['ticket']['ids']and ticket['binding']==prior['ticket']['binding'])
                    for p,q in zip(prior['values']['answers'],reply['values']['answers'],strict=True):
                        need(p['values']==q['values'][:8])
                anchor=rt.pending(jobs,reply['values'],ticket)
                query=dict(held,call=ticket['call'],ids=order)
                count=check.intact(jobs,true,anchor,query,reply['values'],order)
                need(count==2*len(order))
                heights+=count
                verdict=dual(outcome['result'],anchor,order,true,target)
                selected.append(dict(verdict,ids=order))
                prior=reply
            once=selected[0]
            more=(arm=='R'and once['status']in ('unknown','excluded')and len(once['ids'])==8)
            need(more==(len(seq)==2))
            arms[arm]=dict(status=selected[-1]['status'],rounds=selected,asked=len(
                         prior['ticket']['ids'])if prior is not None else 0,
                         received=sum(2*len(r['ids'])for r in selected),
                         select_s=math.fsum(a for a,b in times),solve_s=math.fsum(b for a,b in times))
            if arms[arm]['status']=='constructed':
                need(best['status']!='excluded')
        eligible=len(nr.available(jobs,[]))
        results[name]=dict(eligible=eligible,baseline=base,oracle=best,**arms)
    grouped={}
    for key in ('baseline','C','D','B','R','oracle'):
        series=[q[key]for q in results.values()]
        ok=[k for k,r in results.items()if r[key]['status']=='constructed']
        grouped[key]=dict(states=dict(Counter(x['status']for x in series)),
              success_ids=ok,sources=len(set(k[2:4]for k in ok)),sites=len(set(k[:5]for k in ok)))
        if key in mp.ARMS:
            grouped[key].update(first=sum(x['rounds'][0]['status']=='constructed'for x in series),
              locations=sum(r['asked']for r in series),returned_heights=sum(r['received']for r in series),
              select_s=math.fsum(r['select_s']for r in series),solve_s=math.fsum(r['solve_s']for r in series))
    need(sum(q.get('returned_heights',0)for q in grouped.values())==heights)
    return dict(planned=108,sites=54,eligible=len(a['ordered']),sources=len(set(
        k[2:4]for k in a['ordered'])),reviewed_tickets=len(calls),verified_ticks=heights,
        conclusions=grouped,cases=results)


if __name__=='__main__':
    ensure_isolated()
    z=inspect()
    print({k:r['states']for k,r in z['conclusions'].items()})
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),z))
