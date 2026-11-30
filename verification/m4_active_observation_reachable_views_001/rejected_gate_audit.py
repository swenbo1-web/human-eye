"""Record the two historical budget controls and the six physical outcomes without admitting B."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

spec=spec_from_file_location('unchanged_admission_grade',Path(__file__).with_name('grade.py'))
g=module_from_spec(spec)
spec.loader.exec_module(g)


ERROR='Attention raster pixel work budget exceeded'
LOCKED='a25b6e437027a9560e352fbd2a38075885fc977ee153aec9058391cf018ddb3d'


def packets(folder):
    packets=([json.loads(row) for row in (folder/name).read_bytes().splitlines()] for name in ('TX.bin','RX.bin'))
    tx,rx=packets
    g.require(len(tx)==len(rx)==2 and all(t['id']==r['id'] for t,r in zip(tx,rx,strict=True))
              and g.read(folder/'PROCESS.json')['exit']==0,'historical_budget_control_did_not_close_actual_original_public_stdio')
    return tx[1],rx[1]


def budget_row(root,label):
    current=root/'preflight'
    early=current/'history_baseline/historical_107'/label
    later=current/'history_paired/historical_107'/label/'B'
    captures={arm:g.pin(p/'CAPTURE.json') for arm,p in (('A',early),('B',later))}
    tx_a,rx_a=packets(early)
    tx_b,rx_b=packets(later)
    g.require(tx_a==tx_b and captures['A']['sha256']==captures['B']['sha256'],
              'rejected_budget_preservation_uncertain_because_the_original_request_or_scene_differed')
    log_a,log_b=(g.read(p/'WORK.json') for p in (early,later))
    g.require(log_a['closed']==log_b['closed']==['stdio_eof'],
              'budget_difference_was_not_a_final_public_response_after_closed_process')
    a=json.loads(rx_a['result']['content'][0]['text'])
    g.require(rx_a['result']['isError'] and a['error']==ERROR
              and [x['completed'] for x in log_a['rasters']]==[True,False] and not log_a['producer'],
              'actual_inherited_budget_refusal_was_not_attached_to_original_second_raster')
    if label=='t10':
        b=json.loads(rx_b['result']['content'][0]['text'])
        g.require(rx_b['result']['isError'] and b['error']==ERROR
                  and [x['completed'] for x in log_b['rasters']]==[True,False] and not log_b['producer'],
                  'second_historical_budget_result_also_changed')
        disposition={'status':'error','public_error':b['error'],'actual_attempt_outcomes':[True,False]}
    else:
        trial={'capture':g.read(early/'CAPTURE.json'),'arguments':tx_a['params']['arguments']}
        candidate=g.archived_scope(later,trial)
        g.require(not rx_b['result']['isError'] and candidate['status']=='complete'
                  and candidate['first_valid_frame']==2 and
                  [x['completed'] for x in log_b['rasters']]==[True,True],
                  't11_recorded_product_status_does_not_prove_a_true_new_scene_or_bounded_raster')
        stage=candidate['product_probe_provenance']['projection_interior_refinement']
        g.require(stage is not None and stage['actual_new_local_addresses']>0
                  and stage['actually_selected_same_camera'] is not None,
                  't11_changed_actual_view_did_not_have_independently_witnessed_new_interior_resampling')
        single=early/'state.json.active_observation'
        a_png,=(g.pin(x) for x in single.rglob('*.png'))
        a_npz,=(g.pin(x) for x in single.rglob('*.npz'))
        b_frame=candidate['constructed_frames'][0]
        g.require(a_png['sha256']==b_frame['PNG']['sha256'] and g.raster_arrays_equal({'NPZ':a_npz},b_frame),
                  't11_two_arms_do_not_share_the_original_first_raster_content_and_current_depth_owner_source')
        disposition={'status':'complete','actual_attempt_outcomes':[True,True],
                     'A_completed_SCENE_PNG':a_png,'A_completed_SCENE_NPZ':a_npz,
                     'same_first_RGB_depth_owners_source_arrays':True,'B_independent_optical_and_proposal_result':candidate,
                     'policy_difference':'new_intersection_validated_local_interior_sampling_selected_a_different_supported_second_view',
                     'A_failed_second_view_no_retained_pose_or_PNG':True}
    return {'A':{'status':'error','public_error':a['error'],'actual_attempt_outcomes':[True,False]},
            'B':disposition,'actual_same_request_and_full_original_capture':True,'current_capture_pins':captures,
            'raw_WIRE_and_work':{a:{p:g.pin(folder/p) for p in ('TX.bin','RX.bin','WORK.json','PROCESS.json')}
                                 for a,folder in (('A',early),('B',later))}}


def audit(root):
    g.bind(root)
    f,a,_=g.plan_inputs(root)
    p=root/'preflight/history_paired/RESULT.json'
    h=g.read(p)
    g.require(h['passed'] is False and h['processes']==388 and h['Blender']==h['models']==0
              and h['source']=={arm:g.official(root,arm)[1]['source_sha256'] for arm in 'AB'},
              'expected_exact_authoritative_failed_closed_current_historical_quality_gate_not_read_from_disk')
    bad={suite:row['invalid'] for suite,row in h['denominators'].items() if row['invalid']}
    g.require(bad=={'historical_107':['t11']} and all(not x['lost_or_changed_successes'] for x in h['denominators'].values()),
              'other_prior_original_source_regressions_not_explained_in_failed_receipt')
    try:
        g.archived(root)
    except ValueError as e:
        g.require(str(e)=='complete_194_independent_sealed_production_history_replay_did_not_close_without_loss',
                  'canonical_archive_rejected_before_reading_actual_failed_authority_or_for_unrelated_reason')
        failure=str(e)
    else:
        raise ValueError('quality_failure_must_never_publish_passing_canonical_gate')
    rows={}
    for label,(suite,_) in g.SOURCE.items():
        original,mark,_=g.authorized_source(root,label,a)
        d=root/'preflight'
        A,B=(g.archived_scope(path,original) for path in
             (d/'history_baseline'/suite/label,d/'history_paired'/suite/label/'B'))
        a0,b0=A['constructed_frames'][0],B['constructed_frames'][0]
        g.require(A['status']=='unknown' and A['actual_source_pixel_counts']==[0,0]
                  and A['nearest']==B['nearest'] and a0['same_actual_camera_matrices']==b0['same_actual_camera_matrices']
                  and a0['PNG']['sha256']==b0['PNG']['sha256'] and g.raster_arrays_equal(a0,b0)
                  and B['first_valid_frame']==2 and B['delivered']['winning_source_pixels']>=16,
                  'individual_known_reachable_same_source_closed_A_B_recovery_did_not_hold')
        rows[label]={'A':A,'B':B,'same_actual_first_camera_color_and_depth_source_arrays':True,'known_input_pin':mark}
    row=h['suites']['independent_63']['r03']
    g.require(row['A']['status']==row['B']['status']=='unknown','r03_should_have_remained_same_historical_unknown')
    return {'passed':False,'quality':False,'candidate_admission':False,'formal_Blender':0,'models':0,
            'frozen_necessary_budget_rejects_retained':1,'frozen_necessary_budget_reject_denominator':2,
            'architectural_historical_rejection':failure,'prior_194_actual_pair':g.pin(p),
            'archived_same_world_and_raw_TX_six':rows,'archived_recovered':list(rows),
            'archived_downstream_r03_unchanged':{'A':'unknown','B':'unknown'},
            'formal_native_slots_started':0,'exact_inputs':f,
            'preflight_native_replay_not_formal':g.pin(root/'preflight/GRADER_QUALIFICATION.json'),
            'prior_refusal_controls':{k:budget_row(root,k) for k in ('t10','t11')},
            'alternate_rejection_auditor':g.pin(__file__),**g.script_pins()}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda a:Path(a).resolve(strict=True))
    job=parser.parse_args()
    g.require(job.root.name==g.BATCH and g.digest(g.__file__)==LOCKED,'frozen_accepted_grader_changed')
    g.require(not (job.root/'slots').exists() or not any((job.root/'slots').iterdir()),
              'there_was_a_formal_native_slot_before_required_regression_gate')
    result=audit(job.root)
    p=job.root/'preflight/ARCHIVED_INSTALLED_AB_AUDIT_FAILED.json'
    raw=(json.dumps(result,default=g.old.encoder,sort_keys=True,allow_nan=False,ensure_ascii=False,indent=2)+'\n').encode('utf8')
    with p.open('xb') as file:
        file.write(raw)
    g.require(p.read_bytes()==raw and g.read(p)['passed'] is False,'negative_acknowledgment_file_changed_or_falsely_passed')
    print(json.dumps(g.pin(p)),flush=True)
