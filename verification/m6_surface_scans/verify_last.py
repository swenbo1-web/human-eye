"""Finish all choices for the 16th response, given a particular set of 15.

Pair with the 'codes', 'twilight', 'exchange', and 'partition' checks.
The 50 not-yet-selected addresses have already been covered there.
The 51st is the discarded measurement 850 itself.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,ensure_isolated,HERE,save
import budget_owner as bo
import verify_swaps as sw
from one_more import calibration,ls,io,vp


def choices():
    j,a,p=calibration()
    u=io.unbox(HERE/'untouched.json.gz',bo.UNTOUCHED)
    need(u['source']==bo.LAST)
    domain={v for f in j.tri[j.actual_faces].tolist()for v in f if j.moving[v]and j.demand[v]>.03}
    need(len(domain)==66 and set(a)<domain and len(a)==15 and 850 not in a)
    after={v:sw.ev.checked(j,a,v)for v in sorted(domain-set(a))}
    need(set(u['rows'])==set(map(str,after[850])))
    bounds={}
    for code in after[850]:
        note=u['rows'][str(code)]
        need(note['status']=='excluded')
        proof=sw.negative(j,a|{850:code},note)
        bounds[code]=proof['upper_pm']
    paths=vp.ve.evidence()
    active={}
    for i,alphabet in after.items():
        if i==850:
            continue
        yes=[x for x in alphabet if paths.get((i,850,x),{}).get('status')=='constructed']
        if i not in p:
            need(not yes)
            continue
        d,q=p[i]['relation']
        need(yes==[x for x in alphabet if (x-q)*d>=0])
        need(0<len(yes)<len(alphabet))
        active[i]=yes
    need(active=={834:[-328,-327],849:[-1000,-999,-998,-997]})
    total=sum(map(len,after.values()))
    need(total==804)
    return dict(arms=len(after),codes=total,possible=active,total_possible=6,excluded=798,
                known_lower_information_bound_bits=1,untouched=bounds,
                dependencies=['codes','twilight','exchange','partition'])


if __name__=='__main__':
    ensure_isolated()
    answer=choices()
    print(answer)
    if len(sys.argv)>1:
        print(save(Path(sys.argv[1]),answer))
