"""Verify the L group including every original break, abstention and unknown."""
from pathlib import Path
from collections import Counter
from fractions import Fraction as F
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify_math as vm
import proof_io as io
from paths import need,save,ensure_isolated
from lattice import Layout
from coherence import Atlas
import recommend
import contact

FIELD='3a5346674da610d91974ef0b8d3d4b54d104fae5928955ff1ecb9a78162c6119'


def verify(field):
    checked={}
    expected={f"L{u}{v:02d}v"for u in range(1,4)for v in range(1,12)}
    need(set(field['status'])==expected)
    need(set(field['pairs'])=={k+'-'+t for k in expected for t in ('smooth','split')})
    count=Counter()
    for k,site in field["status"].items():
        wire=site['wire']
        count[site['status']]+=1
        if not wire:
            need(site['status']=='before_session')
        else:
            need(wire['unchanged']and wire['writes']==0 and wire['calls']['m4']==2)
            count.update(wire['calls'])
    for site,scene in field["worlds"].items():
        for name in scene['targets']:
            need(contact.check(io.parse(scene,name))['ok'])
    for k,g in field["pairs"].items():
        item=checked[k]=dict(status=g['status'])
        t=k.split("-")[0]
        if "targets" not in g:
            reason=field['status'][t]['status']
            need((reason=='issued' and g['status']=="source_unavailable")or reason==g['status'])
            continue
        jobs=tuple(io.parse(field['worlds'][t],q)for q in g["targets"])
        y,res=vm.check_pair(jobs,g['agreement'])
        item.update(agreement=res)
        if res['status']!='common':
            need(res['status']==item['status'])
            continue
        need(g["agreement"]["mixture"]["status"]=='uniform_gain')
        a=g['variation']
        m=Atlas(jobs,F(1,16))
        need(len(g["prior_violations"])>0 and m.violations(y)==g["prior_violations"])
        item["prior_failed_extremes"]=len(g['prior_violations'])
        need('robust_'+a['status']==g['status'])
        result=vm.shape_grid(jobs,m.r,a)
        if result['status']=='unresolved':
            v=io.key(jobs[0].xyz,a['key'])
            need(not m.violations(v))
            need(m.bounds(a['dual']['price'],Layout(m))==a['dual']['upper'])
            energy=m.verify_energy(v,a['energy']['support'])
            need(energy==a['energy']['proof']and not energy['verified'])
            result['margin']=energy['margin_mm4']
        if result['status']=='excluded':
            choice=recommend.policy(m,Layout(m),a["dual"]["price"])
            need(choice==g['questions'])
            for q in ['A','B','control']:
                need(choice[q]is None and g["answers"][q]==dict(status='abstained'))
        item["grid"]=result
        print(k,res['status'],result['status'],flush=True)
    counts=Counter(r['status']for r in checked.values())
    need(len(checked)==66 and counts==dict(robust_constructed=19,no_profile=14,
        source_unavailable=12,excluded=10,before_session=8,unknown=1,robust_excluded=1,robust_unresolved=1))
    return dict(sites=count,cases=counts,individual=checked)


if __name__=='__main__':
    ensure_isolated()
    evidence=verify(io.unbox(sys.argv[1],FIELD))
    if len(sys.argv)>2:
        print(save(Path(sys.argv[2]),evidence))
    print(evidence['sites'],evidence['cases'])
