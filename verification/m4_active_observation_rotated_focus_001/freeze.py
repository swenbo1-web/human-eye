"""Authorize the next actual owned slot from immutable, separately graded phases."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from admission import PLAN,ADMISSION

BATCH='M4-ACTIVE-OBSERVATION-ROTATED-FOCUS-001'
PRIOR='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
TOOLS=('owned_blender_peer.py','private_producer_trace.py','capture_contract.py',
       'replay_peer.py','verify_native_peer_bootstrap.py')
ROLES={'recovery':('A','B'),'rotation':('B','C')}

def need(ok,error):
    if not ok:
        raise ValueError(error)


def object_fields(pairs):
    values={}
    for k,v in pairs:
        need(k not in values,'duplicate_JSON_member/'+k)
        values[k]=v
    return values


def invalid_constant(value):
    raise ValueError('nonfinite_JSON_constant/'+value)


def decode(raw):
    return json.loads(raw,object_pairs_hook=object_fields,parse_constant=invalid_constant)


def document(path):
    return decode(Path(path).read_bytes())


def pin(path):
    file=Path(path).resolve(strict=True)
    raw=file.read_bytes()
    if file.suffix.lower()=='.json':
        decode(raw)
    return {'path':str(file),'sha256':sha256(raw).hexdigest(),'bytes':len(raw)}


def verified(record):
    need(pin(record['path'])==record,'admission_input_drift/'+Path(record['path']).name)
    return Path(record['path'])


def save(path,doc):
    raw=(json.dumps(doc,indent=2,sort_keys=True,allow_nan=False,ensure_ascii=False)+'\n').encode('utf8')
    need(decode(raw)==doc,'admission_encoder_changed_document')
    with path.open('xb') as f:
        f.write(raw)
    need(path.read_bytes()==raw and document(path)==doc,'admission_publish_truncated')
    return pin(path)


def artifacts(value, reserved):
    if isinstance(value,dict):
        if set(value)=={'path','sha256','bytes'}:
            target=Path(value['path']).resolve(strict=True)
            need(not target.is_relative_to(reserved),'do_not_read_reserved_review_inputs')
            yield verified(value)
        else:
            for field in value.values():
                yield from artifacts(field,reserved)
    elif isinstance(value,list):
        for field in value:
            yield from artifacts(field,reserved)


def preserve_sources(root,repo,paths):
    sources=root/'postflight/frozen_sources'
    sources.mkdir(parents=True)
    index={}
    for path in paths:
        target=Path(path['path'])
        if target.suffix.lower() not in ('.py','.md'):
            continue
        verified(path)
        if target.is_relative_to(repo):
            key=target.relative_to(repo)
        elif target.is_relative_to(root):
            key=target.relative_to(root)
        else:
            key=Path('prior_dependencies',target.relative_to(root.parent).parts[0],target.name)
        dest=sources/key
        need(len(str(dest))<260 and key.as_posix() not in index,'snapshot_path_collides_or_is_too_long')
        dest.parent.mkdir(parents=True,exist_ok=True)
        blob=target.read_bytes()
        with dest.open('xb') as stream:
            stream.write(blob)
        need(dest.read_bytes()==blob,'source_snapshot_mismatch')
        index[key.as_posix()]=path
    return save(sources/'INDEX.json',index)




def install_paths(root,phase):
    before=root.parent
    b=before/PRIOR/'preflight/INSTALL_CUSTODY.json'
    if phase=='recovery':
        return before/'M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001/preflight/INSTALL_CUSTODY.json',b
    return b,root/'preflight/INSTALL_CUSTODY.json'


def phase_baseline(root,phase):
    pre=root/'preflight'
    here=pre/phase
    code=Path(__file__).resolve().parent
    plan=pre/'ADMIN_PLAN.md'
    admission_path=pre/'ADMIN_ADMISSION.json'
    admission=document(admission_path)
    need((pin(plan)['sha256'],pin(admission_path)['sha256'])==(PLAN,ADMISSION),'fixed_plan_drift')
    recovery=pre/'RECOVERY_ADMISSION.json'
    closed=document(recovery)
    need(closed['passed'] and closed['historical_actual_packets_reused']==388
         and closed['true_fixed_camera_pairs_reused']==4 and len(closed['rejected_controls'])==5,
         'same_camera_admission_has_no_current_evidence')
    need(not (root/phase/'slots').exists() or not any((root/phase/'slots').iterdir()),'formal_phase_started_early')
    inst_a,inst_b=install_paths(root,phase)
    a,b=ROLES[phase]
    qualifications=pre/('RECOVERY_QUALIFICATION_A_B.json' if phase=='recovery' else 'ROTATION_QUALIFICATION_B_C.json')
    need(document(qualifications)['passed'] is True,'independent_phase_qualification_failed')
    extra=[plan,admission_path,recovery,qualifications,inst_a,inst_b,*[code/x for x in TOOLS],
           code/'admission.py',code/'freeze.py',code/'grade.py']
    actual={}
    for arm,path in zip((a,b),(inst_a,inst_b),strict=True):
        install=document(path)
        actual[arm]=install
        need(install['passed'] and install['runtime_sources']==147 and len(install['source_manifest'])==147,
             'actual_fixed_install_denominator/'+arm)
        if arm in admission:
            expected=admission[arm]
            need(install['candidate_commit']==expected['commit'] and install['source_sha256']==expected['source_sha256']
                 and install['wheel']['sha256']==expected['wheel_sha256'],'actual_fixed_install_drift/'+arm)
        extra.extend(verified(install[k]) for k in ('wheel','build','python','blender'))
        site=Path(install['installation']['path']).resolve(strict=True)
        for item in install['source_manifest']:
            need(pin(site/item['path'])['sha256']==item['sha256'],'actual_installed_member_drift/'+item['path'])
        replay=here/'production_replay_qualification'/arm
        probe=here/'real_entry_probe'/arm
        bootstrap=here/'native_peer_bootstrap'/arm/'RESULT.json'
        q=document(replay/'RESULT.json')
        pr=document(probe/'RESULT.json')
        need(q['passed'] and q['blender_started'] is False and q['replay_only'] is True and q['model']==0
             and pr['passed'] and pr['blender_started'] is False and pr['model']==0 and document(bootstrap)['passed'],
             'actual_owned_runner_qual_or_appointment_failed/'+phase+'/'+arm)
        extra.extend(replay/k for k in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','IMAGE_REOPEN.json'))
        extra.extend(probe/k for k in ('AT_APPOINTMENT.json','RESULT.json','WIRE_INDEX.json'))
        extra.append(bootstrap)
    reserved=root/'review/admin'
    if phase=='recovery':
        binding=here/'ASSET_BINDING.json'
        reuse=here/'FIXTURE_REUSE.json'
        refs=document(reuse)
        receipt=document(binding)
        need(refs['passed'] and refs['authoring_processes']==refs['authoring_saves']==0
             and receipt['asset']['sha256']==admission['native_fixture_sha256']
             and receipt['ordinary_rail_asset']['sha256']==admission['ordinary_rail_sha256'],'recovery_asset_changed')
        extra.extend([binding,reuse,code/'bind_recovery.py',code/'real_mcp_recovery.py'])
        extra.extend(artifacts(refs,reserved))
        for key in ('builder','builder_dependency'):
            saved=refs['retained_previous_scripts'][key]
            original=receipt[key]
            need(saved['sha256']==original['sha256'] and saved['bytes']==original['bytes'],
                 'sparse_checkout_historical_source_drift/'+key)
        extra.extend(artifacts({k:v for k,v in receipt.items() if k not in ('builder','builder_dependency')},reserved))
        extra.extend(artifacts(document(receipt['stock']['path']),reserved))
    else:
        earlier=root/'postflight/RECOVERY_FORMAL_AUDIT.json'
        recovered=document(earlier)
        need(recovered['passed'] is True,'native_recovery_pair_incomplete')
        stage_seal=root/'recovery/sealed/RAW_INDEX.json'
        need(stage_seal.is_file(),'native_recovery_not_sealed')
        binding=here/'ASSET_BINDING.json'
        receipt=document(binding)
        need(receipt['passed'],'rotation_asset_unbound')
        build=document(actual['C']['build']['path'])
        need(build['parent_commit']==actual['B']['candidate_commit'] and build['builds']==build['installs']==1
             and build['changed']==['human_eye_plugin/observation_focus.py'],'rotation_candidate_scope_expanded')
        history=here/'history/RESULT.json'
        h=document(history)
        need(h['passed'] and h['new_processes']==h['prior_actual_processes_reused']==194
             and h['source']=={a:actual[a]['source_sha256'],b:actual[b]['source_sha256']},'candidate_history_regressed')
        independent=pre/'ROTATION_ARCHIVED_AB_AUDIT.json'
        need(document(independent)['passed'] is True,'rotated_four_or_eight_combos_not_validated')
        dev=pre/'product_controls'
        faults=dev/'DIRECTED_FAULTS.json'
        proof=dev/'DEVELOPMENT_RECEIPT.json'
        need(pin(faults)['sha256']=='14734386c947d7d16b5ee66f12c988cd1098c54313bddd2cb4f19a670d78e304'
             and pin(proof)['sha256']=='f2fb2eabda8468383e31fc7780e9a344c1c3c473ccb4bb7b61652913df93f357',
             'bounded_candidate_fault_controls_changed')
        for tag,number in (('disclosed_C',12),('old_tasks_C',16)):
            d=here/tag
            obj=document(d/'OBSERVED.json')
            need(obj['passed'] and obj['actual_call_count']==number and obj['source_sha256']==actual['C']['source_sha256'],
                 'candidate_archival_replay_failed/'+tag)
            extra.extend(d/k for k in ('OBSERVED.json','RESULT.json','CAPTURE.json','REQUESTS.json','CHILD_CLOSE.json'))
        tools=[pre/'packaged_cli/verified'/v/'TOOLS.json' for v in 'BC']
        need(tools[0].read_bytes()==tools[1].read_bytes(),'public_tool_catalog_changed')
        extra.extend([earlier,stage_seal,binding,history,independent,faults,proof,*tools])
        extra.extend(artifacts(receipt,reserved))
        for item in (here/'STOCK_CAPTURE_INDEX.json',here/'fixture/STOCK_CAPTURE_INDEX.json'):
            if item.is_file():
                extra.append(item)
                extra.extend(artifacts(document(item),reserved))
        extra.extend(sorted(code.glob('*.py')))
    picks=list(dict.fromkeys(Path(p).resolve(strict=True) for p in extra))
    need(not any(p.is_relative_to(reserved) for p in picks),'reserved_review_scope')
    pins=[pin(p) for p in picks]
    gate={'batch':BATCH,'phase':phase,'stage':'baseline','baseline_installation':pin(inst_a),
          'candidate_installation':pin(inst_b),'asset_binding':pin(binding),'inputs':pins,
          'limits':{'owned_slots':2,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64}}
    draft=save(here/'REHEARSED_BASELINE.json',gate)
    need(document(draft['path'])==gate,'frozen_receipt_readback')
    for item in gate['inputs']:
        verified(item)
    print(json.dumps(save(here/'FROZEN_BASELINE.json',gate)),flush=True)


def phase_candidate(root,phase):
    pre=root/'preflight'
    here=pre/phase
    a,b=ROLES[phase]
    frozen=here/'FROZEN_BASELINE.json'
    gate=document(frozen)
    need((gate['batch'],gate['phase'],gate['stage'])==(BATCH,phase,'baseline'),'baseline_freeze_mismatch')
    for item in gate['inputs']:
        verified(item)
    sent=root/phase/'slots'/a
    missing=root/phase/'slots'/b
    need(not missing.exists() and document(sent/'RESULT.json')['passed'],'first_cold_slot_failed_or_second_started_early')
    audit=pre/('RECOVERY_NATIVE_A_AUDIT.json' if phase=='recovery' else 'ROTATION_NATIVE_B_AUDIT.json')
    need(document(audit)['passed'],'independent_first_cold_slot_failed')
    archived=pin(frozen)
    reviewed=pin(audit)
    sources=[pin(sent/k) for k in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','HOST_CLOSED.json','IMAGE_REOPEN.json')]
    gate.update(stage='candidate',baseline_freeze=archived,baseline_audit=reviewed,
                inputs=[*gate['inputs'],archived,reviewed,*sources])
    print(json.dumps(save(here/'FROZEN_CANDIDATE.json',gate)),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    cli.add_argument('phase',choices=tuple(ROLES))
    cli.add_argument('step',choices=('baseline','candidate'))
    args=cli.parse_args()
    need(args.root.name==BATCH,'wrong_batch')
    {'baseline':phase_baseline,'candidate':phase_candidate}[args.step](args.root,args.phase)
