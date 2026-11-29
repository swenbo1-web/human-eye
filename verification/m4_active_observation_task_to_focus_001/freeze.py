"""Bind reviewed installed replays and then the successful native baseline pair."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-TASK-TO-FOCUS-001'
ASSETS=('rail','assembly')
REQUIRED={'bind_fixture.py','capture_contract.py','owned_blender_peer.py','private_producer_trace.py',
          'real_mcp.py','replay_peer.py','verify_native_peer_bootstrap.py','report.py','seal.py',
          'baseline_task_rejection.py','build_candidate.py','packaged_cli.py','regression.py','freeze.py','verify_task_schema.py'}
AGREED={'rail':'f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce',
        'assembly':'91129d2e82749162bd0c9f4b232be10bd74d422be53c73e248325c0894b14a85'}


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
    freeze_artifacts=['ADMIN_PLAN.md','ADMIN_ADMISSION.json','TASK_MATRIX.json']
    plan,pub=pre/'ADMIN_PLAN.md',pre/'TASK_MATRIX.json'
    admission=document(pre/'ADMIN_ADMISSION.json')
    need(admission['frozen_plan_sha256']==pin(plan)['sha256']
         and admission['public_tasks_sha256']==pin(pub)['sha256']
         and plan.read_bytes()==(root/'review/PLAN.md').read_bytes()
         and admission['assets_sha256']==AGREED,'signed_plan_or_request_bytes_changed')
    a=root.parent/'M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001/preflight/INSTALL_CUSTODY.json'
    b=pre/'INSTALL_CUSTODY.json'
    old,new=map(document,(a,b))
    need(old['passed'] and new['passed'] and old['candidate_commit']==admission['candidate_parent']
         and old['runtime_sources']==146 and new['runtime_sources']==147,'wrong_isolated_candidate_or_baseline')
    for install in (old,new):
        for name in ('wheel','build','blender','python'):
            verified(install[name])
        site=Path(install['installation']['path']).resolve(strict=True)
        need(len(install['source_manifest'])==install['runtime_sources'],'wrong_source_manifest_denominator')
        for src in install['source_manifest']:
            need(pin(site/src['path'])['sha256']==src['sha256'],'installed_source_changed/'+src['path'])
    new_build=document(new['build']['path'])
    need(new_build['parent_commit']==old['candidate_commit'] and new_build['builds']==new_build['installs']==1,
         'candidate_build_not_direct_or_single')
    rejected=pre/'base_task_rejection/RESULT.json'
    r=document(rejected)
    need(r['passed'] and r['actual_business_calls']==5 and r['host_connections']==r['host_commands']==r['models']==r['exit_code']==0,
         'five_actual_baseline_requests_not_rejected_before_host')
    schema_gate=pre/'TASK_SCHEMA_GATE.json'
    need(document(schema_gate)['passed'] is True,'installed_public_tool_schema_escapes_task_only_contract')
    history=pre/'history_paired/RESULT.json'
    h=document(history)
    need(h['passed'] and h['processes']==388 and h['Blender']==h['models']==0 and
         h['source']=={'A':old['source_sha256'],'B':new['source_sha256']},'wrong_old_aperture_regression')
    fixture=pre/'fixture'
    bind=fixture/'ASSET_BINDING.json'
    stock=fixture/'STOCK_CAPTURE_INDEX.json'
    refs=fixture/'REFERENCE_CONTROL_INDEX.json'
    bound=document(bind)
    need(set(bound['assets'])==set(ASSETS)
         and {key:item['asset']['sha256'] for key,item in bound['assets'].items()}==AGREED,'fixture_changed')
    scripts=sorted(folder.glob('*.py'))+[folder/'INSTALL_AND_USE.md']
    need(REQUIRED<={p.name for p in scripts},'actual_runner_sources_missing')
    extra=[*scripts,*(pre/path for path in freeze_artifacts),a,b,bind,stock,refs,rejected,history,schema_gate,
           pre/'history_baseline/RESULT.json',
           *(pre/'product_controls'/name for name in ('VERIFY_TASK_FOCUS.json','TASK_FOCUS_GEOMETRY.json',
              'PRODUCT_DEV_ACCOUNTING.json','natural_stdio_replay.py','make_natural_controls.py'))]
    extra.extend(artifacts(bound))
    extra.extend(artifacts(document(stock)))
    extra.extend(artifacts(document(refs)))
    for arm in 'AB':
        installed=old if arm=='A' else new
        console=pre/'packaged_cli/verified'/arm/'RESULT.json'
        c=document(console)
        need(c['passed'] and c['source_sha256']==installed['source_sha256'] and c['blender_runs']==c['model_calls']==0,
             'installed_cli_bootstrap_failed/'+arm)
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
    need(bool(receipts),'missing_independent_role_scoring_gate')
    for receipt in receipts:
        data=document(receipt)
        need(data['passed'] is True,'independent_preflight_rejected/'+receipt.name)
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

