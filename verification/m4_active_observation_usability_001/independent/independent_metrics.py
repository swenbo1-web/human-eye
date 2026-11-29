"""Summarize measured contexts independently; the controlled fixtures are counted by geometry and by encoding."""
from collections import Counter
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
def read(path):return json.loads(path.read_bytes())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def export():
    ap=read(HERE/'A_PAIRS.json');bp=read(HERE/'B_PAIRS.json');cal=read(HERE/'CALIBRATED.json')
    a,b=[read(HERE/(arm+'_REVIEW.json')) for arm in 'AB'];probes=read(HERE/'FEEDBACK_PROOF.json')
    groups={}
    for g in sorted(cal):
        o=cal[g]; assert ap[g]['owner_source_depth_all_equal'] and bp[g]['owner_source_depth_all_equal']
        for arm,rows in [('A',a),('B',b)]:
            for suffix in 'sw':
                k=g+suffix;assert rows[k]['geometry']['initial']['target_visible']==0 and rows[k]['optic']['all_objects_owner_or_source_mismatches']==0
                assert rows[k]['full_visibility']=='unknown' and rows[k]['rendered']<=2
                if o['fully_closed']:assert rows[k]['status']=='unknown' and rows[k]['optic']['selected']==0
        groups[g]=dict(physically_open=not o['fully_closed'],independent_pixels=o['checked_frame']['pixels'],
            split_weld_depth_source_camera_pairs=o['matched_split_weld_depth_owner_source_directions'],
            baseline=ap[g]['pixels'],candidate=bp[g]['pixels'],B_same_pose=bp[g]['same_returned_pose'],
            blind_feedback={s:{k:probes['B'][g+s][k] for k in ['additional_points','root_states','patch_component_states','attempts','selected']} for s in 'sw'})
    legacy=read(HERE/'RECORDED_100.json');live=read(HERE/'PUBLIC_LIVE_REVIEW.json');wheel=read(HERE/'PACKAGE_AND_ARCHIVE.json')
    normal=read(HERE/'CLEAN_CONSOLE.json')
    assert sha256_check(legacy,live,wheel,normal)
    changed=[k for k in a if a[k]['status']!=b[k]['status']]
    assert len(a)==len(b)==57 and len(changed)==6 and all(a[k]['status']=='unknown' and b[k]['status']=='complete' for k in changed)
    stable_with_png=[k for k in a if k not in changed and 'optic' in a[k]]
    assert all(a[k]['optic']['image_sha']==b[k]['optic']['image_sha'] for k in stable_with_png)
    assert all(not a[k]['PNG_bytes'] and not b[k]['PNG_bytes'] for k in a if k not in changed and k not in stable_with_png)
    counts={n:sum(v['status']=='complete' for v in d.values())for n,d in [('A',a),('B',b)]}
    by_arm={k:sum(int(i>=16) for v in groups.values() if v['physically_open'] for i in v[k]) for k in ['baseline','candidate']}
    assert by_arm==dict(baseline=3,candidate=7) and sum(not v['physically_open'] for v in groups.values())==2
    m=dict(candidate=wheel['B'],baseline=wheel['A'],source_main=wheel['main'],
        recorded_regression=dict(cases=100,wires=200,complete={k:len(v['complete'])for k,v in legacy['statuses'].items()},
                             legacy_successes=legacy['legacy62_retained'],budget_rejections=legacy['statuses']['B']['error'],improved=legacy['improved']),
        holdout=dict(samples=57,A_B_public_results=114,status_complete=counts,improved=changed,other_returned_png_same=len(stable_with_png),unchanged_no_image=57-len(changed)-len(stable_with_png),
                     open_versions=12,open_deliveries=by_arm,closed_stops=4,independent_camera_pairs=88,groups=groups),
        original_blender=dict(early_failed_blender=1,valid_completed=2,actual_model_calls=0,
            per_arm={k:{n:v[n] for n in ['public_exchanges','public_business','host_exchanges','rasters','confirmed_reopens']} for k,v in live['arms'].items()},
            p05_frame_pixels={k:[v['cases'][n]['pixels'] for n in ('p05s','p05w')] for k,v in live['arms'].items()},
            max_independent_depth_error_m={k:max(row.get('depth_error_m',0)for row in v['cases'].values()) for k,v in live['arms'].items()},
            other_pixel_owner_disagreements={k:sum(row.get('other_owner_mismatches',0)for row in v['cases'].values()) for k,v in live['arms'].items()}),
        clean_console=dict(dependencies=normal['dependencies_from_verified_local_install'],new_venv=normal['cold_new_venv'],
                native_source=normal['scene_source'],raw_png_sha256=normal['png_sha256'],actual_selected_pixels=normal['pixels'],
                anchor=normal['pixel'],public_business=normal['public_calls'],rasters=normal['rasters'],process_exit=normal['exit']),
        pins={name:digest(HERE/name) for name in ['A_REVIEW.json','B_REVIEW.json','A_PAIRS.json','B_PAIRS.json','CALIBRATED.json','FEEDBACK_PROOF.json','RECORDED_100.json','PUBLIC_LIVE_REVIEW.json','PACKAGE_AND_ARCHIVE.json','CLEAN_CONSOLE.json','BASELINE_RESULT.json']},
        source_archive=wheel['raw_archive'],historical_other_reachable_misses=['s03','s15','t08'])
    with (HERE/'INDEPENDENT_RESULT.json').open('x',encoding='utf8',newline='\n') as out:json.dump(m,out,ensure_ascii=False,indent=2);out.write('\n')
    print(m['holdout']['status_complete'],m['original_blender']['other_pixel_owner_disagreements'],m['original_blender']['max_independent_depth_error_m'])
def sha256_check(legacy,live,wheel,normal):
    return (legacy['labels']==100 and live['arms']['B']['rasters']==13 and wheel['B']['wheel_sha256']==normal['wheel_sha256']
            and wheel['B']['source_sha256']==normal['source'] and normal['pixel']['source_triangle_index']==0 and normal['pixels']==2898)
if __name__=='__main__':export()
