"""Consolidate the independent tests, hashes and closed-slot results. Raw scenes and originals stay local."""
from hashlib import sha256
from pathlib import Path
import json
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import OLD,SETS,make_scene,native_case,prior
from finalize_finite import finalize_foreground

ROOT=HERE.parents[1]
BASE='8dbb92d7073ef93792129918f4b66517d8467f7d'
CANDIDATE='6cd7456c7defab4082ca45dcd89d5e470e357034'
PLAN='6408ddbfca76e50b3374aefaa911ca77ff78212de49c63b0cbcb909c08398950'
PIN='933242cc27ba9117cf896567c078da9ccb55ca99f980eefc3bd6c5dba5c9653a'
PAIRPIN='38b7c46d3dcee2e6e267348cfba282dd9206beb8855d669a843b5077b7e6670f'

def sha(p):return sha256(p.read_bytes()).hexdigest()

def compact(row):
    keep=('status','reason','optic','witness','chosen','selection_reason','source_pair','exact_squared_m2','rendered',
          'independent_distance','unmeasured_reason','scope_proof','proposal_scope','verified_retained_cold_scope','RTT_ms','service_ms','public_bytes','text_bytes','rays')
    out={k:row[k] for k in keep if k in row}
    if 'public' in row:
        pu=row['public'];out['public']={k:v for k,v in pu.items() if k!='anchor'}
        if pu['anchor']:out['public']['anchor']={k:v for k,v in pu['anchor'].items() if k!='object_name'}
    return out

def paired(rows):
    return {k:{a:compact(rows[a][k]) for a in 'AB'} for k in rows['A']}

def check_inputs():
    assert sha(ROOT/'review/PLAN.md')==PLAN
    assert sha(HERE/'holdout_inputs/INDEX.json')==PIN and sha(HERE/'paired_diagnostic/holdout_inputs/INDEX.json')==PAIRPIN
    truth=prior.read(HERE/'TRUTH.json')
    for k in truth:
        if k in SETS:d,t=make_scene(k,SETS[k])
        else:
            a,n,b={'r01':('dense','S055','M4_Focal'),'r02':('dense','S034','M4_Focal'),'r03':('sculpt',None,'Cube')}[k]
            d,t=native_case(k,a,n,b)
        assert prior.g.canonical(d)==prior.g.canonical(prior.source(k,HERE)) and prior.g.canonical(t)==prior.g.canonical(truth[k])
    return {k:dict(original_full_native_rx_sha=truth[k]['original_native_rx_sha'],terminal_geometry_sha=truth[k]['original_terminal_sha'],
                   source_faces=truth[k]['faces'],objects=truth[k]['objects'],maximum_difference_m=truth[k]['max_world_coordinate_difference_m']) for k in ('r01','r02','r03')}

