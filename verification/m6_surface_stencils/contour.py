"""Post-reveal secondary search. The inner one-ring of confirmed rim
outliers is a separate fixed buffer. The main result is never replaced.
"""
from math import gcd
import stroke as s
from cone_path import certify as swept

__operator=swept.__globals__['proposal']


def options(points,limits,cushion=True,finer=True):
    first=swept(points,limits)
    if first['status']!='unresolved':
        return first
    anchors=set()
    bad={q for q in points if q not in s.IN and
         not limits[q][0]<=points[q][2]<=limits[q][1]}
    if cushion:
        anchors={p for p in s.IN if any(max(abs(p[0]-q[0]),abs(p[1]-q[1]))==1 for q in bad)}
    desired={}
    cap=3*s.U//5
    for p in s.IN:
        a,b=limits[p]
        h=points[p][2]
        d=max(a-h,min(b-h,0))
        if d and p not in anchors:
            desired[p]=min(cap,max(-cap,d))
    scales=[]
    if anchors:
        scales.extend(s.SCALES)
    if finer:
        for n in reversed(range(1,17)):
            m=gcd(n,16)
            if (n//m,16//m) not in s.SCALES:
                scales.append((n//m,16//m))
    base=[s.raw(*(points[p]for p in t))for t in s.TRI]
    goals={i:s.possible_normals(points,s.TRI[i],limits)for i in s.ACTIVE}
    tried=[]
    evidence=dict(before_buffer=first,buffer=[list(p)for p in sorted(anchors)],tests=tried)
    for n,d in scales:
        step=__operator(points,base,limits,desired,goals,n,d)
        if step['status']=='candidate':
            return dict(**step,route='buffer'if anchors else 'finer',**evidence)
        tried.append(step)
    return dict(status='unresolved',**evidence)


def blend(points,limits):
    return options(points,limits,cushion=False)


def certify(points,limits):
    return options(points,limits)
