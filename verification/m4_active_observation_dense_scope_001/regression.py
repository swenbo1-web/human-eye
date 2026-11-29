"""Recheck the disclosed 107 and 63 sets plus five density controls on the two installed wheels."""
import argparse
from hashlib import file_digest,sha256
from importlib.util import module_from_spec,spec_from_file_location
import inspect
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-DENSE-SCOPE-001'
PREVIOUS='M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'
EARLIER='M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
RUNNER='2a305e98b80744274244affa8e6b595f6a4961b3e4228bf4e66cb1c24584a0ea'
SOURCE_FINGERPRINT='19d6570a36d9241b0598e61c306ae83b8740ca94363813f299b5edbb3056d6ce'
OLD={'original':('ORIGINAL_RUNTIME','RAW_INDEX','3d29bd3f427f71a8a2ba230547ab010bf266d9554918ce5ed67bf7ba94bf9171',
                '62dd0fadba1ea4feeb066d10d50a0d5ee6fa2868c39eda9b17cc6175e8297643'),
     'independent':('INDEPENDENT_RUNTIME','INDEPENDENT_INDEX','a7a3d5bc54bbb8e92de7fd952857f0a0cb148b71a997bdac599c511a361ed61a',
                '9acc8a236d58c9e2b65014de4b5c671464cb9eeff0b1780ee6f29c30101c13ca')}
DENSITY=('coarse','boundary512','boundary513','dense','hidden_dense')
RECOVER=('boundary513','dense')
GAPS={'historical_107':('s03','s15','t08'),'independent_63':('h05','h09','h13')}


