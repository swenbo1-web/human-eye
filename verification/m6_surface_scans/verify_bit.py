"""Check a one-bit policy after the price proof. No hidden reference or optimizer."""
from pathlib import Path
from collections import Counter
import sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,ensure_isolated,save,HERE,loaded,pin
import binary_witness as bw
from binary_witness import vc,ui,sw,ls,io,vr

BINARY='0171823766f271c357146b61e69d4fd283063a74321e06d9351ca1b53d128bfd'
FULL='175ebefa4f49495692ebb72af52ae945c2db76fed8172949e4e19165bae526e1'


def replay(cells):
    t0=time.perf_counter()
    j,prior,_,_,_=ui.br.inputs()
    keys=bw.menu()
    doc=io.unbox(HERE/'binary.json.gz',BINARY)
    need(doc['prior']==ls.W[1]and {int(i):tuple(v)for i,v in doc['conditions'].items()}==bw.RULES)
    records={(u['i'],u['x']):u for u in doc['rows']}
    need(len(records)==len(doc['rows'])==11)
    results={}
    inspected=Counter()
    for raw,d in cells['decisions'].items():
        i=int(raw)
        alphabet=vc.ev.checked(j,prior,i)
        need(alphabet==sorted(map(int,d['codes'])))
        successes=[]
        for q in alphabet:
            row=d['codes'][str(q)] if str(q)in d['codes']else d['codes'][q]
            choose=i in keys and bw.relation(i,q)
            if not choose:
                need(row['status']=='excluded'and row['upper_pm']<=vc.ev.GY)
                inspected['refused']+=1
                continue
            need(row['status']=='constructed')
            item=records.pop((i,q))
            need(item['result']['key']==keys[i])
            s=prior|{i:q}
            h=sw.supplement(j,ls.pc.ps.model(j,s).jobs[0],s,item)
            successes.append(dict(q=q,key=h['key'],gain_mm=h['nominal']['gain_nominal_mm'],
                               lower_mm4=h['balance'],lower_scaled=h['cover']['minimum_pm']))
            inspected['yes']+=1
        if successes:
            need(len(successes)<len(alphabet)and len({r['key']for r in successes})==1)
            results[i]=dict(alphabet=[min(alphabet),max(alphabet)],
                            refused=len(alphabet)-len(successes),accepted=successes)
    need(not records and len(results)==3 and inspected==Counter(yes=11,refused=777))
    return dict(coverage=dict(inspected),binary=BINARY,details=results,prior=ls.W[1],
                elapsed_s=time.perf_counter()-t0)


if __name__=='__main__':
    ensure_isolated()
    if len(sys.argv)==3:
        p=pin(sys.argv[1])
        need(p['sha256']==FULL)
        data=loaded(p)
    else:
        need(len(sys.argv)==1)
        data=vc.audit()
    out=replay(data)
    print(out['coverage'])
    if len(sys.argv)==3:
        print(save(Path(sys.argv[2]),out))
