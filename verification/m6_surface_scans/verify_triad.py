"""Eight upper bounds cover all choices of at most two readings for these realized ticks."""
from pathlib import Path
from collections import Counter
from itertools import combinations
import math,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,save,need,ensure_isolated
import triad as tr
from triad import va
import verify_rapid as sg
from prospect_protocol import window,io

DIGEST='afedc8ae9c912e8ed49dff2360864dc32e2b08690febf471fb67a745c609acd3'


def open_data():
    a,jobs,data=va.inputs()
    j,t,tag=jobs[tr.CASE]
    p=io.unbox(HERE/'triad.json.gz',DIGEST)
    need(tag=='foreclosed'and p['origin']==va.ARCHIVE and p['case']==tr.CASE)
    return a,j,t,p


def run():
    a,j,t,p=open_data()
    got=va.after.readings(j,t)
    eligible=p['nodes']
    need(eligible==sorted(got))
    allrows=p['tests']
    need(len(eligible)==82 and [q['locations']for q in allrows]==tr.catalogue(eligible))
    grades=[va.ticked(j,t,q,{i:got[i]for i in q['locations']})for q in allrows]
    need(all(q['status']=='excluded' for q in grades[:-1])and grades[-1]['status']=='constructed')
    tables=[set(q['locations'])for q in allrows[:8]]
    # Every answer interval fits its pre-reading interval. Hence shrinking
    # the target set cannot invalidate a stroke proven robust to all of it.
    for i,z in got.items():
        need(z in tr.ps.alphabet(j,i))
    bins=Counter()
    for n in range(3):
        for sub in combinations(eligible,n):
            proofs=[i for i,l in enumerate(tables)if l.issuperset(sub)]
            need(proofs)
            bins[proofs[0]]+=1
    others=[list(x) for x in combinations(eligible,2)if not any(set(x)<=c for c in tables[:2])]
    need(len(others)==6 and all(set(p)in tables for p in others))
    record=sg.af.unpack(HERE/'fast.json.gz',sg.FAST)['records'][tr.CASE]
    ids=window(j)
    cert=record['receipt']
    x=sg.af.Exact(j,ids).verdict(cert)
    need(sg.sg.replay(j,ids,cert)['outcome']==sg.sg.SKIP and x<=sg.sg.BOUND)
    need(math.ceil(x*10**9)==record['bound_pm'])
    return dict(archive=DIGEST,actual=[got[i]for i in tr.THREE],minimum_for_realized_answers=3,
        sizes=[len(x)for x in tables],coverage=bins,all_pairs=math.comb(len(eligible),2),
        checked_tables=grades,addresses=[b['locations']for b in allrows],remaining_pairs=others,
        center_sixteen=dict(ids=ids,all_answers_upper_pm=record['bound_pm']))


if __name__=='__main__':
    ensure_isolated()
    r=run()
    print(r['coverage'],r['checked_tables'][-1])
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),r))
