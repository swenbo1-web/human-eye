"""Verify all claims in the direct-light appendix. No LP or Blender is called."""
from pathlib import Path
import sys,time,math
from collections import Counter
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit_lamp as audit
import lamp_challenge
import proof_io
import lighting_sources as src
from paths import HERE,ensure_isolated,need,save

DIGEST='79d959896430f885e747c8da4627b04bbd6f2603b30a796b2ac4dbe77a693afd'
SUBSETS=('axis','five','disk_45','square_1','square_3')


def test(data,k,mask):
    j,answers,on,t=data
    exact=mask=='disclosed'
    rho=np.array([0.0005 if i in answers else 0.008 for i in range(len(t))])
    guess=j.target.copy()
    for i,code in answers.items():
        guess[i,2]=math.ldexp(code,-20)
    need(np.all(np.abs(guess[:,2]-t[:,2])*1.e3<=rho))
    target=t if exact else guess
    units=audit.prepare(j,on,target,answers,exact)
    need(k['faces']==len(units[0]) and set(k['decision'])==set(SUBSETS))
    ok=[]
    counter=[]
    for name in SUBSETS:
        v=k['decision'][name]
        if v['status']=='covered':
            need(not counter and v['lower_pm']>0)
            ok.append(name)
        else:
            need(v['status']=='counterexample')
            proposal=v['sample']
            x,y,z=proposal['point']
            if name=='disk_45':
                need(x*x+y*y<=z*z)
            if name=='axis':
                need(x==y==0)
            if name=='five':
                need((x,y)in[(0,0),(-z,0),(z,0),(0,-z),(0,z)])
            lim=1 if name!='square_3'else 3
            out=lamp_challenge.inspect(j.xyz,on,target,j.patch,answers,lim,proposal,exact)
            need(all(out[key]==v[key] for key in out))
            need(out['minimum_pm']-1<=proposal['value']*1.e12<=out['maximum_pm']+1)
            counter.append(name)
    # Nested domains. A valid endorsement on the widest automatically
    # certifies all narrower domains. Checked with the second derivation.
    result=audit.box(*units,ok[-1])
    need(result['status']=='covered'and result['lower_pm']>0, (mask,k['decision'],result))
    return dict(safe=ok,witness=counter,recalculated=result)


def run():
    start=time.perf_counter()
    z=proof_io.unbox(HERE/'lamps.json.gz',DIGEST)
    control=src.strokes()
    need(len(z['cases'])==len(control)==29)
    recovered={}
    for k,h in control.items():
        recovered[k]={m:test(h,z['cases'][k][m],m)for m in ('observed','disclosed')}
    totals={m:{t:dict(Counter('covered'if t in b[m]['safe']else 'counterexample'
                      for b in recovered.values()))for t in SUBSETS}for m in ('observed','disclosed')}
    need(z['totals']==totals)
    return dict(evidence=DIGEST,cases=recovered,counts=totals,elapsed_s=time.perf_counter()-start)


if __name__=='__main__':
    ensure_isolated()
    out=run()
    print(out['counts'],out['elapsed_s'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),out))
