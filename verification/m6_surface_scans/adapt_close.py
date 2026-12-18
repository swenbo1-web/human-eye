"""Supplement to the one unresolved intermediate read. The operational log stays frozen."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,save,read,pin,ensure_isolated,HERE
import verify_adapt as va
import response_trial as rt
import response_score as rs
import response_oracle as ro
import height_proof as hp


def data():
    src=rt.io.unbox(HERE/'adapt.json.gz',va.ADAPT)['stages']
    other=rt.io.unbox(HERE/'responses.json.gz',ro.HASH)['cases']
    debt=[(k,q)for rows in src.values()for k,q in rows.items()if q['verdict']['status']=='unknown']
    need(len(debt)==1 and debt[0][0]=='U02_largest')
    _,q=debt[0]
    jobs,old=rt.baseline()
    p=q['payload']
    updated=rt.pending(jobs,p['values'],p['ticket'])
    m=rt.fr.reading(updated,q['offer']['measure'],rt.R)
    return m,q['verdict']['geometry'],jobs,other['U02']['truth']


def verify(row):
    m,q,jobs,t=data()
    y,stats=hp.check(m,q,rt.R,row)
    actual=rs.effect(rs.realized(jobs,t),y)
    need(actual['passes'])
    return dict(score=stats,actual_mm=actual['minimum_mm'],margin_mm4=[
         d['proof']['margin_mm4'] if 'proof'in d else None for d in row['energy']])


if __name__=='__main__':
    ensure_isolated()
    if len(sys.argv)>1:
        root=Path(sys.argv[1]).resolve(strict=True)
        rt.cones.runtime(Path(sys.argv[2]).resolve(strict=True))
        rt.intake.install(read(root/'runtime/DEPLOY.json'))
        m,q,_,_=data()
        item=hp.tighten(m,q,rt.u.snapshot(root,rt.TAG),rt.R)
        receipt=save(root/'ADAPT_CLOSE.json',dict(prior=va.ADAPT,proof=item,posthoc=verify(item)))
        print(receipt)
    else:
        item=read(HERE/'ADAPT_CLOSE.json')
        need(item['prior']==va.ADAPT and item['posthoc']==verify(item['proof']))
        print(item['posthoc'])
