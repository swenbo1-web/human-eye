"""Optional tightening for nonidentical levels. Never samples or changes a height."""
from pathlib import Path
from fractions import Fraction as F
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need
from trajectory import chord_vectors
import certified_band as cb
import finite_cells as fc
import curved_budget as cv
import energy_support as es
import surface_error as se
import proof_io as io
import agreement as ag
import uncertainty_run as study
import verify_reading as vr
import verify_uncertainty as vu


def chart(m,r):
    """Smallest common integer grid for ±r and ±.008. Rebuild corner cells."""
    need(type(r)is F and 0<r<=cb.EPS and (cb.EPS/r).denominator==1)
    table=cb.Band(m.jobs,[],r)
    for f,(tri,n,_)in list(table.rows.items()):
        values=[]
        old,t0,data=m.rows[f]
        need(tri==old and len(m.choices)==len(data)==16)
        for k,(side,bits)in enumerate(m.choices):
            z=tuple(table.nominal[side][i]+m.jobs[0].sign*(2*b-1)*table.pulse*(
                    1 if i in m.known else int(cb.EPS/r))for i,b in zip(tri,bits))
            need(all(a*m.unit==h*table.unit for a,h in zip(z,data[k][1])), 'corner table inconsistent')
            p={i:(*table.base[i][:2],h)for i,h in zip(tri,z)}
            values.append((chord_vectors(p,tri),z))
        table.rows[f]=tri,n,values
    return table


def tighten(m,record,view,r):
    need(record['status']=='unknown')
    y=io.key(m.jobs[0].xyz,record['key'])
    guard=m.check(y)
    need(guard==record['proof']['affected'] and guard['monotone']and guard['feasible_normals'])
    sta=ag.state(m.jobs,y)
    need(sta['verified']and not vr.fails(m.jobs,y,m.known,r))
    tab=chart(m,r)
    larger=cb.Band(m.jobs,[])
    terms=[]
    for side,a in enumerate(record['proof']['energy']):
        if a['proof']['verified']:
            terms.append(dict(kind='inherited'))
            continue
        curve=cv.Curved(tab,side)
        residual=m.jobs[side].statistics(y)['rms_mm']
        k=F(round(residual*10**9),10**9)
        support=dict(k=str(k),compensation=es.prices(curve,curve.terms(y,k)))
        proof=fc.verify(curve,larger,y,support)
        terms.append(dict(kind='curved',proof=proof,support=support))
    ok=all(q['kind']=='inherited'or q['proof']['verified']for q in terms)
    sight=study.approval(m,y,view)if ok else None
    return dict(energy=terms,status='constructed'if ok and sight['ok']else'unknown',
                key=sta['key_sha'],visible=sight)


def check(m,record,r,proof):
    y=io.key(m.jobs[0].xyz,record['key'])
    need(proof['key']==record['key']['sha256']and proof['visible']['ok'])
    need(not vr.fails(m.jobs,y,m.known,r))
    g=m.check(y)
    need(g['monotone']and g['feasible_normals']and g==record['proof']['affected'])
    parts=chart(m,r)
    large=cb.Band(m.jobs,[])
    need(len(proof['energy'])==2 and proof['status']=='constructed')
    for side,w in enumerate(proof['energy']):
        if w['kind']=='inherited':
            t=record['proof']['energy'][side]
            info=se.Budget(m,side).verify_energy(y,t['support'])
            need(info==t['proof']and info['verified'])
        else:
            need(w['kind']=='curved')
            a=fc.verify(cv.Curved(parts,side),large,y,w['support'])
            need(a==w['proof']and a['verified'])
    return y,vu.measure(y,m.jobs,record['nominal'])
