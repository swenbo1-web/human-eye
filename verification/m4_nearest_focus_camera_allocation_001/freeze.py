"""Bind the shared fixture and both verified installs before the native A/B pair."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

BATCH = 'M4-NEAREST-FOCUS-CAMERA-ALLOCATION-001'
PREVIOUS = 'M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001'
ADMIN = '08b7af51c7a061562917854777aaf5976016d36b8d964b633a3c24edb9625d18'
BASELINE = '37185a2e273e104dbfc5e245d2a327bcd69f50dc'
BASELINE_INSTALL = '95d9ebe7df84329af7ecad12a8f7988b3e798d3d11e49dce84d9d13d4beff7ca'
LIMITS = {'actual_rasters_per_request':2, 'minimum_target_pixels':16, 'formal_Blender':2,
          'model_calls':0, 'additional_points':64, 'batch_points':8}
FIXTURE = {'blend':'main.blend', 'asset_binding':'ASSET_BINDING.json', 'truth':'TRUTH.json',
           'requests':'REQUESTS.json', 'source':'CURRENT_SOURCE.json'}


def pin(path):
    path = Path(path).resolve(strict=True)
    data = path.read_bytes()
    return {'path':str(path),'bytes':len(data),'sha256':sha256(data).hexdigest()}


def read(path):
    return json.loads(Path(path).read_bytes())


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def verify(record):
    require(pin(record['path']) == record, 'frozen_input_changed/'+Path(record['path']).name)
    return record


def install(path):
    value = read(path)
    for key in ('python','blender','wheel','build'):
        verify(value[key])
    site = Path(value['installation']['path']).resolve(strict=True)
    runtime = value['source_manifest']
    require(value['passed'] and value['runtime_sources'] == len(runtime) == 146, 'expected_installed_146_sources')
    for item in runtime:
        require(pin(site/item['path'])['sha256'] == item['sha256'], 'runtime_source_changed/'+item['path'])
    return value


def write(path, value):
    with path.open('x', encoding='utf8', newline='\n') as stream:
        json.dump(value, stream, sort_keys=True, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(pin(path)))


def accepted(path, message):
    require(read(path)['passed'] is True, message)
    return pin(path)


def baseline(root, paths):
    before = root/'preflight'
    require(not (root/'slots'/'A').exists() and not (root/'slots'/'B').exists(), 'formal_slot_exists')
    base = root.parent/PREVIOUS/'preflight/INSTALL_CUSTODY.json'
    new = before/'INSTALL_CUSTODY.json'
    a, b = (install(path) for path in (base, new))
    require(pin(base)['sha256']==BASELINE_INSTALL and a['candidate_commit']==BASELINE
            and read(b['build']['path'])['parent_commit']==BASELINE, 'wrong_installed_lineage')
    fixture = {key:pin(before/'fixture'/name) for key,name in FIXTURE.items()}
    binding = read(fixture['asset_binding']['path'])
    require(binding['reopened_source_exact'] and binding['save_count']==1 and binding['rasters']==0,
            'fixture_must_be_reopened_verified_from_single_save')
    for key in ('source','truth','requests','blend'):
        bound = binding['asset' if key=='blend' else key]
        ref = fixture[key]
        require(Path(bound['path']).resolve()==Path(ref['path'])
                and all(bound[k]==ref[k] for k in ('sha256','bytes')), 'fixture_unbound/'+key)
    require(read(fixture['truth']['path'])['asset_sha256']==fixture['blend']['sha256'], 'fixture_truth_unbound')
    qualification = accepted(paths[0], 'no_actual_public_software_qualification')
    candidate_qualification = accepted(paths[1], 'no_comparable_candidate_software_qualification')
    for q, active in ((qualification,'A'),(candidate_qualification,'AB')):
        summary = read(q['path'])
        require(set(summary['arms'])==set(active) and summary['offline_actual_rasters']==13*len(active)
                and summary['formal_Blender']==summary['models']==0, 'wrong_software_comparison_denominator')
        require(verify(summary['audit_script']), 'wrong_software_scoring_source')
    entry_a = accepted(paths[2], 'A_actual_entry_not_prefighted')
    entry_b = accepted(paths[3], 'B_actual_entry_not_prefighted')
    regression = accepted(paths[4], 'history_not_bound_to_actual_base')
    controls = read(regression['path'])
    require(len(controls['cases'])==48 and controls['processes']==96 and controls['Blender']==controls['models']==0
            and controls['arms']=={'A':a['source_sha256'],'B':b['source_sha256']}, 'history_regression_scope_mismatch')
    inputs = [qualification,candidate_qualification,entry_a,entry_b,regression,
              *(pin(path) for path in (Path(__file__), before/'ADMIN_PLAN.md', *paths[5:]))]
    require(len({item['path'] for item in inputs})==len(inputs), 'duplicate_frozen_input')
    write(before/'FROZEN_BASELINE.json', {'batch':BATCH,'stage':'baseline','limits':LIMITS,
          'fixture':fixture,'baseline_installation':pin(base),'candidate_installation':pin(new),
          'software_qualification':qualification,'candidate_qualification':candidate_qualification,
          'baseline_entry':entry_a,'candidate_entry':entry_b,
          'regression':regression,'inputs':inputs})


def candidate(root, paths):
    before = root/'preflight'
    initial = pin(before/'FROZEN_BASELINE.json')
    frozen = read(initial['path'])
    require(frozen['batch']==BATCH and frozen['stage']=='baseline' and frozen['limits']==LIMITS
            and (root/'slots'/'A').is_dir() and not (root/'slots'/'B').exists(), 'expected_one_closed_A_only')
    for item in [*frozen['fixture'].values(), *frozen['inputs'],frozen['baseline_installation'],
                 frozen['candidate_installation']]:
        verify(item)
    baseline_audit = accepted(paths[0], 'invalid_or_unclosed_native_baseline')
    write(before/'FROZEN_CANDIDATE.json', {**frozen,'stage':'candidate','baseline_freeze':initial,
          'baseline_audit':baseline_audit,'software_qualification':frozen['candidate_qualification'],'inputs':[*frozen['inputs'],baseline_audit,*(pin(p) for p in paths[1:])]})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('phase',choices=('baseline','candidate'))
    parser.add_argument('inputs',nargs='+',type=Path)
    args = parser.parse_args()
    require(args.root.name==BATCH and pin(args.root/'preflight/ADMIN_PLAN.md')['sha256']==ADMIN,'wrong_admin_plan')
    (baseline if args.phase=='baseline' else candidate)(args.root,args.inputs)
