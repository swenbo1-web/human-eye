"""Open only after all measured decisions have been sealed. No engineering retries."""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,loaded,save,read,need,ensure_isolated,verify_sources
import response_run as owner
import response_trial as rt
import pack


def realized(jobs,record):
    # The acquisition covers the full registered geometry. The motion mask
    # and support for evaluation stay fixed. A measured target is not a mask.
    result=[]
    for j,h in zip(jobs,record['answers'],strict=True):
        idx=h['indices']
        need(len(idx)==len(set(idx))==len(h['z_m'])and all(0<=i<j.n for i in idx))
        z=j.target.copy()
        z[idx,2]=h['z_m']
        no_move=set(idx)-set(np.flatnonzero(j.moving).tolist())
        need(not no_move.intersection(j.patch.ravel().tolist()))
        fresh=rt.stroke.Problem(j.xyz,z,j.tri,np.flatnonzero(j.moving),j.support,j.sign)
        need(np.array_equal(fresh.free,j.free))
        result.append(fresh)
    return tuple(result)


def effect(jobs,y):
    z=[rt.io.independent(j,y)for j in jobs]
    c=rt.agreement.state(jobs,y)
    g=min(a['gain']for a in z)
    for row,q in zip(z,c['sides']):
        need(len(row['faces_worse'])==q['worse']and abs(row['gain']-q['stats']['improved_mm'])<1.e-10)
    return dict(minimum_mm=g,passes=bool(c['verified']and g>.021),sides=z)


def score(jobs,key,decision,truth):
    actual=realized(jobs,truth)
    results={'inherited':effect(actual,key)}
    for label in ('centers','intervals'):
        row=decision[label]
        if row['status']=='constructed':
            y=rt.io.key(jobs[0].xyz,row['key'])
            results[label]=effect(actual,y)
    return results


def reveal(root,out):
    gate=pin(out/'DECISIONS.json')
    cert=loaded(gate)
    inp=loaded(cert['delivered'])
    need(len(cert['cases'])==16 and set(cert['cases'])==set(inp))
    lock=read(out/'LOCK.json')
    verify_sources(lock['methods'])
    notes={k:loaded(v)for k,v in cert['cases'].items()}
    for k,s in notes.items():
        need(s['call']==inp[k]['ticket']['call'])
    first=read(out/'OPEN_FIRST_FAILURE.json')
    need(first['decisions']==gate and loaded(first['exposed'])==read(out/'TRUTH.json'))
    need(read(out/'OPEN.json')['decisions']==gate)
    truth=pin(out/'TRUTH.json')
    records=loaded(truth)
    hidden=loaded(lock['unopened'])
    jobs,key=rt.baseline()
    ids,labels,expected=owner.variations(jobs,hidden['seed'])
    need(labels==hidden['conditions']and expected==loaded(lock['setup'])['cases'])
    rows={}
    for k,s in notes.items():
        r=records[k]
        actual=realized(jobs,r)
        for j,t,z in zip(jobs,actual,expected[k],strict=True):
            goal=j.target.copy()
            goal[ids,2]+=np.array(z)*.001
            need(np.array_equal(goal.astype('<f4'),t.target))
        scorecard=score(jobs,key,s,r)
        for name,q in scorecard.items():
            if name=='intervals' or (name=='inherited' and s[name]['robust']) or (
                       name=='centers' and s[name]['stress']['robust']):
                need(q['passes'])
        rows[k]=dict(index=labels[k],effects=scorecard,conclusion=rt.gate(s['intervals']))
        print(k,labels[k],rows[k]['conclusion'],
              [(n,round(q['minimum_mm'],6),q['passes'])for n,q in scorecard.items()],flush=True)
    final=save(out/'FINDINGS.json',dict(locked=gate,truth=truth,results=rows))
    pack.export(out/'responses.json.gz',dict(schema=1,units='metres',source=final['sha256'],
             ids=ids,seed=hidden['seed'],cases={k:dict(inputs=inp[k],truth=records[k],
                   predicted=notes[k],score=rows[k])for k in notes}))
    print(final)


if __name__=='__main__':
    ensure_isolated()
    root=Path(sys.argv[1]).resolve(strict=True)
    need(Path(sys.argv[2]).name==sys.argv[2] and sys.argv[2].startswith('response_'))
    reveal(root,root/sys.argv[2])
