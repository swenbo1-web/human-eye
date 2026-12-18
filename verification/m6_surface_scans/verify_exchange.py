"""Recompute the non-inherited part of the 16-address question table.

The separately replayed 'codes' check discharges the 777 larger-evidence
exclusions. 'twilight' verifies a distinct, harder light cover. This check
recomputes the other per-answer witnesses. The complete tree audit is
performed in verify_partition.py. No realized target or optimizer used.
"""
from pathlib import Path
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import exchange_tree as et
from verify_swaps import ls,io,supplement,negative,ev
import verify_twilight as vt
import numpy as np

ROOTS='130a077aed4ff150bf87d36c4777bc940a94d2aeaa75c1485be6a8dd2bcfc958'
sp=et.sp
ep=sp.ep


def id3(row):
    return row['i'],row['v'],row['x']


def evidence():
    r=io.unbox(HERE/'exchange.json.gz',ep.PRIOR)
    p=io.unbox(HERE/'exchange_more.json.gz',sp.MORE)
    root=io.unbox(HERE/'exchange_root.json.gz',ROOTS)
    need(p['prior']==ep.PRIOR and root['prior']==sp.MORE)
    need(r['prior']==ep.one.vb.BINARY)
    tables=dict(zip([id3(x)for x in r['rows']],r['rows'],strict=True))
    pending=[x for x in r['rows']if x['status']=='open']
    need([id3(x)for x in pending]==[id3(x)for x in p['rows']])
    need(len(pending)==14 and len(tables)==len(r['rows'])==176)
    for n,row in enumerate(p['rows']):
        z=id3(row)
        if str(n)in root['trees']:
            need(row['status']=='open')
            tables[z]=dict(status='verify_tree',tree=root['trees'][str(n)])
        elif n==5:
            need(z==(834,879,-325) and row['status']=='open')
            tables[z]=dict(status='twilight',trial=vt.load()['positive'])
        else:
            tables[z]=row
    return tables


def verify():
    start=time.perf_counter()
    j,a,y,w,planned=ep.one.inputs()
    tab=evidence()
    need(len(a)==16 and list(tab)==planned)
    full_codes={i:ev.checked(j,a,i)for i in sorted(a)}
    need(all(0.<=abs(q/2**20-float(j.target[i,2]))*1000<=.0075 and q in full_codes[i]
             for i,q in a.items()))
    results={}
    part=0
    for (i,v,x),row in tab.items():
        need(i not in a and v in a and x in ev.checked(j,a,i))
        s={k:z for k,z in a.items()if k!=v}|{i:x}
        need(len(s)==16)
        m=ls.pc.ps.model(j,s)
        t=m.jobs[0]
        need(t.sign==j.sign and np.array_equal(j.free,t.free)and np.array_equal(j.locked,t.locked))
        label=f'{i}_{v}_{x}'
        if row['status']=='constructed':
            result=supplement(j,t,s,dict(status='constructed',result=row['trial']))
        elif row['status']=='excluded':
            result=negative(j,s,row)
        elif row['status']=='verify_tree':
            result=dict(status='excluded',**et.ed.ec.audit(j,s,row['tree']))
            part+=1
        elif row['status']=='twilight':
            result=dict(status='constructed',reference=vt.SHA,key=row['trial']['key']['sha256'])
        else:
            need(row['status']=='open')
            result=dict(status='pending')
        results[label]=result
    yes=[label for label,r in results.items()if r['status']=='constructed']
    wait=[label for label,r in results.items()if r['status']=='pending']
    need(len(yes)==40 and len(wait)==5 and part==6)
    return dict(known=results,seconds=time.perf_counter()-start,constructed=yes,requires_tree=wait,
           direct_exclusions=len(results)-len(yes)-len(wait),inherited=777*16)


if __name__=='__main__':
    ensure_isolated()
    out=verify()
    print(len(out['constructed']),out['direct_exclusions'],out['requires_tree'])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),out))
