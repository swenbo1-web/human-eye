"""Pin the actual installed qualification and each genuine owned launch."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-REACHABLE-VIEWS-001'
PRIOR='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
PLAN='fc414ca376aff6dc586fab868abcbd611d1a2fc2eb98b2581b11a0fcea1d5e08'
ADMISSION='73772560694a2cc071b01cd3dc5446be5564380e4ebaffef18ac93b2010235b7'
FIXTURE_REFS=('ASSET_BINDING.json','AUTHORING.json','STOCK_CAPTURE_INDEX.json',
              'SCENE_LAYERS.json','REQUESTS.json','EXACT_NATIVE_PROJECTION.json','PRIOR_SOURCE_CUSTODY.json')
INDEPENDENT_PROOFS=('GRADER_CALIBRATION.json','ARCHIVED_INSTALLED_AB_AUDIT.json','GRADER_QUALIFICATION.json')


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



def baseline(root,repo):
    pre=root/'preflight'
    folder=Path(__file__).resolve().parent
    need(not (root/'slots').exists() or not any((root/'slots').iterdir()),'native_before_freeze')
    plan,admit=pre/'ADMIN_PLAN.md',pre/'ADMIN_ADMISSION.json'
    admission=document(admit)
    need(pin(plan)['sha256']==PLAN and pin(admit)['sha256']==ADMISSION and admission['plan_sha256']==PLAN
         and plan.read_bytes()==(root/'review/PLAN.md').read_bytes()
         and admit.read_bytes()==(root/'review/ADMISSION.json').read_bytes(),'frozen_plan_or_admission_changed')
    known={'PUBLIC_TASK.json':'public_task_sha256','RAY_DIAGNOSIS.json':'ray_diagnosis_sha256',
           'CHART_DIAGNOSIS.json':'chart_diagnosis_sha256'}
    for name, expected in known.items():
        need(pin(pre/name)['sha256']==admission[expected],'public_control_changed/'+name)
    a=root.parent/PRIOR/'preflight/INSTALL_CUSTODY.json'
    b=pre/'INSTALL_CUSTODY.json'
    old,new=map(document,(a,b))
    need(old['passed'] and new['passed'] and old['candidate_commit']==admission['product']
         and old['source_sha256']==admission['source_sha256']
         and old['wheel']['sha256']==admission['wheel_sha256']
         and old['runtime_sources']==new['runtime_sources']==admission['runtime_files']==147,
         'wrong_isolated_candidate_or_baseline')
    installs=[]
    for install in (old,new):
        installs.extend(verified(install[k]) for k in ('wheel','build','blender','python'))
        site=Path(install['installation']['path']).resolve(strict=True)
        need(len(install['source_manifest'])==install['runtime_sources'],'wrong_source_manifest_denominator')
        for src in install['source_manifest']:
            need(pin(site/src['path'])['sha256']==src['sha256'],'installed_source_changed/'+src['path'])
    build=document(new['build']['path'])
    need(build['parent_commit']==old['candidate_commit'] and build['builds']==build['installs']==1
         and build['changed']==['human_eye_plugin/observation_focus.py'],'candidate_build_not_direct_or_single')
    history=pre/'history_paired/RESULT.json'
    h=document(history)
    need(h['passed'] and h['processes']==388 and h['Blender']==h['models']==0
         and h['source']=={'A':old['source_sha256'],'B':new['source_sha256']}
         and h['candidate_closed_original_reused']==102,'wrong_exact_history')
    bind=pre/'fixture/ASSET_BINDING.json'
    bound=document(bind)
    need(bound['passed'] and bound['save_count']==bound['source_authoring_saves']==1
         and bound['rasters']==0 and bound['reopened_source_exact'] is True
         and bound['asset']['sha256']=='0614339de496a46b9228d094750ae7a73031075288e6454a1f7c6136b3bceeeb'
         and bound['ordinary_rail_asset']['sha256']=='f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce',
         'missing_actual_native_asset_proof')
    authored=document(pre/'AUTHORING_CLOSED.json')
    need(authored['returncode']==0,'owned_fixture_authoring_did_not_close')
    extra=[*sorted(folder.glob('*.py')),folder/'INSTALL_AND_USE.md',plan,admit,
           *(pre/name for name in known),a,b,*installs,
           *(pre/'fixture'/name for name in FIXTURE_REFS),history,pre/'history_baseline/RESULT.json',pre/'AUTHORING_CLOSED.json',pre/'AUTHORING_REGISTERED.json']
    reserved=root/'review/admin'
    initial=pre/'production_replay_qualification/A/RESULT.json'
    failed=document(initial)
    calibrated=pre/'native_calibration/RESULT.json'
    calibration=document(calibrated)
    need(failed['passed'] is False and failed['blender_started'] is False
         and failed['failures']==['ValueError: ordinary_no_image_changed']
         and calibration['passed'] and pin(calibrated)['sha256']=='3f8a466f90e95e953b0294509134e93d4a2b957573f2dccb817ff15f732b1c52',
         'qualification_failure_or_reopened_source_calibration_changed')
    product_dev=pre/'product_controls'
    directed=product_dev/'DIRECTED_CHECKS.json'
    final_dev=product_dev/'final/B/RESULT.json'
    dev_receipt=product_dev/'DEVELOPMENT_RECEIPT.json'
    need(pin(directed)['sha256']=='0d002f94cf5446049ccf0383c9b25468a5f74e8d47788b8bc62f16bde9cea0e0'
         and pin(final_dev)['sha256']=='920c9afa99a04c1307922464e39e7060cf0112652c1edb80bd9a1647c8c88ca5'
         and pin(dev_receipt)['sha256']=='f44a07c04bd4b66be70ce90fd83ad374524cc8b1dba434864a4586121f490aab',
         'bounded_development_controls_changed')
    corrected_history=pre/'history_accounting_recovery/INITIAL_FAILURE.json'
    recovery=document(corrected_history)
    need(recovery['passed'] is False and recovery['untouched_closed_candidate_processes']==102
         and recovery['candidate_process_exit']==0 and recovery['original_candidate_count']==24,
         'old_inherited_accounting_failure_changed')
    extra.extend(artifacts(recovery,reserved))
    extra.extend((initial,calibrated,directed,final_dev,dev_receipt,corrected_history,*sorted(product_dev.glob('*.py'))))
    extra.extend(artifacts(bound,reserved))
    for k in FIXTURE_REFS[1:]:
        extra.extend(artifacts(document(pre/'fixture'/k),reserved))
    for name in INDEPENDENT_PROOFS:
        proof=document(pre/name)
        need(proof['passed'] is True,'independent_qualification_rejected/'+name)
        extra.append(pre/name)
    cli=[pre/'packaged_cli/verified'/arm/'TOOLS.json' for arm in 'AB']
    need(cli[0].read_bytes()==cli[1].read_bytes(),'candidate_tools_directory_diff')
    extra.extend(cli)
    for arm,install in (('A',old),('B',new)):
        console=pre/'packaged_cli/verified'/arm/'RESULT.json'
        c=document(console)
        need(c['passed'] and c['source_sha256']==install['source_sha256'] and c['blender_runs']==c['model_calls']==0,
             'installed_cli_bootstrap_failed/'+arm)
        archived=pre/'disclosed_replay'/arm/'OBSERVED.json'
        obs=document(archived)
        need(obs['passed'] and obs['source_sha256']==install['source_sha256']
             and obs['actual_business_calls']==16 and obs['formal_Blender']==obs['model_calls']==0,
             'prior_task_controls_failed/'+arm)
        bootstrap=pre/'native_peer_bootstrap'/arm/'RESULT.json'
        need(document(bootstrap)['passed'],'bundled_Blender_python_preflight_failed/'+arm)
        extra.extend((console,bootstrap))
        extra.extend(archived.parent/name for name in ('OBSERVED.json','RESULT.json','REQUESTS.json','CAPTURE.json','CHILD_CLOSE.json'))
        replay=pre/'production_replay_qualification_final'/arm
        probe=pre/'real_entry_probe_final'/arm
        q=document(replay/'RESULT.json')
        p=document(probe/'RESULT.json')
        need(q['passed'] and p['passed'] and q['replay_only'] is True and q['blender_started'] is False
             and q['model']==0,'actual_production_preflight_failed/'+arm)
        extra.extend(replay/k for k in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','IMAGE_REOPEN.json'))
        extra.extend(probe/k for k in ('AT_APPOINTMENT.json','RESULT.json','WIRE_INDEX.json'))
    picks=list(dict.fromkeys(Path(p).resolve(strict=True) for p in extra))
    need(not any(p.is_relative_to(root/'review/admin') for p in picks),'do_not_read_reserved_review_inputs')
    pins=[pin(p) for p in picks]
    for bad in (b'{"passed":true',b'{"passed":false,"passed":true}',b'{"value":NaN}'):
        try:
            decode(bad)
        except ValueError:
            continue
        raise ValueError('invalid_gate_JSON_can_look_accepted')
    snapshot=preserve_sources(root,repo,pins)
    gate={'batch':BATCH,'stage':'baseline','baseline_installation':pin(a),'candidate_installation':pin(b),
          'limits':{'native_slots':2,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64},
          'asset_binding':pin(bind),'task_matrix':pin(pre/'fixture/REQUESTS.json'),'inputs':[*pins,snapshot]}
    rehearsal=save(pre/'REHEARSED_BASELINE.json',gate)
    need(document(rehearsal['path'])==gate,'prepublication_readback_changed')
    for item in gate['inputs']:
        verified(item)
    print(json.dumps(save(pre/'FROZEN_BASELINE.json',gate)),flush=True)


def candidate(root,repo):
    pre=root/'preflight'
    baseline_path=pre/'FROZEN_BASELINE.json'
    gate=document(baseline_path)
    need(gate['batch']==BATCH and gate['stage']=='baseline','wrong_frozen_baseline')
    for item in gate['inputs']:
        verified(item)
    slot=root/'slots/A'
    need(not (root/'slots/B').exists() and document(slot/'RESULT.json')['passed'],'native_A_failed_or_B_already_started')
    final=pre/'A_AUDIT.json'
    need(document(final)['passed'] is True,'native_baseline_audit_rejected')
    audit=pin(final)
    freeze=pin(baseline_path)
    extra=[pin(slot/name) for name in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','IMAGE_REOPEN.json','HOST_CLOSED.json')]
    gate.update(stage='candidate',baseline_freeze=freeze,baseline_audit=audit,
                inputs=[*gate['inputs'],freeze,audit,*extra])
    print(json.dumps(save(pre/'FROZEN_CANDIDATE.json',gate)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('evidence',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('baseline','candidate'))
    args=parser.parse_args()
    need(args.root.name==BATCH,'wrong_batch')
    {'baseline':baseline,'candidate':candidate}[args.phase](args.root,args.evidence)
