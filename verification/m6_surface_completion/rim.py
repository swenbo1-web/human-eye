"""Can a *perfectly intact* centre explain these observations if one
unknown outer band may be unreliable? Exact elimination over R, not a fit.
"""
from pathlib import Path
import math,sys,gzip,json
from collections import Counter
from fractions import Fraction as F
from zipfile import ZipFile
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plate as p, oracle as o, score, leak, check
from oracle import must

BANDS = [np.rot90(np.arange(81).reshape(9,9),i).ravel()[:18].tolist()for i in range(4)]


def elimination(band):
    # g = K z in clamped biharmonic coordinates. The side varies 10 full rows of g.
    varying = o.K[:,band]
    rows = [i for i,line in enumerate(varying) if any(line)]
    keep = [i for i in range(25) if i not in rows]
    block=varying[rows,:]
    must(len(rows)==10 and o.definite(block@block.T))
    cov,den = p.exact_inverse(o.H[np.ix_(keep,keep)])
    # If the interior can ALSO be wrong, even a perfect plate fit, given
    # unrestricted values on a single band, leaves every interior height unbounded.
    must(np.any(o.R@varying!=0,axis=1).all())
    L=o.K[keep,:]
    return L.T@cov@L,den


PROJECTIONS=[elimination(i) for i in BANDS]


def closest(z):
    current=np.array(z,dtype=object)
    return min((F(current@B@current,n),k)for k,(B,n)in enumerate(PROJECTIONS))


def example(z,k):
    # Construct the closest explanation by only changing this band.
    g=o.K@np.array(z,dtype=object)
    band=BANDS[k]
    cols=o.K[:,band]
    rows=[i for i,line in enumerate(cols) if any(line)]
    keep=[i for i in range(25)if i not in rows]
    X=cols[rows,:]
    A,d=p.exact_inverse(o.H[np.ix_(keep,keep)])
    U,v=p.exact_inverse(X@X.T)
    aim=o.H[np.ix_(rows,keep)]@A@g[keep]-g[rows]*d
    shift=X.T@U@aim
    now=np.array(z,dtype=object)*(v*d)
    now[band]+=shift
    minimum=o.excess(now)/(v*d)**2
    must(minimum==closest(z)[0])
    return [float(F(int(t),v*d*o.UNIT))for t in shift]


def summary():
    vals={}
    with ZipFile(check.HERE/'trials.zip')as bag:
        for phase in ('dev','head'):
            _,materials,tasks,keys,res,actual=check.read_cases(bag,phase)
            freq=Counter()
            for key,(name,j,kind) in keys.items():
                item=actual[key]
                if kind=='control' or not item['scores']['relative']['check']:
                    continue
                freq['considered']+=1
                gain=item['scores']['relative']['check']['qualified']
                minimum,band=closest(tasks[key]['z'])
                for q in (1,3):
                    if minimum<=(q*tasks[key]['radii']['relative'])**2:
                        freq[f'q{q}_veto']+=1
                    else:
                        freq[f'q{q}_survive']+=1
                        freq[f'q{q}_validated']+=int(gain)
            for name,m in materials.items():
                charts=score.charts(m)
                radii,excess=score.radii(charts)
                w=[score.whole(c)-r for c,r in zip(charts,excess)]
                for label,j in [('central',4),('high_observed',int(np.argmax(excess))),
                                ('high_edge',int(np.argmax(w)))]:
                    freq[label]+=1
                    freq[label+'_missed']+=int(excess[j]>radii[j]['relative']**2)
            vals[phase]=freq
    cases=leak.prepare()
    rows=json.loads(gzip.decompress(check.checked(check.HERE/'stress.json.gz',
        'e6be38d91c0ceedc391c28e3e77cf9a4540a93878026a1543ea35360159f25a2')))
    seen=leak.verify(cases,rows)
    bad=Counter()
    largest_key=seen['largest'][0][1]
    for k,row in rows.items():
        if row['out']['result']!='construct':
            continue
        truth,_,_,mode,sgn=cases[k]
        z=leak.change(truth,mode,sgn)
        minimum,band=closest(z)
        if k==largest_key:
            vals['example']=dict(key=k,band=band,min_bending_mm=math.sqrt(minimum)/p.TICK,
                                 allowed_mm=row['radius']/p.TICK,
                                 height_add_mm=example(z,band))
        for q in (1,3):
            if minimum<=(q*row['radius'])**2:
                bad[f'q{q}_veto']+=1
    return dict(primary=vals,stress=seen,stress_veto=bad)


if __name__=='__main__':
    s=summary()
    print(s)
    if len(sys.argv)==2:
        print(o.write(sys.argv[1],s))
    else:
        must(o.data(check.HERE/'RIM.json')==json.loads(json.dumps(s)))
