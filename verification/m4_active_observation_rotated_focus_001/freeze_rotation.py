"""Publish rotation admission without changing the pinned recovery publisher."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from freeze import (BATCH, PLAN, ADMISSION, TOOLS, artifacts, document, install_paths,
                    need, phase_candidate, pin, save, verified)

RUNNERS=('real_mcp_rotation.py','rotated_blender_peer.py','rotated_replay_peer.py',
         'build_rotation_fixture.py','rotated_inputs.py','bind_rotation.py')
PINNED_SCRIPTS=(*TOOLS,*RUNNERS,'admission.py','freeze.py','freeze_rotation.py',
                'grade.py','rotation_grade.py','regression.py','disclosed_replay.py','build_candidate.py',
                'packaged_cli.py','phase_seal.py')


def rotation(root):
    pre=root/'preflight'
    here=pre/'rotation'
    code=Path(__file__).resolve().parent
    plan,admin=pre/'ADMIN_PLAN.md',pre/'ADMIN_ADMISSION.json'
    need((pin(plan)['sha256'],pin(admin)['sha256'])==(PLAN,ADMISSION),'fixed_plan_drift')
    admission=document(admin)
    needle=pre/'RECOVERY_ADMISSION.json'
    recovery_audit=root/'postflight/RECOVERY_FORMAL_AUDIT.json'
    phase_archive=root/'recovery/sealed/RAW_INDEX.json'
    last=document(phase_archive)
    need(document(needle)['passed'] and document(recovery_audit)['passed']
         and last['passed'] and last['actual_native_slots']==2 and last['models']==0,
         'native_recovery_pair_has_no_closed_archive')
    need(not (root/'rotation/slots').exists() or not any((root/'rotation/slots').iterdir()),'rotation_started_early')
    a,b=install_paths(root,'rotation')
    old,new=map(document,(a,b))
    need(old['candidate_commit']==admission['B']['commit'] and old['source_sha256']==admission['B']['source_sha256']
         and old['wheel']['sha256']==admission['B']['wheel_sha256'] and new['passed'] and old['passed'],
         'rotation_actual_install_identity_changed')
    build=document(new['build']['path'])
    need(build['parent_commit']==old['candidate_commit'] and build['builds']==build['installs']==1
         and build['changed']==['human_eye_plugin/observation_focus.py'],'rotation_candidate_scope_expanded')
    extra=[plan,admin,needle,recovery_audit,phase_archive,a,b,*[code/x for x in PINNED_SCRIPTS]]
    for arm,inst in (('B',old),('C',new)):
        need(inst['runtime_sources']==len(inst['source_manifest'])==147,'rotation_installed_denominator')
        extra.extend(verified(inst[k]) for k in ('wheel','build','python','blender'))
        site=Path(inst['installation']['path']).resolve(strict=True)
        for item in inst['source_manifest']:
            need(pin(site/item['path'])['sha256']==item['sha256'],'actual_installed_member_drift/'+item['path'])
        replay=here/'production_replay_qualification'/arm
        probe=here/'real_entry_probe'/arm
        bootstrap=here/'native_peer_bootstrap'/arm/'RESULT.json'
        q=document(replay/'RESULT.json')
        pr=document(probe/'RESULT.json')
        need(q['passed'] and q['blender_started'] is False and q['replay_only'] is True and q['model']==0
             and pr['passed'] and pr['blender_started'] is False and pr['model']==0
             and document(bootstrap)['passed'],'rotation_owned_runner_qual_or_appointment_failed/'+arm)
        extra.extend(replay/k for k in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','IMAGE_REOPEN.json'))
        extra.extend(probe/k for k in ('AT_APPOINTMENT.json','RESULT.json','WIRE_INDEX.json'))
        extra.append(bootstrap)
    binding=here/'fixture/ASSET_BINDING.json'
    receipt=document(binding)
    need(receipt['passed'] and receipt['asset']['sha256']=='da4f39bf9516aeff0baf0c68ea5faefc75d6cd39ad978c16104217c5f252b97c',
         'rotation_fixture_unbound')
    reserved=root/'review/admin'
    extra.extend([binding,*artifacts(receipt,reserved),*artifacts(document(receipt['stock']['path']),reserved)])
    history=here/'history/RESULT.json'
    h=document(history)
    need(h['passed'] and h['new_processes']==h['prior_actual_processes_reused']==194
         and h['source']=={'B':old['source_sha256'],'C':new['source_sha256']},'candidate_history_regressed')
    independent=pre/'ROTATION_ARCHIVED_AB_AUDIT.json'
    software=pre/'ROTATION_QUALIFICATION_B_C.json'
    need(document(independent)['passed'] and document(software)['passed'],'rotated_closed_originals_not_validated')
    dev=pre/'product_controls'
    faults=dev/'DIRECTED_FAULTS.json'
    proof=dev/'DEVELOPMENT_RECEIPT.json'
    need(pin(faults)['sha256']=='14734386c947d7d16b5ee66f12c988cd1098c54313bddd2cb4f19a670d78e304'
         and pin(proof)['sha256']=='f2fb2eabda8468383e31fc7780e9a344c1c3c473ccb4bb7b61652913df93f357',
         'bounded_candidate_fault_controls_changed')
    for tag,num in (('disclosed_C',12),('old_tasks_C',16)):
        d=here/tag
        obj=document(d/'OBSERVED.json')
        need(obj['passed'] and obj['actual_call_count']==num and obj['source_sha256']==new['source_sha256'],
             'candidate_archival_replay_failed/'+tag)
        extra.extend(d/k for k in ('OBSERVED.json','RESULT.json','CAPTURE.json','REQUESTS.json','CHILD_CLOSE.json'))
    tools=[pre/'packaged_cli/verified'/v/'TOOLS.json' for v in 'BC']
    need(tools[0].read_bytes()==tools[1].read_bytes(),'public_tool_catalog_changed')
    extra.extend([history,independent,software,faults,proof,*tools,pre/'SOURCE_REPLAY_INITIAL_IMPORT.json'])
    candidates=list(dict.fromkeys(p.resolve(strict=True) for p in extra))
    need(not any(p.is_relative_to(reserved) for p in candidates),'reserved_review_scope')
    bindings=[pin(p) for p in candidates]
    gate={'batch':BATCH,'phase':'rotation','stage':'baseline','baseline_installation':pin(a),
          'candidate_installation':pin(b),'asset_binding':pin(binding),'inputs':bindings,
          'limits':{'owned_slots':2,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64}}
    draft=save(here/'REHEARSED_BASELINE.json',gate)
    need(document(draft['path'])==gate,'rotation_receipt_readback')
    for row in bindings:
        verified(row)
    print(json.dumps(save(here/'FROZEN_BASELINE.json',gate)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('step',choices=('baseline','candidate'))
    args=parser.parse_args()
    need(args.root.name==BATCH,'wrong_batch')
    if args.step=='baseline':
        rotation(args.root)
    else:
        phase_candidate(args.root,'rotation')