def sha(raw):
    return sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=(json.dumps(value,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    with path.open('xb') as f:
        f.write(raw)
    assert path.read_bytes()==raw and read(path)==value


def inspect_probe_rows(prod):
    original=prod.get('focus_occluder_edge',{})
    work=prod['work']
    by_stage={k:original.get(k,{}) for k in ('patch_fallback','continuation','cross_plane')}
    stages=[original,*by_stage.values()]
    counts=[sum(len(row['samples']) for row in s.get('candidates',{}).values()) for s in stages]
    assert sum(counts)==work.get('focus_occluder_edge_probe_samples',0)
    assert work.get('focus_localized_probe_samples',0)+sum(counts)<=64
    for (name,stage),count in zip(by_stage.items(),counts[1:],strict=True):
        field='patch' if name=='patch_fallback' else name
        assert count==work.get('focus_occluder_'+field+'_probe_samples',0)
        if stage:
            assert stage['edge_local_samples']==count and stage['previous_local_samples']+count<=64
            for tested in stage.get('candidates',{}).values():
                assert tested['hits']==sum(x['target_hit'] for x in tested['samples'])


def worker_for(root):
    historic=root.parent/EARLIER/'postflight/frozen_sources/verification/m4_nearest_focus_occluder_edge_view_001/regression.py'
    assert sha(historic.read_bytes())==RUNNER
    spec=spec_from_file_location('actual_public_runner',historic)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    source=inspect.getsource(module.run_case)
    substitutions={
        "target = sample['selected_surface_pixels']":"target = sample['selected_surface_pixels'] if sample is not None else None",
        "(state == 'complete') == (target >= 16)":"(state == 'complete') == (target is not None and target >= 16)",
        "assert old is None or same_first_scene, 'proposal_change_altered_the_real_full_scene_first_raster'":
            "assert old is None or same_first_scene or not (constructed or old_frames), 'proposal_change_altered_the_real_full_scene_first_raster'",
        "assert sum(len(q['samples']) for q in edge.get('candidates', {}).values()) == edge_samples":"inspect_probe_rows(producer)"
    }
    for old,new in substitutions.items():
        assert source.count(old)==1
        source=source.replace(old,new)
    module.inspect_probe_rows=inspect_probe_rows
    exec(compile(source,str(__file__)+'#strict_current_replay', 'exec'),vars(module))
    return module


def open_seal(prior,kind):
    name,index,hash_,idx_hash=OLD[kind]
    base=prior/'sealed'
    archive=base/(name+'.zip')
    with archive.open('rb') as stream:
        assert file_digest(stream,'sha256').hexdigest()==hash_
    data=(base/(index+'.json')).read_bytes()
    assert sha(data)==idx_hash
    return ZipFile(archive),json.loads(data)['members']


def fetch(prior,zip_,index,member):
    raw=zip_.read(member)
    assert len(raw)==index[member]['bytes'] and sha(raw)==index[member]['sha256'] and raw==(prior/member).read_bytes()
    return raw


def original_frames(prior,get,producer):
    for frame in producer['constructed_frames']:
        for field in ('image','arrays'):
            member=Path(frame[field+'_path']).resolve(strict=True).relative_to(prior).as_posix()
            assert sha(get(member))==frame[field+'_sha256']


def recorded_107(prior):
    zip_,index=open_seal(prior,'original')
    cases={}
    with zip_:
        def get(p):
            return fetch(prior,zip_,index,p)
        data=json.loads(get('preflight/installed_regression_final/RESULT.json'))
        assert len(data['cases'])==107 and data['passed'] and data['arms']['B']==SOURCE_FINGERPRINT
        for key,entry in data['cases'].items():
            old=entry['B']; stem=f'preflight/installed_regression_final/{key}/B'
            cap=get(stem+'/CAPTURE.json')
            tx=json.loads(get(stem+'/TX.bin').splitlines()[1])
            rx=json.loads(get(stem+'/RX.bin').splitlines()[1])
            pieces=json.loads(get(stem+'/WORK.json'))['producer']
            failed=old['status']=='error'
            assert tx['id']==rx['id'] and rx['result']['isError']==failed and len(pieces)==int(not failed)
            assert sha(cap)==old['capture_sha256']
            prod=pieces[0] if pieces else None
            if prod is not None:
                original_frames(prior,get,prod)
            cases[key]=(cap,tx,prod,old['status'],old['pixels'],old['visible_truth'],old['group'],old['error'],old['actual_rasters'])
    return cases


def recorded_independent(prior,only_density=False):
    zip_,index=open_seal(prior,'independent')
    with zip_:
        def get(p):
            return fetch(prior,zip_,index,p)
        results={}
        catalogs={
            'density_5':('density_boundary','d7fbdaf97524ab5f73d3d71ee1fd65cd005c9d70e40ab3bfb23e6718a524f591',5),
            'independent_63':('qualified','8c2f6b45ea848590eda3d5c814ae9185142cbdd01cd7904c9d053715ce71969c',63),
        }
        for suite,(sub,expect,denom) in catalogs.items():
            if only_density and suite!='density_5':
                continue
            top='review/admin/'+sub
            pin=get(top+'/holdout_inputs/INDEX.json')
            assert sha(pin)==expect
            labels=json.loads(pin)
            assert len(labels)==denom
            truth=json.loads(get(top+'/TRUTH.json'))
            results[suite]={}
            for key,row in labels.items():
                cap=get(f'{top}/holdout_inputs/{key}.json')
                assert sha(cap)==row['sha256']
                value=json.loads(cap)
                stem=f'{top}/holdout_runs/B/{key}'
                tx,rx,producer=(json.loads(get(f'{stem}/{name}.json')) for name in ('REQUEST','RESPONSE','PRODUCER'))
                assert tx['id']==rx['id'] and not rx['result']['isError'] and tx['params']['arguments']==value['arguments']
                original_frames(prior,get,producer)
                cap=json.dumps(value['capture'],separators=(',',':'),allow_nan=False).encode()
                pixels=(producer['facts']['focus'].get('sample') or {}).get('selected_surface_pixels')
                status=producer['status']
                results[suite][key]=(cap,tx,producer,status,pixels,truth[key].get('closed') is not True,suite,None,
                                     len(producer['constructed_frames']))
        assert set(results['density_5'])==set(DENSITY)
        return results


def matches(row):
    basic=row['status']==row['baseline_expected_status'] and row['actual_rasters']==row['baseline_expected_rasters']
    if row['status']=='error':
        return basic and row['error']==row['baseline_expected_error']
    return basic and row['pixels']==row['baseline_expected_pixels'] and row['exact_historical_pose_png_arrays']


def detail(result_path):
    q=read(result_path/'WORK.json')['producer'][0]
    proof=q.get('focus_occluder_edge',{}).get('cross_plane',{})
    return {'status':q['status'],'stop':q['facts']['focus']['stop_reason'],
            'base':q['work'].get('focus_view_probe_samples',0),
            'local':q['work'].get('focus_occluder_edge_probe_samples',0)+q['work'].get('focus_localized_probe_samples',0),
            'cross_plane':{k:v for k,v in proof.items() if k in ('state','input_faces','faces_scanned','face_limit',
                        'cell_checks','final_cells','edge_local_samples','retained_faces')},
            'geometry_scope':{k:v for k,v in proof.get('geometry_scope',{}).items()
                        if type(v) in (int,bool) or (k in ('state','mode','schema') and type(v) is str)}}


def run(root,phase):
    prior=(root.parent/PREVIOUS).resolve(strict=True)
    runtime=worker_for(root)
    a=read(prior/'preflight/INSTALL_CUSTODY.json')
    assert a['source_sha256']==SOURCE_FINGERPRINT
    primary=root/'preflight/known_density_failure'
    if phase=='original':
        density=recorded_independent(prior,True)['density_5']
        primary.mkdir()
        rows={label:runtime.run_case(primary/label,density[label],a) for label in DENSITY}
        state={k:detail(primary/k) for k in DENSITY}
        ok=all(matches(r) for r in rows.values()) and all(state[k]['cross_plane']['state']=='face_limit' for k in RECOVER)
        write(primary/'RESULT.json',{'passed':ok,'actual_processes':5,'native_blender':0,'models':0,
                                    'cases':rows,'work':state,'source_sha256':SOURCE_FINGERPRINT})
        assert ok
        print(json.dumps({'actual_original':{k:r['pixels'] for k,r in rows.items()},'work':state}))
        return
    suites={'historical_107':recorded_107(prior),**recorded_independent(prior)}
    assert [len(v) for v in suites.values()]==[107,5,63]
    assert read(primary/'RESULT.json')['passed']
    ar=root/'preflight/installed_regression_baseline'
    if phase=='baseline':
        ar.mkdir()
        outcomes={}
        for suite,cases in suites.items():
            details={}
            for label,case in sorted(cases.items()):
                folder=primary/label if suite=='density_5' else ar/suite/label
                details[label]=runtime.run_case(folder,case,a,archived=suite=='density_5')
            outcomes[suite]=details
        missed={s:sorted(key for key,row in by.items() if not matches(row)) for s,by in outcomes.items()}
        ok=not any(missed.values())
        write(ar/'RESULT.json',{'passed':ok,'baseline_mismatch':missed,'source_sha256':SOURCE_FINGERPRINT,
                                'actual_processes':175,'existing_closures':5,'suites':outcomes})
        assert ok
        print(json.dumps({'passed':True,'suites':{k:len(v) for k,v in outcomes.items()}}))
        return
    reference=read(ar/'RESULT.json')
    assert reference['passed'] and reference['source_sha256']==SOURCE_FINGERPRINT
    b=read(root/'preflight/INSTALL_CUSTODY.json')
    out=root/'preflight/installed_regression_final'
    out.mkdir()
    groups={}
    aggregate={}
    for suite,cases in suites.items():
        results={}
        for label,case in sorted(cases.items()):
            base=primary/label if suite=='density_5' else ar/suite/label
            left=runtime.run_case(base,case,a,archived=True)
            assert matches(left) and left['pixels']==reference['suites'][suite][label]['pixels']
            right=runtime.run_case(out/suite/label/'B',case,b)
            results[label]={'A':left,'B':right}
            write(out/suite/label/'PAIR.json',results[label])
        groups[suite]=results
        lost=sorted(k for k,x in results.items() if x['A']['status']=='complete' and x['B']['status']!='complete')
        changed=sorted(k for k,x in results.items() if x['A']['status']=='complete' and not x['B']['exact_historical_pose_png_arrays'])
        invalid=sorted(k for k,x in results.items() if
                       (not x['A']['visible_truth'] and x['B']['status']=='complete')
                       or ((x['A']['status']=='error')!=(x['B']['status']=='error'))
                       or (x['A']['status']=='error' and (x['A']['error'],x['A']['raster_attempts'])!=
                           (x['B']['error'],x['B']['raster_attempts'])))
        aggregate[suite]={'cases':len(results),'A_success':sum(x['A']['status']=='complete' for x in results.values()),
                          'B_success':sum(x['B']['status']=='complete' for x in results.values()),
                          'lost':lost,'changed_original_witnesses':changed,'invalid':invalid}
    old=groups['historical_107']
    assert aggregate['historical_107']['A_success']==83 and aggregate['independent_63']['A_success']==44
    assert sorted(k for k,v in old.items() if v['A']['status']=='error')==['t10','t11']
    density=groups['density_5']
    d={k:{side:{'pixels':v[side]['pixels'],'status':v[side]['status'],'raster':v[side]['actual_rasters']} for side in 'AB'}
       for k,v in density.items()}
    for label in d:
        d[label]['work_B']=detail(out/'density_5'/label/'B')
    report={'passed':all(not (x['lost'] or x['changed_original_witnesses'] or x['invalid']) for x in aggregate.values()),
            'arms':{'A':SOURCE_FINGERPRINT,'B':b['source_sha256']},'suites':groups,'denominators':aggregate,
            'processes':350,'Blender':0,'model_calls':0,'density':d,
            'density_recoveries':[k for k in RECOVER if density[k]['B']['status']=='complete'],
            'remaining_gaps':{s:{k:detail(out/s/k/'B') for k in keys if groups[s][k]['B']['status']=='unknown'}
                              for s,keys in GAPS.items()}}
    write(out/'RESULT.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='suites'},ensure_ascii=False))
    assert report['passed']


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=lambda value:Path(value).resolve(strict=True))
    cli.add_argument('phase',choices=('original','baseline','paired'))
    args=cli.parse_args()
    assert args.root.name==BATCH
    run(args.root,args.phase)

