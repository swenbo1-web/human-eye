"""Replay 100 original labeled receipts and the seven revealed crossing controls on both installations."""
import argparse
from hashlib import file_digest,sha256
from importlib.util import module_from_spec,spec_from_file_location
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-CROSS-PLANE-001'
PRIOR='M4-ACTIVE-OBSERVATION-USABILITY-001'
A_SOURCE='f6ea5967ff1049efa792276b1d34b23717895ad5ae3ba86de1d14fdd9451b089'
READER='dde1f5f774c702542d46007b86243bcc75a690e3d22eacd6c702a9dc9765c710'
KNOWN=('q02s','q02w','q03w','q05s','q05w')
EXTRA=('q03s','q07w')
HISTORICAL_OPEN=('s03','s15','t08')
PINS={
    'CALIBRATED.json':'a6824cc10bb169c91892ca3bb815cb1ab5f157ed8a111a79fab30908a1e70572',
    'FEEDBACK_PROOF.json':'8742a87a84ad4f2c48948057c6b8df726bd4bb462eff36af843991da3d30557c',
    'INDEPENDENT_RESULT.json':'0015a2ee6790c7ab175c1a0b18b003204d10e91271c2a1360ae1ec675b0fb107',
    'holdout_inputs/q02s.json':'c55422e9051f8cf92fac996957494f4d8e19f8b7f08c042851fdf582cd5a52a9',
    'holdout_inputs/q02w.json':'75e9456ff47e700cbbc40ae3b04e85dea5d2fc1c700685517780ac5d9899060d',
    'holdout_inputs/q03s.json':'39656ff5da6cc1198071bd1d675663238be80cded22fd9669595c44defafc08b',
    'holdout_inputs/q03w.json':'ad353c9c52625f73772bb4a6568534f6ee5a044b92f966a2adf64693faf39297',
    'holdout_inputs/q05s.json':'524d1a3cb51afadbe83ce6f7962fc1ffed342b566b0ee6921a03fdc7780de40c',
    'holdout_inputs/q05w.json':'5f2368419380a091f7e6ff571d54a4867150c5e9d00f0dec6f52797f5549dbb6',
}
ARCHIVES={
    'original':('ORIGINAL_RUNTIME','RAW_INDEX','14faee9e3dc188d80e9bd12b991cc10530a7a7af2d2b21dd219400211c03946a',
                '4b0ea03955f92bf31e583da6a8d1f0765d89df6e231afdacc08b779a350eaac6'),
    'independent':('INDEPENDENT_RUNTIME','INDEPENDENT_INDEX','9e941c5e494e03614eae7f4db1e4430ba08a7ec5fe8a37479f0f4b5eb2c245e9',
                   '1ae585d467593aed8029369b61e3bef8224ed115778fc3ec48a5626a7296e828'),
}


