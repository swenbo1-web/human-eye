"""Refine a narrow interval between energy loss and illumination loss.

Bisection is a proposal rule only. Neither exact visibility nor binary
rounding is assumed monotone. A failure to locate a stroke is inconclusive.
"""
import relief_exchange as ex
import reilluminate as relit


def dyadic(v,y,checker):
    lo,hi=960000,1000000
    steps=[]
    for _ in range(11):
        mid=(lo+hi)//2
        h=checker.layout.encoded(v.ids,ex.stroke.encode(v.j,y*(mid/1000000.)))
        note,trial=checker.reason(h)
        steps.append(dict(note,millionths=mid))
        if trial is not None:
            return trial,steps
        if note['outcome']in ('below_nominal','robust_unknown'):
            lo=mid
        else:
            hi=mid
    return None,steps


def solve(j,answers,view):
    v,series,meta=ex.propose(j,answers)
    checker=relit.Issue(j,answers,ex.ag.zero(j),view,3,'original')
    attempts=[]
    for idx in range(min(3,len(series))):
        _,w,y=series[-1-idx]
        trial,steps=dyadic(v,y,checker)
        attempts.extend(steps)
        if trial:
            return dict(meta,status='constructed',attempts=attempts,trial=trial)
    return dict(meta,status='open',attempts=attempts)
