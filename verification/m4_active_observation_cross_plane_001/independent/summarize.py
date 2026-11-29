"""Summarize independently re-read samples, original wires and package data without copying private scene contents."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];QUAL=HERE/'qualified'
def read(p):return json.loads(p.read_bytes())
def digest(p):return sha256(p.read_bytes()).hexdigest()
def summary():
    a,b=[read(QUAL/(s+'_REVIEW.json')) for s in 'AB']
    old=ROOT.parent/'M4-ACTIVE-OBSERVATION-USABILITY-001/review/admin';oldq=read(old/'CALIBRATED.json');u=read(QUAL/'TRANSFER_CALIBRATED.json')
    early=read(ROOT.parent/'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001/review/admin/CALIBRATED.json')
    good={s:{k for k,v in rows.items() if v['status']=='complete'} for s,rows in [('A',a),('B',b)]}
    assert not good['A']-good['B']
    pairs={};results={};native=read(HERE/'NATIVE_REVIEW.json')
    for k,proof in {**oldq,**u}.items():
        versions=[k+t for t in 'sw']
        pairs[k]=dict(calibrated_pixels=proof['checked_frame']['pixels'],closed=proof['fully_closed'],reference_directions=proof['matched_split_weld_depth_owner_source_directions'],
                      A=[a[j]['optic']['selected'] for j in versions],B=[b[j]['optic']['selected'] for j in versions])
    for k in sorted(b):
        before,after=a[k],b[k];p=after['probe_check']
        results[k]=dict(status=[before['status'],after['status']],target_pixels=[z.get('optic',{}).get('selected') for z in (before,after)],
                        first_eye_pixels=after.get('geometry',{}).get('initial',{}).get('target_visible'),reason=after['reason'],
                        candidate_png=after.get('optic',{}).get('image_sha'),total_local_points=(p or {}).get('local_used'),
                        cross_plane=(p or {}).get('angular',{}).get('state') if (p or {}).get('angular') else None)
    unchanged=sum(1 for k,r in b.items() if 'optic' in r and a[k]['optic']['image_sha']==r['optic']['image_sha'])
    known_other={k:early[k]['calibrated']['selected'] for k in ['h05','h09','h13'] if early[k]['reach'] and b[k]['status']=='unknown'}
    assert sorted(known_other)==['h05','h09','h13']
    official=read(HERE/'HISTORY.json');custody=read(HERE/'CUSTODY.json')
    residual={}
    for k in ['s03','s15','t08']:
        pp=read(ROOT/f'preflight/installed_regression_final/{k}/B/WORK.json')['producer'][0];f=pp['facts']['focus']
        residual[k]=dict(stop=f['stop_reason'],local_points=pp['work'].get('focus_localized_probe_samples',0),angular=pp.get('focus_occluder_edge',{}).get('cross_plane',{}).get('state'))
    stage=[r['probe_check']['angular'] for r in b.values() if r['probe_check'] and r['probe_check']['angular']]
    winners=[s for s in stage if s['chosen']]
    assert all(s['chosen_ray']['strictly_forward_intersections']==[] for s in winners) and len(winners)==len(good['B']-good['A'])==11
    scopes=('q02s','q02w','q03s','q03w','q05s','q05w','CLOSED','RAIL_NEAREST')
    real={}
    for k in scopes:
        av,bv=[native[s]['cases'][k] for s in 'AB']
        real[k]=dict(pixels=[v['pixels'] for v in (av,bv)],anchor=bv['anchor'],source_pair=bv['source_pair'],distance_m=bv['distance'],
                     actual_images=[v['rasters'] for v in (av,bv)],B_png=bv['png'])
    native_drift=max(d.get('max_coordinate_delta_m',0.) for arm in native.values() for d in arm['cases'].values())
    record=dict(custody=custody,holdout=dict(index_sha256=digest(QUAL/'holdout_inputs/INDEX.json'),input_count=len(b),public_responses=2*len(b),source_positive={k:len(v) for k,v in good.items()},
                gains=sorted(good['B']-good['A']),lost=[],unaffected_identical_png=unchanged,unaffected_no_image=sum('optic' not in v for v in b.values()),
                pairs=pairs,group_counts=dict(previous_open_A=7,previous_open_B=12,new_open_A=0,new_open_B=4,new_open_total=4,previous_and_new_closed_versions=6),
                angular_stage=dict(invoked=len(stage),selected=len(winners),verified_sample_addresses=sum(s['added_probes'] for s in stage),
                                   exact_chosen_ray_triangles=sum(s['chosen_ray']['tested'] for s in winners)),other_reachable_misses=known_other,per_case=results),
                historical={k:v for k,v in official.items() if k!='cases'},historical_other_reachable_misses=residual,
                native=dict(independent_cold_sessions=2,per_arm=dict(public=20,business=16,host_TCP_reads=16,constructed_frames=16,post_close_image_reopens=10),
                            real_originals=real,max_coordinate_delta_m=native_drift,ordinary_overview_prediction_regions=native['B']['cases']['RAIL_DEFAULT']['prediction_regions'],
                            native_incremental_positive=['q02s','q02w'],unchanged_native_positive=['q03s','q03w','q05s','q05w'],
                            timing_s={a:read(ROOT/f'slots/{a}/RESULT.json')['complete_slot_ns']/1e9 for a in 'AB'},model_calls=0),
                coordinate_substitution=read(HERE/'precision_bridge/RESULT.json'),posthoc_tessellation=read(HERE/'density_boundary/RESULT.json'),
                console_install=read(HERE/'CLEAN_CONSOLE.json'),blind_setup=[dict(phase='before_candidate',reason='duplicate and then inconsistent display instance; old inputs and refusal retained',correct_frozen_index=digest(QUAL/'holdout_inputs/INDEX.json'))])
    assert pairs['u01']['B']==[6289,6289] and pairs['u02']['B']==[8499,8499] and pairs['u03']['B']==[0,0]
    assert sum(v>0 for k,p in pairs.items() if k.startswith('q') and not p['closed'] for v in p['B'])==12
    with (HERE/'INDEPENDENT_RESULT.json').open('x',encoding='utf8',newline='\n') as f:json.dump(record,f,ensure_ascii=False,indent=2);f.write('\n')
    print(digest(HERE/'INDEPENDENT_RESULT.json'),len(winners),len(stage),unchanged,native_drift)
if __name__=='__main__':summary()
