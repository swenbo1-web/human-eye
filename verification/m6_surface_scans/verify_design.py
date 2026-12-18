"""Verify the evidence cost at freely chosen strokes. No optimizer calls."""
from pathlib import Path
import sys
from statistics import median
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,ensure_isolated,save,need
import ask_run as first
import precise_run as later
import price_bound
import finite_price
import price_table
import verify_band as vb
import certified_band as cb
import uncertainty_run as study
import band_finish as alternate
import proof_io as io

PRECISION='de19088ac720222d5915a89466e6557c7b69dc690c5783d2bea72929d66c1322'
STRESS='e961c4b34055b186c9fc4f1d40497104ebbe29a142dde6abc4ab8de6af241ee0'
MORE='3dd177c971848c8016734dad737331d92af0a8583aca574d47c6a1f4bd0a26db'
POLICIES=('P','C','D','F','M','all')


def files():
    def cases(filename,identity):
        return io.unbox(HERE/(filename+'.json.gz'),identity)['cases']
    prior=cases('prices',first.PRICES)
    a=cases('ask',later.ASK)
    b=cases('precise',PRECISION)
    u=cases('stress',STRESS)
    v=cases('stress_m',MORE)
    need(len(a)==32 and set(prior)==set(a)==set(b) and set(u).isdisjoint(v))
    return prior,a,b,{**u,**v}


def refute(jobs,pins,entry):
    test,note=alternate.shifted(jobs,set(pins),entry['side'],entry['field'])
    need(note==entry['info'] and entry['state']=='excluded')
    return vb.disprove(test,entry)


def check(jobs,record,extra):
    pins=record['pins']
    m=cb.Band(jobs,pins)
    status=record['status']
    if status=='constructed':
        key,meas=vb.result_key(m,record,False)
        return dict(success=True,measure=meas,signature=record['key']['sha256'])
    if status=='excluded':
        return dict(success=False,upper_mm=vb.disprove(m,record))
    need(status=='unknown' and extra is not None)
    return dict(success=False,upper_mm=refute(jobs,pins,extra),posthoc=True)


def prices(jobs,records):
    ret={}
    for label,plan in records.items():
        method=price_bound if label=='P' else finite_price
        proof=method.verify(jobs,plan['prices'])
        need(proof==plan['proof'])
        # Independent rearrangement retaining the global effect of the binary
        # variables. Discard every nonnegative remainder in every table.
        table=price_table.conditional(jobs,plan['prices'])
        c=table['constant']
        need(c>=0 and c/price_table.UNIT>=proof['real_lower']-1.1e-10)
        n=-(-c//price_table.UNIT)
        ret[label]=dict(cost=proof['real_lower'],minimum=proof['minimum'],
                     rearranged=c/price_table.UNIT,lower=max(n,proof['minimum']))
    return ret


def verify():
    prior,a,b,extra=files()
    rows={}
    used=set()
    checks=0
    for k,jobs,_ in study.inputs():
        given=first.positions(jobs,prior[k])
        for name,p in b[k]['prices'].items():
            matched,own=later.choices(jobs,prior[k],p)
            given[name]=matched
            if name=='M':
                given['all']=own
        tests={**a[k],**b[k]['tests']}
        need(set(given)==set(tests)==set(POLICIES))
        proof=prices(jobs,dict(P=prior[k],**b[k]['prices']))
        lo=max(t['lower']for t in proof.values())
        results={}
        for u in POLICIES:
            item=tests[u]
            ids=item['pins']
            need(ids==given[u] and len(set(ids))==len(ids))
            n=len(ids)
            if 'source'in item:
                t=item['source']
                need(t in results and set(tests[t]['pins'])==set(ids))
                ret=dict(**results[t],source=t)
            else:
                tag=k+'_'+u
                if item['status']=='unknown':
                    used.add(tag)
                ret=dict(**check(jobs,item,extra.get(tag)),count=n)
                checks+=1
            need(n==ret['count'] and (not ret['success']or n>=lo))
            results[u]=ret
        need(len({x['count'] for t,x in results.items()if t!='all'})==1)
        rows[k]=dict(prices=proof,lower=lo,tests=results)
        print(k,lo,[t for t in results if results[t]['success']],flush=True)
    need(set(rows)==set(a) and used==set(extra))
    summary=dict(unique=checks,additional=len(extra),above5=sum(t['lower']>5 for t in rows.values()),
                 above15=sum(t['lower']>15 for t in rows.values()),
                 lower_median=median(x['lower']for x in rows.values()))
    for name in POLICIES:
        s=[r['tests'][name]for r in rows.values()]
        summary[name]=dict(pass_count=sum(x['success']for x in s),
                            total_positions=sum(x['count']for x in s),
                            median_positions=median(x['count']for x in s))
    return dict(summary=summary,cases=rows)


if __name__=='__main__':
    ensure_isolated()
    d=verify()
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]).resolve(),d))
    print(d['summary'])
