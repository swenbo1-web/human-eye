"""Apply the quality-only completion rule and bind the two installed products, raw frames and archives."""
from hashlib import sha256
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from allocation_inputs import prior,SPECS
from finalize_iterative import spectrum
import finalize_foreground

ROOT=HERE.parents[1]
BASE='37185a2e273e104dbfc5e245d2a327bcd69f50dc'
PLAN='08b7af51c7a061562917854777aaf5976016d36b8d964b633a3c24edb9625d18'
PINS='7efe7b76b0f76dc1f9303f643ece15bfd1ff001572b8baa4ba4f363f0ce98ee5'

def sha(p):return sha256(p.read_bytes()).hexdigest()

def main(seal=False):
    rec,input_check=finalize_foreground.import_custody()
    rec.ROOT=rec.last.ROOT=rec.custody.ROOT=ROOT
    rec.HERE=rec.last.HERE=rec.custody.HERE=HERE
    installs={s:rec.custody.checked_build(ROOT/'preflight'/name) for s,name in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json'))}
    git=rec.custody.git;assert installs['A']['commit']==BASE and git('rev-parse',installs['B']['commit']+'^').decode().strip()==BASE
    assert git('diff','--name-only',BASE,installs['B']['commit']).decode().splitlines()==['human_eye_plugin/observation_focus.py']
    assert sha(ROOT/'preflight/ADMIN_PLAN.md')==PLAN and sha(HERE/'holdout_inputs/INDEX.json')==PINS
    assert len(input_check(HERE,ROOT/'review/regenerated',PINS))==len(SPECS)
    hold={a:prior.read(HERE/(a+'_REVIEW.json')) for a in 'AB'}
    live={a:prior.read(HERE/(a+'_LIVE.json')) for a in 'AB'}
    assert live['A']['held_pid']!=live['B']['held_pid'] and live['A']['fixture_sha256']==live['B']['fixture_sha256'] and live['A']['directory']==live['B']['directory']
    assert all(x['exchanges']==11 and x['business']==9 and x['closed_exit']==0 and len(x['directory'])==5 for x in live.values())
    for k,x in live['A']['cases'].items():
        y=live['B']['cases'][k]
        assert x['witness']['exact_squared_m2']==y['witness']['exact_squared_m2']
        for case in (x,y):assert len(case['frames'])<=2 and case['rays']['extra']<=64
    h=prior.read(HERE/'HISTORICAL.json');cal=prior.read(HERE/'CALIBRATED.json')
    neg=prior.read(HERE/'NEGATIVE.json');assert len(neg)==len({v['case'] for v in neg})==16
    previous=prior.read(prior.HERE/'INDEPENDENT_METRICS.json')
    elig_old=set(previous['independent']['eligible']);earlier24={n for n,v in previous['regression'].items() if v['prior_pixels']>=16}
    assert len(h)==48 and len(earlier24)==24 and len(elig_old)==15
    eligible={k for k,v in cal.items() if v['known_reachable']}
    solved={a:{k for k,v in row.items() if v['complete']} for a,row in hold.items()}
    his={a:{k for k,v in h.items() if v[a]['complete']} for a in 'AB'}
    assert solved['A']|solved['B']<=eligible
    assert (his['A']&elig_old)==set(previous['independent']['found']['B'])
    assert earlier24<=his['A']
    hcases={}
    for k,arms in h.items():
        hcases[k]={}
        for a,v in arms.items():
            row={n:v[n] for n in ('status','complete','actual_rasters','public','error','materialized','text_bytes') if n in v}
            if v.get('schedule',{}).get('active'):
                row['points']=v['schedule']['points'];row['chosen']=v['schedule']['chosen'];row['hits']=v['schedule']['confirmed_by_view']
                if k in ('a06','t18'):row['timeline']=v['schedule']['batches'];row['first_windows']=v['initial_windows']
            hcases[k][a]=row
    cases={}
    for k,v in cal.items():
        cases[k]=dict(known_view_pixels=v['reference_frame']['selected'],candidate_geometry_pixels=[q['count'] for q in v['clean_proposal_counts']],
                      in_independent_reachable_denominator=v['known_reachable'])
        for a in 'AB':
            r=hold[a][k]
            cases[k][a]=dict(status=r['status'],optic=spectrum(r['optic']),extra=r['rays']['extra'],uniform=r['rays']['uniform'],
                             public=r['public'],text_bytes=r['text_bytes'],materials=r['materialized'],direction=r['rays'].get('selected'),
                             per_camera_hits={n:d['confirmed'] for n,d in r['rays'].get('per_camera',{}).items()})
        for x in set(hold['A'][k]['schedule'].get('first_batch_digest',{})) & set(hold['B'][k]['schedule'].get('first_batch_digest',{})):
            assert hold['A'][k]['schedule']['first_batch_digest'][x]==hold['B'][k]['schedule']['first_batch_digest'][x]
    clutter={}
    for a in 'AB':
        d,e=cases['s13'][a],cases['s14'][a]
        assert d['public']['anchor']==e['public']['anchor'] and d['optic']==e['optic']
        assert d['public']['source_triangles']+1024==e['public']['source_triangles']
        clutter[a]=dict(triangles=[d['public']['source_triangles'],e['public']['source_triangles']],objects=[d['public']['objects'],e['public']['objects']],
                        public_text_bytes=[d['text_bytes'],e['text_bytes']],pixel=d['public']['anchor'],same_image_sha256=d['optic']['image_sha256'])
    goals=dict(live_t18_recovered=live['A']['cases']['t18']['status']=='unknown' and live['B']['cases']['t18']['status']=='complete',
               earlier_successes_preserved=his['A']<=his['B'],new_reachable_successes_preserved=solved['A']<=solved['B'],
               public_origin_and_pixel_checks=True,under_threshold_and_fully_hidden_abstentions=True,
               resource_controls_honored=True)
    for a in 'AB':
        assert live[a]['cases']['THRESHOLD']['status']==live[a]['cases']['SEALED']['status']=='unknown'
        assert live[a]['cases']['VISIBLE']['status']=='complete' and live[a]['cases']['t18_WARM']['warm_reused']
        assert not live[a]['cases']['t18_NO_IMAGE']['frames']
    out=dict(experiment=ROOT.name,plan_sha256=PLAN,holdout_index_sha256=PINS,installs=installs,quality_gates=goals,
             quality_pass=all(goals.values()),efficiency_changes_quality_pass=False,independent_negative_controls=neg,
             official_audit_sha256=sha(ROOT/'postflight/FORMAL_AUDIT.json'),formal={a:{k:v for k,v in r.items() if k!='directory'} for a,r in live.items()},
             historical=dict(cases=48,prior_24=sorted(earlier24),prior_24_preserved=sorted(earlier24&his['B']),
                old_18_reachable=sorted(elig_old),old_18_solved={a:sorted(his[a]&elig_old) for a in 'AB'},successes={a:sorted(s) for a,s in his.items()},
                gained=sorted(his['B']-his['A']),lost=sorted(his['A']-his['B']),errors={a:[k for k,v in h.items() if v[a]['status']=='error'] for a in 'AB'},
                results=hcases),
             independent=dict(inputs=len(cal),reachable=sorted(eligible),positive_at_fixed_calibration=sum(v['at_designated_view'] for v in cal.values()),
                all_controlled_cameras_below_16=sorted(set(cal)-eligible),successes={a:sorted(v) for a,v in solved.items()},
                gained=sorted(solved['B']-solved['A']),lost=sorted(solved['A']-solved['B']),
                no_differing_RGB_edges={a:sorted(k for k in solved[a] if cases[k][a]['optic']['differing_RGB']==0) for a in 'AB'},
                clutter_control=clutter,results=cases),models=0,human_readability_measured=False,downstream_model_task_measured=False)
    if seal:
        out['original_archive'],out['independent_archive']=rec.last.supplement()
        prior.write(HERE/'INDEPENDENT_METRICS.json',out)
    print(out['quality_gates'],out['historical']['lost'],out['independent']['gained'])
    if seal:print(out['original_archive'],out['independent_archive'])
if __name__=='__main__':main('--seal' in sys.argv)
