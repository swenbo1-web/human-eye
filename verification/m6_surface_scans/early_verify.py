"""Independent ordering and geometric checks for both development and prospective P.

No optimizer is imported at runtime. The question score is never needed to verify a solution.
"""
from collections import defaultdict
from pathlib import Path
import sys,math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
import prospect_protocol as pc
import verify_pivot as vp
from verify_pivot import vl,paired_stress,integer,lattice_audit,GRID
import verify_museum as vm


def selection(j,near,arm,answers,q):
    n=len(answers)
    need(q['stream']==arm and q['previous']==list(answers))
    k=q['step']
    need(n in (0,1,4)and k==min(len(near),{0:1,1:4,4:16}[n]))
    audit=q['audit']
    got=q['additional']
    if k==len(near)or arm=='C':
        need(not audit)
        selected=[i for i in near if i not in answers][:k-n]
    elif n==0:
        data=audit['single']
        need([v for v,s in data]==near and all(len(s)==2 for i,s in data))
        def grade(row):
            i,s=row
            return (-sum(x>.021 for x in s),-round(min(s),9),-round(sum(s),9),
                    float(j.mm[i,:2]@j.mm[i,:2]),i)
        need(audit['order']==[i for i,s in sorted(data,key=grade)])
        selected=audit['order'][:1]
    else:
        rows=audit['options']
        scores=audit['scores']
        need(len(rows)==len(scores)and all(len(s)==5 for s in scores))
        need(all(t==sorted(set(t))and len(t)==4 and set(answers)<set(t)<=set(near)for t in rows))
        def rule(z):
            s=scores[z]
            return (-sum(u>.021 for u in s),-round(sum(min(a,.021*1.25)for a in s),9),
                    sum(near.index(v)for v in rows[z]),z)
        choice=min(range(len(rows)),key=rule)
        need(audit['winner']==choice)
        selected=[i for i in near if i in rows[choice]and i not in answers]
    need(got==selected and set(got).isdisjoint(answers))
    return got


def stresses(m,step):
    """Independently assemble integer columns, including active non-negativity."""
    rem=vp.groups(m)
    terms=defaultdict(int)
    forced=set()
    need(step['active']==len(set(rem.values())))
    for f,u,z in step['rows']:
        need(type(z)is int and z>0 and type(u)is int)
        if f is None:
            need(u in rem.values())
            terms[u]+=z
            continue
        need(type(f)is int and f in m.rows and 0<=u<len(m.rows[f][2]))
        for i,g in vl.row(m,u,f).items():
            if i in rem:
                terms[rem[i]]+=g*z
        forced.add(f)
    need(forced and sorted(forced)==step['forced']and not any(terms.values()))
    for f in forced:
        m.parallel[f]='stress'
    added=0
    while True:
        comps=paired_stress.combine([m.rows[f][0]for f in m.parallel])
        c={i:min(comp)for comp in comps for i in comp}
        new=[]
        for f,(tri,normal,corners)in m.rows.items():
            if f in m.parallel or not set(m.initial).intersection(tri):
                continue
            labels=[c.get(i,i)for i in tri]
            if len(set(labels))!=2:
                continue
            v=next(i for i,s in zip(tri,labels)if labels.count(s)==1)
            vals=[vl.row(m,r,f)[v]for r,a in enumerate(corners)if vl.dot(normal,a[0])>0]
            if vals and min(vals)<=0<=max(vals):
                new.append(f)
        if not new:
            break
        for f in new:
            m.parallel[f]='derived'
        added+=len(new)
    need(added==step['propagated']and step['remaining']==len(set(vp.groups(m).values()))<step['active'])


def disprove(m,certificate):
    vl.vb.tie_proofs(m)
    for step in certificate['stress']:
        stresses(m,step)
    score=pc.ps.cb.dual(m,certificate['price'])
    need(score==certificate['upper']and score['upper_mm']<=.021)
    components=paired_stress.combine([m.rows[f][0]for f in m.parallel])
    tab=certificate['sharing']
    need(len(tab)==len(components))
    job=m.jobs[0]
    for group in components:
        entry=tab[str(group[0])]
        need(entry['ids']==list(group))
        pos=[job.sign*integer(job.xyz[v,2])for v in group]
        limit=math.floor(min(m.vertex[i]for i in group)*GRID/1000)if set(group)<=set(m.initial)else 0
        cap,_=lattice_audit.scan(pos,limit)
        need(entry['domain_cap']==limit and entry['representable_cap']==cap)
    return dict(status='excluded',upper_mm=score['upper_mm'],groups=len(components))


def geometric(j,t,answers,trial):
    m=pc.ps.model(j,dict(sorted(answers.items())))
    vl.inclusion(m,(t,t),list(answers),'addresses')
    st=trial['status']
    if st=='unresolved_error':
        return dict(status=st)
    if st=='excluded'and trial['upper']['upper']['upper_mm']<=.021:
        return disprove(m,trial['upper'])
    ids=sorted(answers)
    need(st in ('constructed','excluded','unknown'))
    d=dict(row=trial['row'],status=st,locations=ids)
    return vm.dual(d,m.jobs,ids,(t,t),None)
