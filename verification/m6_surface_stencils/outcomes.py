"""Readable primary, exploratory, and disqualification totals. No tuning."""
import sys,json,gzip,hashlib
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import numpy as np
import judge as j,capsule,recheck,reuse,native_inputs as nn
from crosscheck import demand


def pictures(root):
    from PIL import Image
    q=root/'photos_001'
    meta=j.load(q/'FRAMES.json','c20b86c61db287708fbc315d5feee4742ef89bd36dfc442bc19a9eecef4b792c')
    results={}
    for name,items in meta.items():
        results[name]={}
        for view in ['full','front','angle']:
            frames={}
            geometry=None
            for item in items:
                if view!=item['view']:
                    continue
                here=item['pose'],item['width_m']
                demand(geometry is None or geometry==here)
                geometry=here
                file=q/item['file']
                j.valid(file,item['sha'])
                with Image.open(file)as im:
                    demand(im.size==(800,800))
                    frames[item['source']]=np.asarray(im.convert('RGB'),dtype='i4')
            before,after,src=(frames[n]for n in nn.NAMES)
            a=abs(before-src)
            b=abs(after-src)
            shift=(b-a).sum(axis=2)
            worse=(b>a).any(axis=2)
            results[name][view]={'sum_abs_before':int(a.sum()),'sum_abs_after':int(b.sum()),
                'any_channel_worse':int(worse.sum()),'max_channel_loss':int((b-a).max()),
                'RGB_sum_loss':int((shift>0).sum()),'RGB_sum_better':int((shift<0).sum()),
                'changed':int((before!=after).any(axis=2).sum())}
    return results


def counts(v):
    return dict(sorted(Counter(v).items()))


def summary(root):
    first=j.load(root/'SCORES_001.json')
    follow=j.load(root/'FOLLOW_SCORE.json')
    allrows={k:t for report in follow.values()for k,t in report['records'].items()}
    initial=j.load(root/'NATIVE_SCORE.json')
    support=j.load(root/'CLEARANCE.json')
    demand(all(not row['unresolved']for row in support.values()))
    sweep=j.load(root/'SWITCH_SCORE.json',recheck.SWITCH)
    demand(set(initial)==set(sweep['first'])==set(support))
    demo={name:dict(key=k,plan=allrows[k],native=initial[k])for name,(_,k)in nn.HEADS.items()}
    demand(all(x['stable']for x in sweep['first'].values()))
    lab={}
    for group in first:
        r=first[group]
        lab[group]=dict(methods=r['summary'],surface_sites=counts(t.split('_')[0]for t in r['sources']),
                       pattern=r['actions'],after_reveal=follow[group]['table'])
    lab['physical']=dict(cases=len(initial),vertices=sum(v['sites']for v in initial.values()),
        peak_fixed_split_deg=max(v['fold_deg']for v in initial.values()),
        peak_native_deg=max(v['native_deg']for v in initial.values()),
        largest_sample_offset_mm=max(v['movement_mm']for v in initial.values()),
        stationary_cells=sum(t['classes']['constant']for t in sweep['first'].values()))
    folder=root/'challenge_001'
    score=j.load(folder/'INDEPENDENT.json',reuse.SCORE)['records']
    close=j.load(folder/'FINISHED.json',reuse.SEAL)
    answers={k:json.loads(gzip.decompress((folder/k/'OUTPUT.gz').read_bytes()))for k in close['runs']}
    proposals={k:{t for t,r in score.items()if r['arms'][k]['accepted']}for k in answers}
    now=proposals['adjusted']
    stop={k for k,v in sweep['public'].items()if not v['stable']}
    demand(now==set(sweep['public'])and set(sweep['observed'])==stop)
    ok=now-stop
    demand(proposals['previous']<=ok and proposals['signed_only']==now)
    independent={}
    for arm in answers:
        agree={k for k in proposals[arm]&now if
               answers[arm][k]['plan']['changes']==answers['adjusted'][k]['plan']['changes']}
        if arm!='no_guard':
            demand(agree==proposals[arm])
        rows=[v['arms'][arm]for v in score.values()]
        demand(all(r['fit']and 'fault'not in r for r in rows))
        demand(all(not r['sweep']['unresolved']for r in rows if r['accepted']))
        independent[arm]=dict(status=counts(r['status']for r in rows),
            measure_max_error_mm=max(v['bound']['max_error']for v in rows),
            maximum_radius_mm=max(v['bound']['max_radius']for v in rows),
            measured_extras=sum(r['extra']for r in rows),
            max_extras=max(r['extra']for r in rows),accepted=len(proposals[arm]),
            reproduced_by_same_endpoints=len(agree),stable_on_same_endpoints=len(agree&ok),
            switched_on_same_endpoints=len(agree&stop),not_cold_tested=len(proposals[arm]-agree))
    stable=[score[k]['arms']['adjusted'] for k in sorted(ok)]
    native=[sweep['public'][k]['stationary_reference']for k in sorted(ok)]
    demand(all(not any(r[key]for key in ('native_loss','corner_loss','truth_loss'))for r in native))
    demand(all(x['proof']['lower']>.021 and x['peak_mm']<=.6 and x['total_mm']<=16 for x in stable))
    upgraded=dict(eligible_by_condition=counts(score[k]['kind']for k in sorted(ok)),
           eligible_by_region=counts(score[k]['source'].rsplit('_',1)[0]for k in sorted(ok)),
           conditional=len(ok),kept=len(ok&proposals['previous']),extra=len(ok-proposals['previous']),
           sites=sum(r['sites']for r in native),least_projected_improvement_mm=min(r['gain_mm']for r in native),
           min_proven_mm=min(r['proof']['lower']for r in stable),
           max_residual_mm=max(r['proof']['remaining_mm']for r in stable),
           peak_mm=max(r['peak_mm']for r in stable),total_max_mm=max(r['total_mm']for r in stable),
           peak_fixed_deg=max(r['fold_deg']for r in native),peak_native_deg=max(r['native_deg']for r in native),
           largest_sample_offset_mm=max(r['movement_mm']for r in native),
           changed_cells=sum(len(r['switched'])for r in sweep['public'].values()),
           stable_cells=sum(r['classes']['constant']for r in sweep['public'].values()))
    lost={k:[t['source'],t['kind']]for k,t in score.items()if t['arms']['adjusted']['status']=='unresolved'}
    return dict(methods=lab,examples=demo,external=independent,unresolved=lost,gate=upgraded,
            counterexamples={k:dict(source=score[k]['source'],kind=score[k]['kind'],
                             **t,**sweep['public'][k]['mixed'])for k,t in sweep['observed'].items()},
            item_classification={k:'stable'if k in ok else 'switch'if k in stop else
                r['arms']['adjusted']['status']for k,r in score.items()},
            authorized=False)


if __name__=='__main__':
    root=Path(sys.argv[1])if len(sys.argv)>1 and not sys.argv[1].startswith('--')else None
    data=root or capsule.open_ledger(recheck.HERE/'stencils.xz',recheck.CAP)
    values=summary(data)
    if root:
        values['photometric']=pictures(root)
    file=recheck.HERE/'RESULTS.json'
    if '--create'in sys.argv:
        demand(root is not None)
        print(j.save(file,values))
    else:
        truth=j.load(file)
        if root is None:
            del truth['photometric']
        demand(values==truth)
    print(json.dumps(values['gate'],indent=2))
