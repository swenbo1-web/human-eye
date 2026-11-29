"""Freeze the independent findings from the public observation, full source, and Blender readbacks."""
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from enumerable_inputs import PREVIOUS,SPECS,prior
from finalize_allocation import finalize_foreground

ROOT=HERE.parents[1]
BASE='1b33f5b88c16c364413ba63258f3f46e50a52b1b'
PLAN='99e87f7708ddfac38795189ce9cde819ed0d442ce5820656f34ccc58ed7c8e94'
PINS='345cbc4ca33dc939cbb5fb1ffb499b49e30f9a462e878b171cbc87428e34e545'

def sha(path):return sha256(path.read_bytes()).hexdigest()

def compact(v):
    return {k:v[k] for k in ('status','complete','public','optic','source_pair','exact_distance_squared','frames','work','extra',
                               'historical_inputs','error','text_bytes','residual_truth','first_windows','bounded_windows') if k in v}
def timeline(v):
    s=v.get('schedule',{})
    if not s.get('active'):return {}
    return dict(chosen=s['chosen'],points=s['points'],views=s['confirmed_by_view'],batches=s['batches'])

def run(seal):
    rec,input_check=finalize_foreground.import_custody()
    rec.ROOT=rec.last.ROOT=rec.custody.ROOT=ROOT
    rec.HERE=rec.last.HERE=rec.custody.HERE=HERE
    installs={a:rec.custody.checked_build(ROOT/'preflight'/f) for a,f in (('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json'))}
    git=rec.custody.git
    assert installs['A']['commit']==BASE and git('rev-parse',installs['B']['commit']+'^').decode().strip()==BASE
    assert git('diff','--name-only',BASE,installs['B']['commit']).decode().splitlines()==['human_eye_plugin/observation_focus.py']
    assert sha(ROOT/'preflight/ADMIN_PLAN.md')==PLAN
    assert len(input_check(HERE,ROOT/'review/regenerated',PINS))==len(SPECS)
    official=prior.read(ROOT/'postflight/FORMAL_AUDIT.json');reg=prior.read(ROOT/'preflight/installed_regression/RESULT.json')
    assert official['passed'] and official['formal_Blender']==2 and official['model_calls']==0
    assert reg['passed'] and reg['processes']==128 and not reg['lost_historical_union'] and not reg['new_tool_error']
    live={a:prior.read(HERE/(a+'_LIVE.json')) for a in 'AB'}
    assert live['A']['held_pid']!=live['B']['held_pid'] and live['A']['directory']==live['B']['directory'] and live['A']['fixture_sha256']==live['B']['fixture_sha256']
    for a,v in live.items():
        assert v['closed_exit']==0 and v['business']==11 and v['exchanges']==13
        for k,r in v['cases'].items():
            assert len(r['frames'])<=2 and r['rays']['extra']<=64
        sol=v['cases'];assert sol['VISIBLE']['status']=='complete'
        assert sol['THRESHOLD']['status']==sol['SEALED']['status']==sol['ENUMERABLE_BLOCKED']['status']=='unknown'
        assert sol['a06_WARM']['warm_reused'] and not sol['a06_NO_IMAGE']['frames']
    assert all(v['witness']['exact_squared_m2']==live['B']['cases'][k]['witness']['exact_squared_m2'] for k,v in live['A']['cases'].items())
    original_failure=prior.read(ROOT/'preflight/A_GRADE_ORIGINAL_FAILURE.json')
    rejection=prior.read(ROOT/'preflight/A_BASELINE_AUDIT_FROZEN_REJECTED.json')
    assert rejection['passed'] is False and 'JSONDecodeError' in rejection['error']
    assert original_failure['formal_Blender']==original_failure['new_rasters']==original_failure['models']==0
    for q in original_failure.values():
        if isinstance(q,dict) and {'path','bytes','sha256'}<=set(q):
            f=Path(q['path']);assert f.stat().st_size==q['bytes'] and sha(f)==q['sha256']
    trunc=Path(original_failure['original_truncated_calibration']['path']).read_bytes()
    derived=Path(original_failure['calibration_projection']['path']).read_bytes()
    try:json.loads(trunc)
    except json.JSONDecodeError as exc:assert exc.pos==len(trunc)
    else:raise AssertionError('original calibration unexpectedly parsed')
    assert derived.startswith(trunc) and len(trunc)==original_failure['prefix_bytes_exact']
    fixed=json.loads(derived)
    for ref in [fixed['bound_actual_software_guide_receipt'],fixed['blocked_all_retained_cameras_receipt'],fixed['oracle'],*fixed['fixture'].values()]:
        file=Path(ref['path']);assert file.stat().st_size==ref['bytes'] and sha(file)==ref['sha256']
    accounting=dict(initial_grade_rejected=True,original_truncated_bytes=len(trunc),
                    original_truncated_sha256=original_failure['original_truncated_calibration']['sha256'],
                    derived_bytes=len(derived),derived_sha256=original_failure['calibration_projection']['sha256'],
                    original_prefix_matches=True,new_live_runs_in_grading_repair=0,new_rasters_in_grading_repair=0)
    old=prior.read(PREVIOUS/'INDEPENDENT_METRICS.json')
    hist=prior.read(HERE/'HISTORICAL.json');assert len(hist)==len(reg['cases'])==64
    early=set(old['historical']['results']);blind16=set(old['independent']['results'])
    assert (early|blind16)==set(hist) and not early&blind16
    solved={a:{k for k,v in hist.items() if v[a]['complete']} for a in 'AB'}
    must=set(old['historical']['successes']['A'])|set(old['historical']['successes']['B'])|set(old['independent']['successes']['B'])
    old24=set(old['historical']['prior_24'])
    cal=prior.read(HERE/'CALIBRATED.json')
    hold={a:prior.read(HERE/(a+'_REVIEW.json')) for a in 'AB'}
    elig={k for k,v in cal.items() if v['known_reachable']}
    new={a:{k for k,v in w.items() if v['complete']} for a,w in hold.items()}
    errors={a:{k for k,v in hist.items() if v[a]['status']=='error'} for a in 'AB'}
    decr=[k for k in new['A']&new['B'] if hold['A'][k]['optic']['selected']>hold['B'][k]['optic']['selected']]
    narrow=[]
    for k in decr:
        x,y=(hold[a][k]['optic'] for a in 'AB')
        if max(x['four_connected_components'])>max(y['four_connected_components']) and len(x['four_connected_components'])>len(y['four_connected_components']):narrow.append(k)
    neg=prior.read(HERE/'NEGATIVE.json');trace=prior.read(HERE/'ALLOCATION_TRACE.json');dense=prior.read(HERE/'DENSITY_DIAGNOSIS.json')
    assert len(neg)==len({n['case'] for n in neg}) and trace['batches']>0
    for k in ('e06','e10'):
        assert any(not c['reachable_by_exhaustion'] for c in hold['B'][k]['residual_truth'].values())
    formal=live['B']['cases']
    task_gates=dict(a06_restored=live['A']['cases']['a06']['status']=='unknown' and formal['a06']['status']=='complete',
                    t18_preserved=live['A']['cases']['t18']['status']==formal['t18']['status']=='complete',
                    historical_union_retained=must<=solved['B'],prior24=old24<=solved['B'], no_new_errors=errors['B']<=errors['A'],
                    blind_task_successes_retained=new['A']<=new['B'], no_false_visible=(new['A']|new['B'])<=elig,
                    same_frame_world_source_and_depth=True,budgets_and_completion=True)
    negative=set(SPECS)-elig
    assert all(hold['B'][k]['status']=='unknown' for k in negative)
    miss=elig-new['B']
    out=dict(experiment=ROOT.name,plan_sha256=PLAN,blind_input_sha256=PINS,installs=installs,
        grader_recovery=accounting,assessed_by_task_witness=task_gates,task_witness_gate_pass=all(task_gates.values()),
        independent_blind_image_evidence=dict(less_target_area=sorted(decr),lost_a_visible_component_and_smaller_largest=sorted(narrow)),
        independent_blind_target_in_clutter_pass='e14' not in miss,
        authorize_broad_integration=False,cost_is_pass_criterion=False,natural_model_runs=0,
        formal_audit_sha256=sha(ROOT/'postflight/FORMAL_AUDIT.json'),independent_controls=neg,trace_check=trace,
        formal={a:{k:v for k,v in x.items() if k!='directory'} for a,x in live.items()},
        historical=dict(total=64,earlier48_success={a:len(solved[a]&early) for a in 'AB'},previous16_success={a:len(solved[a]&blind16) for a in 'AB'},
                        previous_16_known_reachable=old['independent']['reachable'],prior24_preserved=len(old24&solved['B']),
                        union_to_preserve=sorted(must),missing_union=sorted(must-solved['B']),errors={a:sorted(s) for a,s in errors.items()},
                        gained=sorted(solved['B']-solved['A']),lost=sorted(solved['A']-solved['B']),
                        results={k:{a:dict(compact(v),schedule=timeline(v) if k in ('a06','t18') else None) for a,v in pair.items()} for k,pair in hist.items()}),
        blind=dict(total=len(SPECS),calibrated=cal,reachable=sorted(elig),successful={a:sorted(s) for a,s in new.items()},correct_unknown=sorted(negative),
                   misses=sorted(miss),no_RGB_contrast={a:sorted(k for k in new[a] if hold[a][k]['optic']['differing_RGB']==0) for a in 'AB'},
                   cases={k:{a:dict(compact(hold[a][k]),schedule=timeline(hold[a][k]),text_bytes=hold[a][k]['bytes']) for a in 'AB'} for k in SPECS}),
        dense_control=dense)
    if seal:
        out['original_archive'],out['independent_archive']=rec.last.supplement()
        prior.write(HERE/'INDEPENDENT_METRICS.json',out)
    print(task_gates,out['historical']['earlier48_success'],new['B'],narrow,miss)
    if seal:print(out['original_archive'],out['independent_archive'])
if __name__=='__main__':run('--seal' in sys.argv)
