"""Freeze the exact installed C/D admission and the genuine first cold closure."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from admission import BATCH,PRIOR,PLAN,ADMISSION

RUNNERS=('real_mcp.py','owned_blender_peer.py','replay_peer.py','capture_contract.py','private_producer_trace.py',
         'verify_native_peer_bootstrap.py','bind_fixture.py')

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





def baseline(root):
    pre=root/'preflight'
    code=Path(__file__).resolve().parent
    plan=pre/'ADMIN_PLAN.md'
    signed=pre/'ADMIN_ADMISSION.json'
    need(pin(plan)['sha256']==PLAN and pin(signed)['sha256']==ADMISSION and document(signed)['plan_sha256']==PLAN,
         'bound_plan_changed')
    expected=document(signed)['base']
    custody=pre/'BASE_CUSTODY.json'
    old=document(custody)
    need(old['passed'] and old['old_history_reused']==194 and old['same_raw_PNG_different_frames']
         and old['new_base_dispatches']==old['new_native_slots']==old['new_models']==0
         and set(old['old_exact_source'])=={'h13','h14','r02','r04','v01','v02'},
         'original_disclosed_source_not_bound')
    need(not (root/'slots').exists() or not any((root/'slots').iterdir()),'native_before_freeze')
    a=root.parent/PRIOR/'preflight/INSTALL_CUSTODY.json'
    b=pre/'INSTALL_CUSTODY.json'
    c,d=map(document,(a,b))
    need(old['old_installation']==pin(a) and c['candidate_commit']==expected['commit']
         and c['source_sha256']==expected['source_sha256'] and c['wheel']['sha256']==expected['wheel_sha256']
         and c['passed'] and d['passed'],'wrong_isolated_reference_or_candidate')
    build=document(d['build']['path'])
    need(build['parent_commit']==c['candidate_commit'] and set(build['changed'])=={'human_eye_plugin/observation_focus.py','human_eye_plugin/live_spatial_mcp.py'}
         and build['builds']==build['installs']==1,'candidate_not_one_direct_narrow_build')
    inputs=[plan,signed,custody,a,b,*[code/x for x in RUNNERS],code/'admission.py',code/'freeze.py',code/'grade.py',
            code/'regression.py',code/'disclosed_replay.py',code/'build_candidate.py',code/'packaged_cli.py',code/'wire_check.py',code/'locator_oracle.py']
    for arm,inst in (('D',c),('E',d)):
        need(inst['runtime_sources']==len(inst['source_manifest'])==147,'wrong_installed_member_count')
        site=Path(inst['installation']['path']).resolve(strict=True)
        inputs.extend(verified(inst[k]) for k in ('wheel','build','blender','python'))
        for row in inst['source_manifest']:
            need(pin(site/row['path'])['sha256']==row['sha256'],'installed_source_drift/'+row['path'])
        replay=pre/'production_replay_qualification_verified'/arm
        probe=pre/'real_entry_probe_verified'/arm
        bootstrap=pre/'native_peer_bootstrap'/arm/'RESULT.json'
        q=document(replay/'RESULT.json')
        p=document(probe/'RESULT.json')
        need(q['passed'] and q['replay_only'] is True and q['blender_started'] is False and q['model']==0
             and p['passed'] and p['blender_started'] is False and p['model']==0 and document(bootstrap)['passed'],
             'actual_installed_owned_preflight_failed/'+arm)
        inputs.extend(replay/k for k in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','IMAGE_REOPEN.json'))
        inputs.extend(probe/k for k in ('AT_APPOINTMENT.json','RESULT.json','WIRE_INDEX.json'))
        inputs.append(bootstrap)
    binding=pre/'fixture/ASSET_BINDING.json'
    source=document(binding)

    admitted=document(signed)
    need(source['passed'] and source['asset']['sha256']==admitted['native_h13_h14_fixture']
         and source['ordinary_rail_asset']['sha256']==admitted['ordinary_rail'],'asset_or_original_rail_changed')
    reserved=root/'review/admin'
    required=('asset','ordinary_rail_asset','stock','requests','scopes','proof','authoring','plan','admission',
              'prior_formal_source','reuse')
    reuse=Path(source['reuse']['path'])
    exact=document(reuse)
    need(exact['passed'],'prior_native_source_reuse_missing')
    inputs.extend([binding,*[verified(source[k]) for k in required],
        *artifacts(exact,reserved),*artifacts(document(source['stock']['path']),reserved),
        *artifacts(document(source['requests']['path']),reserved)])
    history=pre/'history/RESULT.json'
    h=document(history)
    need(h['passed'] and h['new_processes']==h['prior_actual_processes_reused']==194
         and h['source']=={'D':c['source_sha256'],'E':d['source_sha256']},'bounded_scanline_candidate_history_failed')
    inputs.append(history)
    for tag,count in (('archived_E',9),('disclosed_E',12),('old_tasks_E',16)):
        folder=pre/'replays'/tag
        q=document(folder/'OBSERVED.json')
        need(q['passed'] and q['actual_call_count']==count and q['model_calls']==q['formal_Blender']==0
             and q['source_sha256']==d['source_sha256'],'actual_installed_replay_failed/'+tag)
        inputs.extend(folder/k for k in ('OBSERVED.json','RESULT.json','CHILD_CLOSE.json','CAPTURE.json','REQUESTS.json'))
    tools=[pre/'packaged_cli/verified'/x/'TOOLS.json' for x in 'DE']
    need(tools[0].read_bytes()==tools[1].read_bytes(),'actual_public_tool_catalog_changed')
    inputs.extend(tools)

    independent={'ARCHIVED_AUDIT.json':'e4d8e8b66303f9bafb6cb307b3aa0469c855e1521cc68aeb6db094b77827c9a3',
                 'QUALIFICATION_D_E.json':'78414ffdf84256ab1c4db0b780e03873a6c6b7b0765abefd5be62f73daec669c'}
    need(pin(code/'grade.py')['sha256']=='86793d82483d301a66aa70fbd375ab56833dc35bc0bb6b15b947a2e5b1cfb25a'
         and pin(code/'locator_oracle.py')['sha256']=='a34731321fff4b18b2022548dca535efeb53e932adb6cb142c51ce6f65151753',
         'independent_optical_source_changed')
    for name,digest in independent.items():
        proof=pre/name
        need(document(proof)['passed'] and pin(proof)['sha256']==digest,'independent_gate_failed/'+name)
        inputs.append(proof)
    dev=pre/'product_controls'
    inputs.extend(sorted(x for x in dev.glob('*.py')))
    inputs.extend(sorted(x for x in dev.glob('*.json')))
    controls={
        'DIRECTED_LOCATOR.json':'e7d984f68e6a067d137b89eda84e77363918caa3a6e8de28b77179406f4a38d0',
        'FINAL_DEVELOPMENT_RECEIPT.json':'5e8e28955e977a2d6d2efd87ae5fbff20cd89976985dafa2ce53099a72e08740',
        'disclosed_final/E/RESULT.json':'c27620a44cac8f82c7eadce1091a4f58802fe38f38c0371d8c7e2004a2c62949',
    }
    for name,sig in controls.items():
        checked=dev/name
        need(pin(checked)['sha256']==sig,'verified_production_locator_negatives_changed/'+name)
        inputs.append(checked)
    names=list(dict.fromkeys(f.resolve(strict=True) for f in inputs))
    need(not any(f.is_relative_to(reserved) for f in names),'reserved_scope')
    pins=[pin(f) for f in names]
    gate={'batch':BATCH,'stage':'baseline','baseline_installation':pin(a),'candidate_installation':pin(b),
          'asset_binding':pin(binding),'inputs':pins,
          'limits':{'owned_slots':2,'model_calls':0,'actual_rasters_per_request':2,'additional_local_points':64,
                    'derived_pictures_per_observation':1,'new_blind_cases':0}}
    draft=save(pre/'REHEARSED_BASELINE.json',gate)
    need(document(draft['path'])==gate,'gate_changed_readback')
    for row in pins:
        verified(row)
    print(json.dumps(save(pre/'FROZEN_BASELINE.json',gate)),flush=True)


def candidate(root):
    pre=root/'preflight'
    frozen=pre/'FROZEN_BASELINE.json'
    gate=document(frozen)
    need((gate['batch'],gate['stage'])==(BATCH,'baseline'),'wrong_first_gate')
    for item in gate['inputs']:
        verified(item)
    original=root/'slots/D'
    need(not (root/'slots/E').exists() and document(original/'RESULT.json')['passed'],
         'first_native_failed_or_E_already_started')
    score=pre/'NATIVE_D_AUDIT.json'
    need(document(score)['passed'],'actual_D_not_independently_verified')
    history=pin(frozen)
    audit=pin(score)
    parts=[pin(original/k) for k in ('RESULT.json','WIRE_INDEX.json','HOST_EXIT.json','HOST_CLOSED.json','IMAGE_REOPEN.json')]
    gate.update(stage='candidate',baseline_freeze=history,baseline_audit=audit,
                inputs=[*gate['inputs'],history,audit,*parts])
    print(json.dumps(save(pre/'FROZEN_CANDIDATE.json',gate)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('stage',choices=('baseline','candidate'))
    opts=parser.parse_args()
    need(opts.root.name==BATCH,'wrong_batch')
    {'baseline':baseline,'candidate':candidate}[opts.stage](opts.root)
