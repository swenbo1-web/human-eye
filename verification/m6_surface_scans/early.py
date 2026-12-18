"""One, four, then sixteen current-reference vertex readings in a fixed final footprint.

A rank is never geometry evidence. Only the unrounded verifier applied to
the post-response set of surfaces permits advancing a research candidate.
"""
from pathlib import Path
import sys,time
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import focus_value as fv
import prune_alternate as pa

STAGES=(1,4,16)


def decision(j,near,answers,stream):
    start=time.perf_counter()
    need(stream in ('C','H')and 0<len(near)<=16 and len(near)==len(set(near)))
    need(len(answers)<len(near)and len(answers)in (0,1,4)and set(answers)<=set(near))
    k=min(next(w for w in STAGES if w>len(answers)),len(near))
    audit={}
    if len(near)==k or stream=='C':
        ids=[i for i in near if i not in answers][:k-len(answers)]
    elif not answers:
        ranking,scores,_=fv.Local(j,near).forecast(1)
        ids=ranking[:1]
        audit=dict(order=ranking,single=[[i,scores[i]] for i in near])
    else:
        need(k==4 and len(answers)==1)
        options=pa.around(j,near,4,answers)
        # Include a non-geometric competitor conditioned on the first real read.
        f=fv.Local(j,near)
        for point,tick in answers.items():
            f.set_answer(point,tick)
        order,single,_=f.forecast(1)
        extra=tuple(sorted(list(answers)+order[:3]))
        if extra not in options:
            options.append(extra)
        s=pa.simulate(j,near,options,answers,[0,1,-1,2,-2],1)
        def rank(r):
            v=np.minimum(s[r],1.25*fv.GATE)
            return (-sum(s[r]>fv.GATE),-round(float(v.sum()),9),
                    sum(near.index(i)for i in options[r]),r)
        chosen=min(range(len(options)),key=rank)
        ids=[i for i in near if i in options[chosen]and i not in answers]
        audit=dict(order=order,options=[list(t)for t in options],
                   scores=s.tolist(),winner=chosen)
    need(len(ids)+len(answers)==k==len(set(ids)|set(answers))and set(ids)<=set(near))
    return dict(stream=stream,step=k,additional=ids,previous=list(answers),
                audit=audit,seconds=time.perf_counter()-start)
