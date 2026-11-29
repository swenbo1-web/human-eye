"""Serialize and rehearse the actual frozen admission before either native slot."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
PREVIOUS='M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
FAILED_BASELINE='M4-NEAREST-FOCUS-TASK-GEOMETRY-001'
TRUNCATION_SOURCE='M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001'
ADMIN='86718c41db7e56d2be9f1789e902ea30cf2c05a503c18cea42056707282b642d'
BASELINE='69adacd94721bb4bfcb58c6ae593bb329dc3da7b'
BASELINE_INSTALL='3c72742e7acebe210247740473c29826aeb590500fb389195e075844082cebfb'
KNOWN_BAD={
    'GRADER_CALIBRATION_FINAL.json':'3bfaf956b2fc98aab0457cc1269c0a31a3f3e05b3e6c24dfad0432061e6e8d17',
    'A_BASELINE_AUDIT.json':'0e9f1610a8460227c3c5f6a8a14e93d65226578c7fd344678fcf3fddb2aaf5a7',
}
LIMITS={'actual_rasters_per_request':2,'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0,
        'additional_points':64,'batch_points':8}
FIXTURE={'blend':'main.blend','asset_binding':'ASSET_BINDING.json','truth':'TRUTH.json',
         'requests':'REQUESTS.json','source':'CURRENT_SOURCE.json'}
RASTERS=15


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def object_fields(pairs):
    value={}
    for key,item in pairs:
        require(key not in value, 'duplicate_JSON_member/'+key)
        value[key]=item
    return value


def invalid_constant(value):
    raise ValueError('nonfinite_JSON_constant/'+value)


def decode(blob):
    out=json.loads(blob,object_pairs_hook=object_fields,parse_constant=invalid_constant)
    require(isinstance(out,(dict,list)),'receipt_is_not_a_complete_JSON_collection')
    return out


def read(path):
    return decode(Path(path).read_bytes())


def pin(path, *, parse=True):
    path=Path(path).resolve(strict=True)
    data=path.read_bytes()
    if parse and path.suffix.lower()=='.json':
        decode(data)
    return {'path':str(path),'bytes':len(data),'sha256':sha256(data).hexdigest()}


def verify(record):
    require(pin(record['path'])==record,'frozen_input_changed/'+Path(record['path']).name)
    return record


def write(path, value):
    raw=(json.dumps(value,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    require(decode(raw)==value,'actual_freeze_encoder_roundtrip_failed')
    with Path(path).open('xb') as stream:
        stream.write(raw)
    published=Path(path).read_bytes()
    require(published==raw and decode(published)==value,'frozen_file_full_readback_failed')
    receipt=pin(path)
    print(json.dumps(receipt))
    return receipt


def installed(path):
    doc=read(path)
    for f in ('python','blender','wheel','build'):
        verify(doc[f])
    directory=Path(doc['installation']['path']).resolve(strict=True)
    records=doc['source_manifest']
    require(doc['passed'] and doc['runtime_sources']==len(records)==146,'wrong_runtime_installation')
    for item in records:
        require(pin(directory/item['path'])['sha256']==item['sha256'],'wrong_runtime_source/'+item['path'])
    return doc


def accepted(path, problem):
    doc=read(path)
    require(type(doc) is dict and doc.get('passed') is True,problem)
    return pin(path)


def baseline_record(root, paths):
    before=root/'preflight'
    require(not any((root/'slots'/a).exists() for a in 'AB'),'formal_slot_already_started')
    a_path=root.parent/PREVIOUS/'preflight/INSTALL_CUSTODY.json'
    b_path=before/'INSTALL_CUSTODY.json'
    a,b=(installed(p) for p in (a_path,b_path))
    require(pin(a_path)['sha256']==BASELINE_INSTALL and a['candidate_commit']==BASELINE
            and read(b['build']['path'])['parent_commit']==BASELINE,'candidate_installation_has_wrong_lineage')
    fixture={k:pin(before/'fixture'/name) for k,name in FIXTURE.items()}
    asset=read(fixture['asset_binding']['path'])
    require(asset['reopened_source_exact'] and asset['save_count']==1 and asset['rasters']==0,
            'actual_fixture_not_independently_reopened')
    for f in ('blend','source','truth','requests'):
        row=fixture[f]
        registered=asset['asset' if f=='blend' else f]
        require(Path(registered['path']).resolve()==Path(row['path']) and
                all(registered[k]==row[k] for k in ('bytes','sha256')),'fixture_pin_mismatch/'+f)
    require(read(fixture['truth']['path'])['asset_sha256']==fixture['blend']['sha256'],'unbound_current_geometry')
    topology_path=before/'fixture/PAIR_GEOMETRY.json'
    topology=pin(topology_path)
    registered=asset['pair_geometry']
    require(Path(registered['path']).resolve()==Path(topology['path'])
            and all(registered[k]==topology[k] for k in ('sha256','bytes')),
            'actual_topology_evidence_not_bound')
    pairs=read(topology_path)['pairs']
    require(set(pairs)=={'d01_d02','d03_d04','d05_d06'}
            and all(row['same_world_triangle_corner_sequence'] and row['display_roles_exactly_equal']
                    and row['changed_mesh_count']==1 for row in pairs.values()), 'topology_pair_world_or_display_drift')
    calibration=accepted(before/'GRADER_CALIBRATION_FINAL.json','canonical_calibration_invalid')
    ack=accepted(before/'GRADER_ACK_CONTROLS.json','grader_full_json_ack_controls_invalid')
    qual_a=accepted(paths[0],'invalid_software_A')
    qual_b=accepted(paths[1],'invalid_software_AB')
    for q,arms in ((qual_a,'A'),(qual_b,'AB')):
        data=read(q['path'])
        require(set(data['arms'])==set(arms) and data['offline_actual_rasters']==RASTERS*len(arms)
                and data['models']==data['formal_Blender']==0,'wrong_current_software_raster_inventory')
        verify(data['audit_script'])
    entry_a=accepted(paths[2],'A_actual_entry_not_prefighted')
    entry_b=accepted(paths[3],'B_actual_entry_not_prefighted')
    history=accepted(paths[4],'wrong_historical_78_plus_two_case_readiness')
    r=read(history['path'])
    require(len(r['cases'])==98 and r['processes']==196 and r['Blender']==r['models']==0
            and r['arms']=={'A':a['source_sha256'],'B':b['source_sha256']}
            and r['weld_recovered'] and r['historical_78_successes_retained']==62,'invalid_history_comparison')
    repro=accepted(before/'known_weld_failure/RESULT.json','welded_original_failure_not_reproduced')
    failure=read(repro['path'])
    require(failure['processes']==6 and [failure['cases'][d]['pixels'] for d in ('d01','d02','d03','d04','d05','d06')]==[14648,0,6662,0,0,0], 'original_seam_weld_failure_mismatch')
    inputs=[qual_a,qual_b,entry_a,entry_b,history,calibration,ack,repro,
            *(pin(p) for p in (Path(__file__),before/'ADMIN_PLAN.md',root/'review/PLAN.md',*paths[5:]))]
    require(len({f['path'] for f in inputs})==len(inputs),'frozen_input_duplicate')
    return {'batch':BATCH,'stage':'baseline','limits':LIMITS,'fixture':fixture,
            'baseline_installation':pin(a_path),'candidate_installation':pin(b_path),
            'software_qualification':qual_a,'candidate_qualification':qual_b,'baseline_entry':entry_a,
            'candidate_entry':entry_b,'regression':history,'inputs':inputs}


def exercise(root, paths):
    before=root/'preflight'
    prior=root.parent/FAILED_BASELINE/'preflight'
    report=baseline_record(root,paths)
    shadow=write(before/'REHEARSED_BASELINE.json',report)
    malformed=root.parent/TRUNCATION_SOURCE/'preflight/GRADER_CALIBRATION_FINAL.json'
    rejected=prior/'A_BASELINE_AUDIT.json'
    known={p.name:pin(p,parse=False) for p in (malformed,rejected)}
    require(all(row['sha256']==KNOWN_BAD[name] for name,row in known.items()),'prior_bad_ack_identity_changed')
    try:
        baseline_record(root,[*paths,malformed])
    except json.JSONDecodeError as failure:
        require(failure.pos==3781,'wrong_previous_truncation_failure')
        truncated_error=f'{type(failure).__name__}: {failure}'
    else:
        raise ValueError('truncated_full_JSON_was_accepted')
    altered=list(paths)
    altered[2]=rejected
    try:
        baseline_record(root,altered)
    except ValueError as failure:
        require(str(failure)=='A_actual_entry_not_prefighted','wrong_failed_ack_rejection')
        failed_ack=str(failure)
    else:
        raise ValueError('failed_previous_ack_was_accepted')
    require(not (before/'FROZEN_BASELINE.json').exists(),'rehearsal_created_formal_freeze')
    write(before/'FREEZE_ADMISSION_PREFLIGHT.json',{'passed':True,'roundtrip':shadow,'actual_serializer':pin(__file__),
          'actual_accepted_input_count':len(report['inputs']),'bad_receipts':known,
          'truncated_rejection':truncated_error,'negative_ack_rejection':failed_ack,'formal_Blender':0,'model_calls':0})


def baseline(root,paths):
    before=root/'preflight'
    data=baseline_record(root,paths)
    accepted_rehearsal=accepted(before/'FREEZE_ADMISSION_PREFLIGHT.json','actual_full_freeze_not_rehearsed')
    cert=read(accepted_rehearsal['path'])
    require(cert['actual_serializer']==pin(__file__) and verify(cert['roundtrip'])
            and read(cert['roundtrip']['path'])==data,'actual_good_ack_changed_after_rehearsal')
    data['inputs'].extend((accepted_rehearsal,cert['roundtrip']))
    write(before/'FROZEN_BASELINE.json',data)


def candidate(root,paths):
    before=root/'preflight'
    original=pin(before/'FROZEN_BASELINE.json')
    previous=read(original['path'])
    require(previous['batch']==BATCH and previous['stage']=='baseline' and previous['limits']==LIMITS
            and (root/'slots/A').is_dir() and not (root/'slots/B').is_dir(),'expected_only_registered_A')
    for item in [*previous['inputs'],*previous['fixture'].values(),previous['baseline_installation'],
                 previous['candidate_installation']]:
        verify(item)
    a=accepted(paths[0],'native_A_did_not_close_with_valid_actual_independent_grade')
    data=read(a['path'])
    require(data['arm']=='A' and data['model_calls']==0 and data['formal_Blender']==1,'wrong_closed_baseline_scope')
    write(before/'FROZEN_CANDIDATE.json',{**previous,'stage':'candidate','baseline_freeze':original,
          'baseline_audit':a,'software_qualification':previous['candidate_qualification'],
          'inputs':[*previous['inputs'],a,*(pin(p) for p in paths[1:])]})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('rehearse','baseline','candidate'))
    parser.add_argument('inputs',nargs='+',type=Path)
    options=parser.parse_args()
    root=options.root
    require(root.name==BATCH and pin(root/'review/PLAN.md')['sha256']==pin(root/'preflight/ADMIN_PLAN.md')['sha256']==ADMIN,
            'wrong_original_signed_plan')
    {'rehearse':exercise,'baseline':baseline,'candidate':candidate}[options.phase](root,options.inputs)
