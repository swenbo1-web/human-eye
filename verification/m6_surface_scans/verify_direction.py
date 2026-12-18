"""Verify the two substitutions from the complete PL-height measurements."""
from pathlib import Path
import sys
from statistics import median
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,need,save,ensure_isolated
import direction_run as dr
import verify_ribs as vr
import sparse_support as sp
import verify_band as vb
import band_finish as bf
import certified_band as cb
import proof_io as io


STAMP='93ed7b4efcce4753b8fe4644878c59bda9d80498b80afe6fa1ca20c38ef31ac5'


def review(jobs,d,known):
    if d["status"]=="constructed":
        key,n=vb.result_key(cb.Band(jobs,known),d,False)
        return dict(pass_pair=True,action=n)
    if d["status"]=="excluded":
        return dict(pass_pair=False,upper=vb.disprove(cb.Band(jobs,known),d))
    need(d["status"]=="unknown")
    u=d["refined"]
    m,z=bf.shifted(jobs,known,u["side"],u["field"])
    need(z==u["info"])
    return dict(pass_pair=False,upper=vb.disprove(m,u),supplement=True)


def per_case(rib_info):
    db=io.unbox(HERE/'direction.json.gz',STAMP)['cases']
    anchors=io.unbox(HERE/'sparse.json.gz','4bb2cf6a8fc5194bba9fa055298957b6789dfc50202b32eb2df513acc3094d37')['cases']
    table={}
    assoc={}
    for k,jobs,result in dr.inputs():
        j=jobs[0]
        parts,masks=dr.masks(j)
        # Original conditions must have been verified before the substitutions.
        origin=rib_info["cases"][k]
        active=set(j.free.tolist())
        all_used=set(j.patch.ravel().tolist())
        for which,label in dr.LABELS.items():
            need(result[which*2]==(origin[label]['state']=='constructed'))
            idx=k.split('-')[0],label
            if idx not in assoc:
                assoc[idx]=vr.interval(j,vr.ribs.PRIMARY+vr.ribs.POLICIES[label])[0]
            need(masks[which*2]==assoc[idx])
        required={s[0]for s,d in anchors[k]['N']['cuts'] if len(s)==1}
        site={}
        for label,known in masks.items():
            free=active&masks[label[0]*2]
            tied=(all_used-active)&masks[label[1]*2]
            need(free|tied==known)
            count=[len(g&known)for g in parts]
            need(sum(count)==len(known))
            site[label]=dict(known=len(known),free=count[0],adjacent=count[1],rest=count[2],
              necessary=len(required),met=len(required&known))
            if label in result:
                site[label]['pass_pair']=result[label]
        if result['HH']!=result['VV']:
            need(k in db)
            for hybrid in ('HV','VH'):
                site[hybrid].update(review(jobs,db[k][hybrid],masks[hybrid]))
        else:
            need(k not in db)
        table[k]=site
    need(set(table)==set(anchors)==set(rib_info['cases']))
    return table


def summary(data):
    a=[s for s in data.values()if s["HH"]["pass_pair"]!=s["VV"]["pass_pair"]]
    groups={}
    for name,rows in [('all',list(data.values())),('split',[v for k,v in data.items()if k.endswith('-split')]),
                       ('smooth',[v for k,v in data.items()if k.endswith('-smooth')]),('discordant',a)]:
        row=dict(n=len(rows))
        for t in ('HH','VV','HV','VH'):
            if name!='discordant'and t in ('HV','VH'):
                continue
            row[t]={f:median(s[t][f]for s in rows)for f in ['known','free','adjacent','rest','necessary','met']}
            row[t].update(passed=sum(s[t]['pass_pair']for s in rows))
        groups[name]=row
    groups['free_decisive']=sum(all(s[p]['pass_pair']==s[p[0]*2]['pass_pair']for p in ['HV','VH'])for s in a)
    groups['fixed_decisive']=sum(all(s[p]['pass_pair']==s[p[1]*2]['pass_pair']for p in ['HV','VH'])for s in a)
    return groups


if __name__=='__main__':
    ensure_isolated()
    d=per_case(vr.score())
    out=dict(summary=summary(d),cases=d)
    if len(sys.argv)==2:
        save(Path(sys.argv[1]),out)
    print(out["summary"])
