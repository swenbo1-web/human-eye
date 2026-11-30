"""Verify the independently released four cases and eight attribute combinations."""

import argparse
from importlib.util import module_from_spec,spec_from_file_location
import json
from pathlib import Path


HERE=Path(__file__).resolve()
spec=spec_from_file_location('shared_exact_rotation_focus',HERE.with_name('grade.py'))
g=module_from_spec(spec)
spec.loader.exec_module(g)


def evaluate(root):
    f,admitted=g.parse_plan(root)
    scope=root/'preflight/rotation/disclosed_C'
    result=g.read(scope/'RESULT.json')
    cap=g.read(scope/'CAPTURE.json')['scenarios']
    requests={x['label']:x for x in g.read(scope/'REQUESTS.json')}
    variants=[f'{i:03b}' for i in range(8)]
    originals=('r01','r02','r03','r04')
    labels=(*originals,*('combo'+x for x in variants))
    g.require(set(requests)==set(labels)==set(result['cases']) and result['closed_process_exit']==0
              and result['passed'] and result['source_host_closed'] and result['formal_Blender']==result['model_calls']==0,
              'exact_four_original_and_eight_rotation_combo_closed_actual_C_denominator')
    source=g.read(scope/'STARTUP/initialize_RX.bin')['result']['_meta']['human_eye']
    g.require(source['source_sha256']==g.installation(root,'C')[1]['source_sha256'] and source['source_kind']=='installed_distribution'
              and result['capture_sha256']==g.dig(scope/'CAPTURE.json') and result['request_sha256']==g.dig(scope/'REQUESTS.json'),
              'C_actual_observation_source_or_old_exact_geometry_arguments_changed')
    previous=g.previous_public(root,admitted)
    old_runtime=root.parent/g.PRIOR/'review/admin'
    prior_blind=g.read(old_runtime/'BLIND_SCORE.json')
    prior_combos=g.read(old_runtime/'ROTATION_CONTROLS.json')
    cases={}
    for label in labels:
        name=label.removeprefix('combo')
        sealed_cap,args,original=g.old_origin(root,admitted,name)
        here=scope/label
        tx,rx=g.read(here/'TX.bin'),g.read(here/'RX.bin')
        b=g.old_replay(root,admitted,name,sealed_cap,args)
        actual=cap[requests[label]['asset']]
        g.require(actual==sealed_cap and requests[label]['arguments']==tx['params']['arguments']==args
                  and tx['id']==rx['id'] and tx['params']['name']=='human_eye_scene_observe',
                  'rotation_rename_or_reorder_control_not_exact_original_geometry_and_task')
        p=g.read(here/'PRODUCER.json')
        body,images=g.view.old.public_payload(rx)
        c=g.focus(scope,'C',actual,p,body,images)
        s0=b['constructed_frames'][0]
        s1=c['constructed_frames'][0]
        g.require(b['nearest']==c['nearest'] and s0['PNG']['sha256']==s1['PNG']['sha256']
                  and g.prior.raster_arrays_equal(s0,s1) and s0['same_actual_camera_matrices']==s1['same_actual_camera_matrices']
                  and result['cases'][label]['actual_rasters']==c['actual_rasters'],
                  'rotation_recovery_lost_actual_B_nearest_source_or_changed_first_scene_raster')
        old=prior_blind[label] if label in originals else prior_combos[name]
        counts=old['frames' if label in originals else 'actual_views']
        g.require(b['actual_source_pixel_counts']==counts and b['status']==old['status'],
                  'prior_raw_installed_replay_differs_from_independent_known_actual_old_outcome')
        if name in ('r02','111'):
            g.require(b['actual_source_pixel_counts']==[0,0] and c['first_valid_frame']==2
                      and c['actual_proposals']['proved_preparation_stop']['retained_candidates'],
                      'known_rotated_actual_scan_limit_miss_not_recovered_through_complete_retained_candidate')
        if name=='r04':
            g.require(c['status']=='unknown' and c['actual_source_pixel_counts']==[0,0],
                      'proven_full_enclosure_incorrectly_claims_actual_visible_source_raster')
        if b['status']=='complete':
            g.require(c['status']=='complete' and b['delivered']['PNG']['sha256']==c['delivered']['PNG']['sha256']
                      and g.prior.raster_arrays_equal(b['delivered'],c['delivered']),
                      'retained_rotation_old_success_original_frame_or_same_pose_depth_array_changed')
        cases[label]={'B':b,'C':c,'exact_input':original,'current_TX':g.pin(here/'TX.bin'),'current_RX':g.pin(here/'RX.bin')}
    return {'passed':True,'fixture':f,**previous,'four_independent_old_inputs':{k:cases[k] for k in originals},
            'eight_one_attribute_rotation_and_rename_cases':{k:cases[k] for k in labels if k not in originals},
            'actual_installed_source':g.pin(scope/'RESULT.json'),'formal_Blender':0,'models':0,'audit_script':g.pin(HERE),
            'shared_independent_optical_grader':g.pin(g.__file__)}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda x:Path(x).resolve(strict=True))
    job=cli.parse_args()
    g.bind(job.root)
    out=job.root/'preflight/ROTATION_ARCHIVED_AB_AUDIT.json'
    print(json.dumps(g.old.save(out,evaluate(job.root)),ensure_ascii=False),flush=True)