def sha(blob):
    return sha256(blob).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def publish(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    data=(json.dumps(value,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    with path.open('xb') as out:
        out.write(data)
    assert path.read_bytes()==data and read(path)==value


def legacy(prior):
    path=prior/'postflight/frozen_sources/verification/m4_active_observation_usability_001/regression.py'
    assert sha(path.read_bytes())==READER
    spec=spec_from_file_location('original_100_installed_replay_validator',path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sealed(prior,kind):
    archive,index,expected,digest=ARCHIVES[kind]
    root=prior/'sealed'
    path=root/(archive+'.zip')
    with path.open('rb') as f:
        assert file_digest(f,'sha256').hexdigest()==expected
    raw=(root/(index+'.json')).read_bytes()
    assert sha(raw)==digest
    return ZipFile(path),json.loads(raw)['members']


def fetch(prior,archive,index,member):
    raw=archive.read(member)
    assert index[member]=={'bytes':len(raw),'sha256':sha(raw)} and raw==(prior/member).read_bytes()
    return raw


def frames(prior,get,producer):
    for frame in producer['constructed_frames']:
        for field in ('image','arrays'):
            path=Path(frame[field+'_path']).resolve(strict=True).relative_to(prior).as_posix()
            assert sha(get(path))==frame[field+'_sha256']


def original_cases(prior):
    z,idx=sealed(prior,'original')
    out={}
    with z:
        def get(m):
            return fetch(prior,z,idx,m)
        rows=json.loads(get('preflight/installed_regression_final/RESULT.json'))
        assert rows['passed'] and len(rows['cases'])==100 and rows['arms']['B']==A_SOURCE
        for label,pair in rows['cases'].items():
            entry=pair['B']
            prefix=f'preflight/installed_regression_final/{label}/B'
            capture=get(prefix+'/CAPTURE.json')
            req=json.loads(get(prefix+'/TX.bin').splitlines()[1])
            obs=json.loads(get(prefix+'/RX.bin').splitlines()[1])
            prod=json.loads(get(prefix+'/WORK.json'))['producer']
            error=entry['status']=='error'
            assert obs['id']==req['id'] and obs['result']['isError']==error and len(prod)==int(not error)
            assert sha(capture)==entry['capture_sha256']
            raw=prod[0] if prod else None
            if raw:
                frames(prior,get,raw)
            out[label]=(capture,req,raw,entry['status'],entry['pixels'],entry['visible_truth'],
                        entry['group'],entry['error'],entry['actual_rasters'])
    return out,rows


def crossing_cases(prior):
    z,idx=sealed(prior,'independent')
    out={}
    raw_digests={}
    with z:
        def get(m):
            return fetch(prior,z,idx,'review/admin/'+m)
        for member,expected in PINS.items():
            assert sha(get(member))==expected
        for label in (*KNOWN,*EXTRA):
            sample=json.loads(get(f'holdout_inputs/{label}.json'))
            base=f'holdout_runs/B/{label}'
            raw={name:get(f'{base}/{name}.json') for name in ('REQUEST','RESPONSE','PRODUCER')}
            req,rx,prod=(json.loads(raw[k]) for k in ('REQUEST','RESPONSE','PRODUCER'))
            assert req['id']==rx['id'] and not rx['result']['isError'] and sample['arguments']==req['params']['arguments']
            pixels=7769 if label=='q03s' else 0
            status='complete' if pixels else 'unknown'
            assert prod['status']==status and prod['facts']['focus']['sample']['selected_surface_pixels']==pixels
            assert len(prod['constructed_frames'])==2
            def member(name):
                return fetch(prior,z,idx,name)
            frames(prior,member,prod)
            capture=json.dumps(sample['capture'],separators=(',',':'),allow_nan=False).encode()
            out[label]=(capture,req,prod,status,pixels,label!='q07w','revealed_crossing_and_controls',None,2)
            raw_digests[label]={**{key+'_sha256':sha(value) for key,value in raw.items()},
                                'input_sha256':sha(get(f'holdout_inputs/{label}.json'))}
    return out,raw_digests


def current_probe_receipt(producer):
    scope=producer.get('focus_occluder_edge',{})
    work=producer['work']
    stages=('patch_fallback','continuation','cross_plane')
    sections=[scope,*(scope.get(k,{}) for k in stages)]
    counts=[sum(len(row['samples']) for row in s.get('candidates',{}).values()) for s in sections]
    assert sum(counts)==work.get('focus_occluder_edge_probe_samples',0)
    assert work.get('focus_localized_probe_samples',0)+sum(counts)<=64
    for name,count,stage in zip(stages,counts[1:],sections[1:],strict=True):
        assert count==work.get('focus_occluder_'+('patch' if name=='patch_fallback' else name)+'_probe_samples',0)
        if not stage:
            continue
        assert stage['edge_local_samples']==count and stage['previous_local_samples']+count<=64
        for evidence in stage.get('candidates',{}).values():
            assert evidence['hits']==sum(row['target_hit'] for row in evidence['samples'])
    if sections[-1]:
        assert len(sections[-1].get('candidates',{}))<=3
    return counts


def reason(path):
    prod=read(path/'WORK.json')['producer'][0]
    views=prod['stages'].get('focus_view_direction_selection',{})
    stats=prod.get('focus_occluder_edge',{})
    def detail(record):
        return {'state':record.get('state'),'attempts':[x.get('state') for x in record.get('attempts',())],
                'samples':record.get('edge_local_samples')}
    return {'stop':prod['facts']['focus']['stop_reason'],
            'old_direction_reason':views.get('reason'),
            'work':{k:v for k,v in prod['work'].items() if 'probe_samples' in k},
            'admission':{k:detail(v) for k,v in stats.items() if isinstance(v,dict) and 'state' in v},
            'aperture':{k:views[k].get('state') for k in ('aperture','rectangular_channel','thick_aperture') if k in views}}


def perform(root,phase):
    prior=(root.parent/PRIOR).resolve(strict=True)
    old=legacy(prior)
    runner=old.installed_worker(prior)
    runner.total_addresses=current_probe_receipt
    base=read(prior/'preflight/INSTALL_CUSTODY.json')
    assert base['source_sha256']==A_SOURCE
    cases,pins=crossing_cases(prior)
    diagnostic=root/'preflight/known_crossing_failure'
    if phase=='original':
        diagnostic.mkdir()
        rows={k:runner.run_case(diagnostic/k,row,base) for k,row in cases.items()}
        check=all(old.matches(row) for row in rows.values())
        publish(diagnostic/'RESULT.json',{'passed':check,'cases':rows,'priors':pins,'blender_runs':0,'models':0,
                                        'formal_held_out_reads':0,'original_controls':7,'source_sha256':A_SOURCE})
        assert check
        print(json.dumps({k:row['pixels'] for k,row in rows.items()}))
        return
    preserved,history=original_cases(prior)
    assert len(preserved)==100
    frozen={**preserved,**cases}
    assert len(frozen)==107 and read(diagnostic/'RESULT.json')['passed']
    baseline=root/'preflight/installed_regression_baseline'
    rows={}
    if phase=='baseline':
        baseline.mkdir()
        for label,case in sorted(frozen.items()):
            if label in cases:
                row=runner.run_case(diagnostic/label,case,base,archived=True)
            else:
                row=runner.run_case(baseline/label,case,base)
            rows[label]=row
        mismatches=sorted(k for k,v in rows.items() if not old.matches(v))
        result={'passed':not mismatches,'mismatches':mismatches,'cases':rows,'processes':len(rows),
                'existing_closures':len(cases),'source_sha256':A_SOURCE}
        publish(baseline/'RESULT.json',result)
    else:
        ready=read(baseline/'RESULT.json')
        assert ready['passed'] and ready['source_sha256']==A_SOURCE
        b=read(root/'preflight/INSTALL_CUSTODY.json')
        out=root/'preflight/installed_regression_final'
        out.mkdir()
        for label,case in sorted(frozen.items()):
            closed=(diagnostic if label in cases else baseline)/label
            a=runner.run_case(closed,case,base,archived=True)
            assert old.matches(a) and a['pixels']==ready['cases'][label]['pixels']
            right=runner.run_case(out/label/'B',case,b)
            rows[label]={'A':a,'B':right}
            publish(out/label/'PAIR.json',rows[label])
        lost=sorted(k for k,v in rows.items() if v['A']['status']=='complete' and v['B']['status']!='complete')
        false=sorted(k for k,v in rows.items() if not v['A']['visible_truth'] and v['B']['status']=='complete')
        errors=sorted(k for k,v in rows.items() if v['A']['status']!='error' and v['B']['status']=='error')
        bad_budget=sorted(k for k,v in rows.items() if v['A']['status']=='error' and
             (v['A']['error'],v['A']['raster_attempts'])!=(v['B']['error'],v['B']['raster_attempts']))
        keep=frozenset(('r02','g09','p05s','p05w','ROTATED','THICK_COVER','h01','h02','h03','h04','d02','d04','q03s'))
        changed=sorted(k for k in keep if rows[k]['A']['frames']!=rows[k]['B']['frames'])
        missed=[k for k in KNOWN if rows[k]['B']['status']!='complete']
        assert history['historical_78_successes_retained']==62
        result={'passed':not (lost or false or errors or bad_budget or changed),
                'arms':{'A':A_SOURCE,'B':b['source_sha256']},'cases':rows,'processes':len(rows)*2,
                'Blender':0,'model_calls':0,'original_successes_retained':62 if not lost else None,
                'lost':lost,'false_positive':false,'new_errors':errors,'changed_original_budget':bad_budget,
                'changed_original_witnesses':changed,'crossing_recovered':len(KNOWN)-len(missed),'crossing_missed':missed,
                'controls':{k:{a:rows[k][a]['pixels'] for a in 'AB'} for k in (*KNOWN,*EXTRA,*HISTORICAL_OPEN,'p05s','p05w')},
                'unresolved_open':{k:reason(out/k/'B') for k in (*HISTORICAL_OPEN,*KNOWN) if rows[k]['B']['status']=='unknown'}}
        publish(out/'RESULT.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='cases'}))
    assert result['passed']


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    p.add_argument('phase',choices=('original','baseline','paired'))
    args=p.parse_args()
    assert args.root.name==BATCH
    perform(args.root,args.phase)

