"""Bind reviewed installed replays and then the successful native baseline pair."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-TASK-FOCUS-RECOVERY-001'
ASSETS=('original','dense')
REQUIRED={'bind_fixture.py','capture_contract.py','owned_blender_peer.py','private_producer_trace.py',
          'real_mcp.py','replay_peer.py','verify_native_peer_bootstrap.py','report.py','seal.py',
          'disclosed_replay.py','build_candidate.py','packaged_cli.py','regression.py','freeze.py',
          'build_fixture.py','exact_tessellation.py','grade.py','material_oracle.py'}
AGREED={'original':'f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce',
        'dense':'3e51f983338ae8d7decfe2440cacdaf9225c0e292fe5ba22e8c0b32aa46ace0f'}
LINKED_RECEIPTS={
    'GRADER_CALIBRATION_FINAL.json':'e4902121433c03d9c23b7abefd6e1c90515cf9e497556e89c138860c81a784d1',
    'ARCHIVED_INSTALLED_AB_AUDIT.json':'c52e0711465432e404e49f10af90090e0b6804908e7e43bce132fda30f899684',
    'GRADER_QUALIFICATION.json':'fd0948bfa829b38530309b9a78435ffabab31affe1b079b7bfdba783c30e3092',
}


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


def artifacts(value):
    if isinstance(value,dict):
        if set(value)=={'path','sha256','bytes'}:
            yield verified(value)
        else:
            for field in value.values():
                yield from artifacts(field)
    elif isinstance(value,list):
        for field in value:
            yield from artifacts(field)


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


def baseline(root,repo,receipts):
    pre=root/'preflight'
    folder=Path(__file__).resolve().parent
    need(not (root/'slots').exists() or not any((root/'slots').iterdir()),'native_before_freeze')
    plan,admission_file=pre/'ADMIN_PLAN.md',pre/'ADMIN_ADMISSION.json'
    admission=document(admission_file)
    pub=pre/'fixture/REQUESTS.json'
    need(admission['plan_sha256']==pin(plan)['sha256']
         and plan.read_bytes()==(root/'review/PLAN.md').read_bytes()
         and admission['original_assets']['rail']==AGREED['original'],
         'signed_plan_or_request_bytes_changed')
    a=root.parent/'M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001/preflight/INSTALL_CUSTODY.json'
    b=pre/'INSTALL_CUSTODY.json'
    old,new=map(document,(a,b))
    need(old['passed'] and new['passed'] and old['candidate_commit']==admission['product']['commit']
         and old['source_sha256']==admission['product']['source_sha256']
         and old['wheel']['sha256']==admission['product']['wheel_sha256']
         and old['runtime_sources']==new['runtime_sources']==admission['product']['runtime_files']==147,
         'wrong_isolated_candidate_or_baseline')
    old_dirs=[]
    for install in (old,new):
        for name in ('wheel','build','blender','python'):
            old_dirs.append(verified(install[name]))
        site=Path(install['installation']['path']).resolve(strict=True)
        need(len(install['source_manifest'])==install['runtime_sources'],'wrong_source_manifest_denominator')
        for src in install['source_manifest']:
            need(pin(site/src['path'])['sha256']==src['sha256'],'installed_source_changed/'+src['path'])
    build=document(new['build']['path'])
    need(build['parent_commit']==old['candidate_commit'] and build['builds']==build['installs']==1
         and build['changed']==['human_eye_plugin/task_focus.py'],'candidate_build_not_direct_or_single')
    history=pre/'history_paired/RESULT.json'
    h=document(history)
    need(h['passed'] and h['processes']==388 and h['Blender']==h['models']==0 and
         h['source']=={'A':old['source_sha256'],'B':new['source_sha256']},'wrong_old_aperture_regression')
    fixture=pre/'fixture'
    bind=fixture/'ASSET_BINDING.json'
    stock=fixture/'STOCK_CAPTURE_INDEX.json'
    refs=fixture/'REFERENCE_CONTROL_INDEX.json'
    bound=document(bind)
    need(bound['passed'] and bound['save_count']==bound['source_authoring_saves']==1 and bound['rasters']==0
         and set(bound['assets'])==set(ASSETS)
         and {key:item['asset']['sha256'] for key,item in bound['assets'].items()}==AGREED,'fixture_changed')
    reopened=fixture/'DENSE_REOPENED.json'
    need(pin(reopened)['sha256']=='111ff3ae965c2c095a4db9af461b1422e3a64c0a489ab44a129c8f095003fc83',
         'dense_reopened_source_not_fixed')
    scripts=sorted(folder.glob('*.py'))+[folder/'INSTALL_AND_USE.md']
    need(REQUIRED<={p.name for p in scripts},'actual_runner_sources_missing')
    extra=[*scripts,plan,admission_file,pub,a,b,*old_dirs,bind,stock,refs,reopened,history,
           pre/'history_baseline/RESULT.json',pre/'AUTHORING_REGISTERED.json',pre/'AUTHORING_CLOSED.json']
    control_path=pre/'product_controls'
    directed=control_path/'VERIFY_RECOVERY.json'
    exact=control_path/'EXACT_AREA_CONTROLS.json'
    work=control_path/'PRODUCT_DEV_ACCOUNTING.json'
    need(pin(directed)['sha256']=='c426d944e9bad83ed6c9b151ffe7d84017e01ae05dd0e9a56154aefacc00bdce'
         and pin(exact)['sha256']=='85fcf31ae82ba06831dd60446e2400356dbfafc51d8b27ceb80250b50ee0bf04'
         and pin(work)['sha256']=='79c2c473f06420adbb2390ca4d81c0fcc715bdbf40cb3b16318debbc9b08d1cb',
         'directed_controls_changed')
    extra.extend([directed,exact,work,*sorted(control_path.glob('*.py'))])
    disclosed=pre/'disclosed_inputs_snapshot'
    assert document(disclosed/'INDEX.json')==admission['disclosed_cases']
    extra.append(disclosed/'INDEX.json')
    for row in admission['disclosed_cases'].values():
        item=disclosed/row['file']
        need(pin(item)['sha256']==row['sha256'],'disclosed_snapshot_drift')
        extra.append(item)
    extra.extend(artifacts(bound))
    extra.extend(artifacts(document(stock)))
    extra.extend(artifacts(document(refs)))
    cli=[pre/'packaged_cli/verified'/arm/'TOOLS.json' for arm in 'AB']
    need(cli[0].read_bytes()==cli[1].read_bytes(),'candidate_tools_directory_diff')
    extra.extend(cli)
    for arm in 'AB':
        installed=old if arm=='A' else new
        console=pre/'packaged_cli/verified'/arm/'RESULT.json'
        c=document(console)
        need(c['passed'] and c['source_sha256']==installed['source_sha256'] and c['blender_runs']==c['model_calls']==0,
             'installed_cli_bootstrap_failed/'+arm)
        archive=pre/'disclosed_replay'/arm/'OBSERVED.json'
        observed=document(archive)
        need(observed['passed'] and observed['actual_business_calls']==11
             and observed['model_calls']==observed['formal_Blender']==0
             and observed['source_sha256']==installed['source_sha256'],
             'archived_official_tasks_not_recovered/'+arm)
        extra.extend(archive.parent/name for name in ('OBSERVED.json','RESULT.json','REQUESTS.json','CAPTURE.json','CHILD_CLOSE.json'))
        bootstrap=pre/'native_peer_bootstrap'/arm/'RESULT.json'
        need(document(bootstrap)['passed'],'bundled_Blender_python_preflight_failed/'+arm)
        extra.extend((console,bootstrap))
        for name in ASSETS:
            slot=f'{name}_{arm}'
            replay=pre/'production_replay_qualification'/slot
            probe=pre/'real_entry_probe'/slot
            q=document(replay/'RESULT.json')
            p=document(probe/'RESULT.json')
            need(q['passed'] and p['passed'] and q['replay_only'] is True and q['blender_started'] is False
                 and q['model']==0 and q['scope']==name and q['immutable_original_fixture']['sha256']==AGREED[name],
                 'actual_production_preflight_failed/'+slot)
            extra.extend(replay/k for k in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','IMAGE_REOPEN.json'))
            extra.extend(probe/k for k in ('AT_APPOINTMENT.json','RESULT.json','WIRE_INDEX.json'))
    need({p.name:pin(p)['sha256'] for p in receipts}==LINKED_RECEIPTS, 'missing_independent_scoring_gate')
    for receipt in receipts:
        data=document(receipt)
        need(data['passed'] is True and verified(data['audit_script'])==folder/'grade.py'
             and verified(data['material_oracle'])==folder/'material_oracle.py',
             'independent_preflight_rejected/'+receipt.name)
        extra.append(receipt)
    picks=list(dict.fromkeys(Path(p).resolve(strict=True) for p in extra))
    held=root/'review/admin'
    need(not any(p.is_relative_to(held) for p in picks),'do_not_read_reserved_review_inputs')
    pins=[pin(p) for p in picks]
    for bad in (b'{"passed":true',b'{"passed":false,"passed":true}',b'{"value":NaN}'):
        try:
            decode(bad)
        except ValueError:
            continue
        raise ValueError('invalid_gate_JSON_can_look_accepted')
    snapshot=preserve_sources(root,repo,pins)
    gate={'batch':BATCH,'stage':'baseline','baseline_installation':pin(a),'candidate_installation':pin(b),
          'limits':{'native_slots':4,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64},
          'asset_binding':pin(bind),'task_matrix':pin(pub),'inputs':[*pins,snapshot]}
    rehearsal=save(pre/'REHEARSED_BASELINE.json',gate)
    need(document(rehearsal['path'])==gate,'prepublication_readback_changed')
    for row in gate['inputs']:
        verified(row)
    result=save(pre/'FROZEN_BASELINE.json',gate)
    print(json.dumps(result),flush=True)


def candidate(root,repo,receipts):
    pre=root/'preflight'
    a_file=pre/'FROZEN_BASELINE.json'
    reg=pin(a_file)
    gate=document(a_file)
    need(gate['batch']==BATCH and gate['stage']=='baseline','wrong_frozen_baseline')
    for item in gate['inputs']:
        verified(item)
    need(len(receipts)==2 and len(set(receipts))==2,'need_one_native_A_audit_per_asset')
    audited={key:pre/f'A_{key.upper()}_AUDIT.json' for key in ASSETS}
    need(set(audited.values())==set(receipts),'wrong_two_native_audit_paths')
    for item in audited.values():
        need(document(item)['passed'] is True,'native_baseline_audit_rejected/'+item.name)
    extra=[]
    for key in ASSETS:
        src=root/'slots'/f'{key}_A'
        need(not (root/'slots'/f'{key}_B').exists(),'B_already_started')
        need(document(src/'RESULT.json')['passed'] is True,'native_A_runner_failed/'+key)
        for name in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','IMAGE_REOPEN.json','HOST_CLOSED.json'):
            extra.append(pin(src/name))
    for receipt in receipts:
        extra.append(pin(receipt))
    gate.update(stage='candidate',baseline_freeze=reg,baseline_audits={k:pin(v) for k,v in audited.items()},
                inputs=[*gate['inputs'],reg,*extra])
    print(json.dumps(save(pre/'FROZEN_CANDIDATE.json',gate)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('evidence',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('baseline','candidate'))
    parser.add_argument('receipts',nargs='+',type=lambda p:Path(p).resolve(strict=True))
    args=parser.parse_args()
    need(args.root.name==BATCH,'wrong_batch')
    {'baseline':baseline,'candidate':candidate}[args.phase](args.root,args.evidence,args.receipts)