def finalize(seal):
    src=check_inputs()
    rec,_=finalize_foreground.import_custody()
    rec.ROOT=rec.last.ROOT=rec.custody.ROOT=ROOT;rec.HERE=rec.last.HERE=rec.custody.HERE=HERE
    builds={a:rec.custody.checked_build(ROOT/'preflight'/n) for a,n in [('A','BASELINE_INSTALL_CUSTODY.json'),('B','INSTALL_CUSTODY.json')]}
    assert builds['A']['commit']==BASE and builds['B']['commit']==CANDIDATE
    git=rec.custody.git
    assert git('rev-parse',CANDIDATE+'^').decode().strip()==BASE
    assert git('diff','--name-only',BASE,CANDIDATE).decode().splitlines()==['human_eye_plugin/observation_focus.py']
    hist=prior.read(HERE/'HISTORICAL.json');cal=prior.read(HERE/'CALIBRATED.json');limits=prior.read(HERE/'LIMITS_REVIEW.json')
    hold={a:prior.read(HERE/(a+'_REVIEW.json')) for a in 'AB'}
    extra={a:prior.read(HERE/'paired_diagnostic'/(a+'_REVIEW.json')) for a in 'AB'}
    known={k for k,v in cal.items() if v['known_reachable']}
    successes={a:{k for k in SETS if hold[a][k]['status']=='complete'} for a in 'AB'}
    all_frames=[f for arms in (hold,extra) for results in arms.values() for row in results.values() for f in row.get('frames',[])]
    nfalse=set.union(*successes.values())-known
    assert not nfalse
    assert not hist['lost_A_successes'] and not hist['missed_historical_51'] and set(hist['new'])=={'e14'}
    assert len(hist['required_51'])==51 and len(hist['later_10'])==10 and hist['statuses']['A']['error']==hist['statuses']['B']['error']
    assert {a:hold[a]['r03']['unmeasured_reason'] for a in 'AB'}==dict(A='surface_geometry_work_limit',B='surface_geometry_work_limit')
    negative=prior.read(HERE/'NEGATIVE.json')
    assert len(negative)==len(set(i['name'] for i in negative))==17
    formal={a:prior.read(HERE/(a+'_LIVE.json')) for a in 'AB'}
    assert formal['A']['pid']!=formal['B']['pid'] and formal['A']['tools_sha']==formal['B']['tools_sha'] and formal['A']['fixture_sha']==formal['B']['fixture_sha']
    for a in 'AB':
        assert formal[a]['closed']==0 and formal[a]['models']==0 and formal[a]['business']==12
        all_frames.extend(r for w in formal[a]['cases'].values() for r in w.get('frames',[]))
    matching=all(not f['all_objects_owner_or_source_mismatches'] for f in all_frames)
    assert matching
    assert all(not r.get('optic',{}).get('all_objects_owner_or_source_mismatches',0) for x in hist['results'].values() for r in x.values())
    for k,a in formal['A']['cases'].items():
        b=formal['B']['cases'][k];assert a['witness']==b['witness']
    order={a:prior.read(HERE/(a+'_RUNTIME_ORDER.json')) for a in 'AB'}
    assert all(r['object_count']==24 and r['reverse_build_order_checked'] and len(r['edited_capture_rejections'])==4 for r in order.values())
    official=prior.read(ROOT/'postflight/FORMAL_AUDIT.json')
    assert official['formal_Blender']==2 and official['model_calls']==0
    trials={a:len(hist['statuses'][a]['complete']) for a in 'AB'}
    certs={a:sum(r.get('scope_proof') is not None for r in hist['results'][a].values()) for a in 'AB'}
    out=dict(experiment=ROOT.name,quality_decides=True,cost_gate=False,plan_sha=PLAN,blind_sha=PIN,diagnostic_sha=PAIRPIN,
             installs=builds,implementation_formal_pass=official['passed'],formal_audit_sha=sha(ROOT/'postflight/FORMAL_AUDIT.json'),runtime_order_controls=order,
             frozen_local_input_count=len(hold['B']),native_geometry=src,
             archived_history=dict(cases=78,distinct_capture_request_pairs=hist['distinct_capture_request_pairs'],same_input_labels=hist['repeated_inputs'],
                                   all_solved=trials,prior_51_in_64=len(hist['required_51']),later_10_in_14=len(hist['later_10']),
                                   new=hist['new'],lost=hist['lost_A_successes'],errors_A=hist['statuses']['A']['error'],errors_B=hist['statuses']['B']['error'],
                                   source_scope_certificates_checked=certs,historical_results_sha=sha(HERE/'HISTORICAL.json')),
             true_positive_gate={},
             independent_blind=dict(synthetic=12,known_reachable=sorted(known),success={a:sorted(v) for a,v in successes.items()},
                                   calibrated=cal,real_asset_queries=3,qualifying={a:[k for k in ('r01','r02','r03') if hold[a][k]['status']=='complete'] for a in 'AB'},
                                   cases=paired(hold),transfer=limits['overhang']),
             matched_diagnostic=dict(oracle=prior.read(HERE/'paired_diagnostic/CALIBRATED.json'),cases=paired(extra)),
             candidate_scope_checks=limits['scopes'],controls=negative,
             original_geometry_all_checked_frames_match=matching,checked_delivery_and_reference_frames=len(all_frames),
             formal={a:dict(**{k:v for k,v in r.items() if k not in ('cases','pid')},cases={k:compact(v) for k,v in r['cases'].items()}) for a,r in formal.items()},
             natural_models=0,default_promotion=False)
    e13=formal['B']['cases']['e13'];a14=formal['A']['cases']['e14'];b14=formal['B']['cases']['e14']
    out['true_positive_gate']=dict(dense_recovered=a14['status']=='unknown' and b14['status']=='complete',
                                   source_pixels_restored=b14['optic']['selected']==e13['optic']['selected']==29,
                                   same_image_as_control=b14['optic']['image_sha']==e13['optic']['image_sha'],
                                   connected_source_component=b14['optic']['four_components']==[29],
                                   distinct_rgb_neighbours=[b14['optic']['different_RGB'],b14['optic']['target_neighbor_edges']],
                                   history_retained=not hist['lost_A_successes'],
                                   no_wrong_public_source_or_depth=matching,actual_self_occlusion_respected=formal['B']['cases']['SELF_OCCLUSION']['status']=='unknown')
    if seal:
        out['original_archive'],out['independent_archive']=rec.last.supplement()
        prior.write(HERE/'INDEPENDENT_METRICS.json',out)
    print('quality',out['true_positive_gate'],'formal',out['implementation_formal_pass'],'independent',out['independent_blind']['success'],flush=True)
    if seal:print('sealed',out['original_archive'],out['independent_archive'],flush=True)
if __name__=='__main__':
    sys.path.insert(0,str((OLD/'install/candidate-site').resolve(strict=True)))
    finalize('--seal' in sys.argv)
