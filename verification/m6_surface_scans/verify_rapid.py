"""Frozen P zero-stage repeatability, mutation and counterfactual guard checks."""
from pathlib import Path
from collections import Counter
from copy import deepcopy
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,ensure_isolated,need
import verify_prospect as vp
import audit_fast as af
import screen_gate as sg
import prospect_protocol as pc
import proof_io as io

FAST='b826ee375224b6007d326e531cccac722d0366800a49c1f2188ab2b49e386f2f'


def mutations(j,ids,orig):
    proof=orig['receipt']
    need(sg.replay(j,ids,proof)['bound_pm']==orig['bound_pm'])
    trials=Counter()
    def reject(name,other,r,vertices=ids):
        v=sg.replay(other,vertices,r)
        need(v['outcome']==sg.DEFER,name)
        trials[name]+=1
    reject('untrusted_unit',j,dict(proof,unit='mm'))
    reject('missing_identity',j,dict(proof,content=None))
    reject('missing_prices',j,dict(proof,weights={}))
    reject('names_reversed',j,proof,ids[::-1])
    reject('missing_address',j,proof,ids[:-1])
    reject('duplicate_address',j,proof,ids[:-1]+ids[:1])
    reject('untyped_tie',j,dict(proof,split=1))
    reject('no_proof',j,None)
    reject('invalid_id',j,proof,[False]+ids[1:])
    for name,field,value in [('negative','budget',-.5),('nonnumeric','budget','0'),
            ('nan','budget',math.nan),('xs','probe',[]),('foreign_face','cuts',[[10**8,2,1,0.]]),
            ('invalid_support','cuts',[[0,1,2,-.1]]),('invalid_sign','cuts',[[0,-1,0.,0.,1.]]),
            ('invalid_direction','cuts',[[0,1.25,2,2.]]),('huge','budget',10**40)]:
        r=deepcopy(proof)
        r['weights'][field]=value
        reject(name,j,r)
    for name in ('source','target','sign','tri','protected','area'):
        c=deepcopy(j)
        i=ids[0]
        if name=='source':
            c.xyz[i,2]+=.0000001
        elif name=='target':
            c.target[i,2]+=.0000001
        elif name=='sign':
            c.sign*=-1
        elif name=='tri':
            c.tri[c.support[0]]=c.tri[c.support[0]][::-1]
        elif name=='protected':
            c.protected[i]=True
        else:
            c.support=c.support[::-1]
            c.patch=c.patch[::-1]
        if name in ('source','target','sign'):
            c.demand=1000.*c.sign*(c.target[:,2]-c.xyz[:,2])
        reject(name,c,proof)
    # An arbitrary legal perturbation to a multiplier may or may not pass.
    # If it does, it must still have an independent exact certificate.
    for rate in (.5,1.00001,1.5):
        r=deepcopy(proof)
        r['weights']['cuts'][0][-1]*=rate
        u=sg.replay(j,ids,r)
        if u['outcome']==sg.SKIP:
            need(math.ceil(af.Exact(j,ids).verdict(r)*10**9)==u['bound_pm']<=21000000)
        trials['price_rederived']+=1
    return trials


def run():
    sig=vp.ec.CHARTS
    body=HERE/'prospect.json.gz'
    report=HERE/'fast.json.gz'
    q=af.unpack(report,FAST)
    stamps=af.check(body,sig,report,FAST)
    a,d=vp.load()
    cost={}
    fails=[]
    trials=Counter()
    for k in a['ordered']:
        item=q['records'][k]
        j=pc.job(a,k)
        seen=sg.replay(j,pc.window(j),item['receipt'])
        need(all(seen[w]==item[w]for w in ('outcome','bound_pm')))
        if seen['outcome']==sg.SKIP:
            if not trials:
                trials+=mutations(j,pc.window(j),item)
            for mode in pc.ARMS:
                last=d['measurements'][d['histories'][k][mode][-1]]
                need(last['evidence']['status']!='constructed')
        if 'failure'in item['search'][-1]:
            fails.append(k)
    for mode in pc.ARMS:
        reads=scalars=retained=cold=0
        for k in a['ordered']:
            logs=d['histories'][k][mode]
            n=len(d['measurements'][logs[-1]]['prior_heights'])
            reads+=n
            cold+=len(logs)-1
            if k not in q['stopped']:
                retained+=n
                scalars+=len(logs)-1
        cost[mode]=dict(scalar=reads,starts=cold,remaining=retained,remaining_starts=scalars)
    need(not fails)
    return dict(input_sha256=FAST,verified=stamps,mutations=trials,observed_seconds=q['screen_and_replay_s'],
                replay_included_s=sum(v['replay_s']for v in q['records'].values()),retrospective=cost)


if __name__=='__main__':
    ensure_isolated()
    r=run()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),r))
    print(r['verified']['stopped'],r['retrospective'])
