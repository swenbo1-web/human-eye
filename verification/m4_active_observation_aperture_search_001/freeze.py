"""Serialize and rehearse the actual frozen admission before either native slot."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH='M4-ACTIVE-OBSERVATION-APERTURE-SEARCH-001'
PREVIOUS='M4-ACTIVE-OBSERVATION-TESSELLATED-OCCLUSION-001'
FAILED_BASELINE='M4-NEAREST-FOCUS-TASK-GEOMETRY-001'
TRUNCATION_SOURCE='M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001'
ADMIN='53bfc6c7a46e7e86b8d6580b740f5485126b3b7f76074b3e8d7d45549c95bec6'
BASELINE='9b53cf1366cbb1eb9466b7598569ded7597f74f1'
BASELINE_INSTALL='84a471e8af7a3887cb026beac4619403107bba6bd3c7006472c7bc86b48d7462'
KNOWN_BAD={
    'GRADER_CALIBRATION_FINAL.json':'3bfaf956b2fc98aab0457cc1269c0a31a3f3e05b3e6c24dfad0432061e6e8d17',
    'A_BASELINE_AUDIT.json':'0e9f1610a8460227c3c5f6a8a14e93d65226578c7fd344678fcf3fddb2aaf5a7',
}
LIMITS={'actual_rasters_per_request':2,'minimum_target_pixels':16,'formal_Blender':2,'model_calls':0,
        'additional_points':64,'batch_points':8}
FIXTURE={'blend':'main.blend','asset_binding':'ASSET_BINDING.json','truth':'TRUTH.json',
         'requests':'REQUESTS.json','source':'CURRENT_SOURCE.json'}
DIRECTED_REPLAY_RASTERS=6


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
    archived=(root.parent/PREVIOUS/'preflight/fixture/main.blend')
    require(asset['reopened_source_exact'] and asset['rasters']==0
            and pin(archived)['sha256']==fixture['blend']['sha256']
            =='6fc3e9af6f172c266897384888760123cbce60f02bc3cbc0c3e70e50cf642958',
            'native_aperture_fixture_not_exact_original_blend')
    for f in ('blend','source','truth'):
        row=fixture[f]
        registered=asset['asset' if f=='blend' else f]
        require(Path(registered['path']).resolve()==Path(row['path']) and
                all(registered[k]==row[k] for k in ('bytes','sha256')),'fixture_pin_mismatch/'+f)
    require(read(fixture['truth']['path'])['asset_sha256']==fixture['blend']['sha256'],'unbound_current_geometry')
    topology_path=before/'fixture/PAIR_GEOMETRY.json'
    topology=pin(topology_path)
    registered=asset['pair']
    require(Path(registered['path']).resolve()==Path(topology['path'])
            and all(registered[k]==topology[k] for k in ('sha256','bytes')),
            'actual_topology_evidence_not_bound')
    topology_data=read(topology_path)
    require(bool(topology_data), 'current_topology_pair_evidence_missing')
    rail=verify(asset['ordinary_rail_asset'])
    require(rail['sha256']=='f5469ae84503fdad436f2d6dd86efaa6666f1af1fb80ef9b38af15cbc1ece8ce',
            'normal_user_path_not_on_the_original_rail')
    console=[]
    for arm, installation in zip('AB',(a,b),strict=True):
        p=before/'packaged_cli/verified'/arm/'RESULT.json'
        cli=read(p)
        require(cli['passed'] and cli['arm']==arm and cli['source_sha256']==installation['source_sha256']
                and cli['wheel_sha256']==installation['wheel']['sha256']
                and cli['blender_runs']==cli['scene_calls']==cli['model_calls']==0,
                'ordinary_console_entry_did_not_use_the_current_installed_wheel')
        console.append(pin(p))
    calibration=accepted(before/'GRADER_CALIBRATION_FINAL_final02.json','canonical_calibration_invalid')
    ack=accepted(before/'GRADER_ACK_CONTROLS_final02.json','grader_full_json_ack_controls_invalid')
    full=read(ack['path'])
    require(full['actual_software_cli_rasters']==16 and full['models']==full['formal_Blender']==0,
            'actual_production_replay_must_include_two_ordinary_and_six_directed_rasters_per_arm')
    qual_a=accepted(paths[0],'invalid_software_A')
    qual_b=accepted(paths[1],'invalid_software_AB')
    per_arm=read(qual_a['path'])['offline_actual_rasters']
    require(type(per_arm) is int and per_arm==DIRECTED_REPLAY_RASTERS,'wrong_current_software_raster_scope')
    for q,arms in ((qual_a,'A'),(qual_b,'AB')):
        data=read(q['path'])
        require(set(data['arms'])==set(arms) and data['offline_actual_rasters']==DIRECTED_REPLAY_RASTERS*len(arms)
                and data['models']==data['formal_Blender']==0,'wrong_current_software_raster_inventory')
        verify(data['audit_script'])
    entry_a=accepted(paths[2],'A_actual_entry_not_prefighted')
    entry_b=accepted(paths[3],'B_actual_entry_not_prefighted')
    history=accepted(paths[4],'wrong_historical_installed_case_readiness')
    r=read(history['path'])
    sets={'historical_107':(107,83),'independent_63':(63,44),'density_5':(5,5),
          'prior_holdout_8':(8,6),'surface_4':(4,4),'revealed_4':(4,2),'native_source_3':(3,0)}
    require(r['processes']==388 and r['Blender']==r['models']==0
            and r['source']=={'A':a['source_sha256'],'B':b['source_sha256']}
            and all(len(r['suites'][key])==expected
                    and r['denominators'][key]['statuses']['A'].get('complete',0)==success
                    for key,(expected,success) in sets.items())
            and r['denominators']['revealed_4']['recovered']==['w01']
            and r['denominators']['native_source_3']['recovered']==['hole_open'],
            'invalid_paired_aperture_regression')
    repro=accepted(before/'known_aperture_failure/RESULT.json','both_original_aperture_failures_not_reproduced')
    failure=read(repro['path'])
    require(failure['processes']==7 and failure['Blender']==failure['models']==0
            and failure['cases']['w01']['A_work']['cross_plane']['state']=='face_limit'
            and failure['cases']['hole_open']['A_work']['cross_plane']['state']=='cell_check_limit'
            and all(failure['cases'][key]['A']['pixels']==0 for key in ('w01','hole_open','w03','hole_filled','closed_self'))
            and failure['cases']['w02']['A']['pixels']==6435 and failure['cases']['w04']['A']['pixels']==4095,
            'replayed_true_shared_geometry_and_known_aperture_stops_not_equal')
    inputs=[qual_a,qual_b,entry_a,entry_b,history,calibration,ack,repro,*console,
            *(pin(p) for p in (Path(__file__),before/'ADMIN_PLAN.md',before/'ADMIN_ADMISSION.json',root/'review/PLAN.md',*paths[5:]))]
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
