"""Directed, same-limit proof of the information effect. No solver, Blender, or raw assets."""
from pathlib import Path
from fractions import Fraction as F
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import audit_dose as ad
import gap_replay as g
import proof_io as io
import duality as du

FIRST='6b2fd3c9af2648a1ae6593aa60fe92b27ac82174473255955b5347b9e1bf0619'
MATCHED='edb334936a00a3acb75c4c0e7c99391e05c812f0adb7fe1cbc7d6757f27a7825'


def inspect():
    a,data=g.vp.load()
    old=io.unbox(HERE/'gap.json.gz',FIRST)
    new=io.unbox(HERE/'same.json.gz',MATCHED)
    need(old['parent']==g.vp.DIGEST and new['source']==FIRST)
    keys=[k for k in a['ordered']if len(set(len(q)for q in data['histories'][k].values()))==2]
    need(set(keys)==set(old['cases'])==set(new['cases']))
    rows={}
    for k in keys:
        j,h,ans,both,yy=g.pair(a,data,k)
        t=g.vp.ec.truth(data,k,j)
        original=old['cases'][k]
        kept=new['cases'][k]
        need(original['choice']['status']=='unknown'and kept['status']=='constructed')
        need(kept['steps'][0]==original['choice']['steps'][0]and original['earlier']==h[0])
        need(original['known']==sorted(ans[0])and original['extra']==sorted(set(both)-set(ans[0])))
        need(all(abs(F(float(t.target[v,2]))-F(code,1<<20))*1000<=g.pc.ps.rt.R for v,code in both.items()))
        bounds=[]
        for proof,source,budget in zip(original['certificates'],(ans[0],ans[0],both),(yy[0],yy[1],yy[0]),strict=True):
            m=g.pc.ps.model(j,source)
            ad.ev.vl.inclusion(m,(t,t),list(source),'addresses')
            bounds.append(ad.upper(m,proof,budget,t))
        merged=g.pc.ps.model(j,both)
        y,actual=ad.ev.vl.vb.result_key(merged,kept,False)
        w=ad.volume(j)
        result=[]
        for v,box in zip([*yy,y],[*ans,both],strict=True):
            m=g.pc.ps.model(j,box)
            need(merged.check(v)['feasible_normals']and m.check(v)['monotone'])
            delta=ad.cost(t,v)
            amount=ad.usage(delta,w)
            a1,b1=ad.effect(t,delta)
            ref=io.independent(t,v)
            need(abs(ref['gain']-float(a1))<1.e-11 and not ref['faces_worse']and not ref['overshoot']
                 and not ref['key_overshoot']and not ref['protected_motion']and not ref['reversal'])
            need(F(21,1000)<a1<=b1 and b1-a1<F(1,10**14))
            result.append((amount,a1,b1))
        early,late,matched=result
        need(all(x<=z for x,z in zip(matched[0],early[0],strict=True)))
        need(early[2]<=bounds[0]and matched[2]<=bounds[2])
        same=du.down(matched[1]-bounds[0])
        bigger=du.down(late[1]-bounds[1])
        rows[k]=dict(early=h[0],asked=[len(z) for z in (*ans,both)],envelopes=[list(map(float,z[0]))for z in result],
                 gains_lower_mm=[du.down(z[1])for z in result],upper_mm=[du.up(r)for r in bounds],
                 additional_fixed_lower_mm=same,additional_later_lower_mm=bigger,
                 key=kept['key']['sha256'],candidate=actual)
    return dict(rows=rows,early=FIRST,adjusted=MATCHED,
                certified_at_first=sum(s['additional_fixed_lower_mm']>0 for s in rows.values()),
                certified_at_last=sum(s['additional_later_lower_mm']>0 for s in rows.values()))


if __name__=='__main__':
    ensure_isolated()
    d=inspect()
    for k,v in d['rows'].items():
        print(k,v['asked'],v['gains_lower_mm'],v['additional_fixed_lower_mm'],v['additional_later_lower_mm'])
    if len(sys.argv)==2:
        print(save(Path(sys.argv[1]),d))
