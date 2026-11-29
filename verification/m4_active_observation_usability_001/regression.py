"""Reload sealed captures through the installed public endpoint and verify original output."""
import argparse
from hashlib import file_digest, sha256
from importlib.util import module_from_spec, spec_from_file_location
import inspect
import json
from pathlib import Path
from zipfile import ZipFile

BATCH='M4-ACTIVE-OBSERVATION-USABILITY-001'
PREVIOUS='M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
RUNNER_BATCH='M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
RUNNER_SHA='2a305e98b80744274244affa8e6b595f6a4961b3e4228bf4e66cb1c24584a0ea'
A_SOURCE='bb9985e89603a263d4976ae6442e9360f7ef762e159ced716db8c02aef7c359c'
ARCHIVE={
    'raw':('ORIGINAL_RUNTIME','RAW_INDEX','c19bc995b777f9543acbebd0bbc5598efa72cd06399f07efb8be915a8639a103',
           '9a3210306324dfea292ac8b2d3a44fdc41736637628a9b274552bfbe1eacf210'),
    'independent':('INDEPENDENT_SUPPLEMENT','INDEPENDENT_SUPPLEMENT_INDEX',
           'b073539846ff41042a6a7f64c22553401a0f1f054d5575eadef74ff9ea717068',
           '6994c1fefd61a3c53cb79ea75f339515fe381df3476874051b018eac6793cbb1'),
}
ORIGINAL={
    'holdout_inputs/p05s.json':'d5e20ea7b1815fba64b60980d5bfefaa89d79155bfcb5fa6f40c98d735d6efd6',
    'holdout_inputs/p05w.json':'2e0bdc1bbc1a4b4c46db480a2570a2cb93251f6625ba89837f9fc630bb070ff7',
    'CALIBRATED.json':'37d7691cc9156ad1e1a6cc32628e7183f066a8bc7894e711228d76adb9602085',
    'PATCH_CERTIFICATES.json':'df453657edc795afc01ab1db8fde132315bcba4164bf8ebfea97e468a25cf703',
}
P05=('p05s','p05w')
RECOVERED_WELDS=('d02','d04')
FOUR_OPENINGS=('h01','h02','h03','h04')
OLD_OPEN=('r02','g09','ROTATED','THICK_COVER',*FOUR_OPENINGS,*RECOVERED_WELDS)
NEGATIVES=('CLOSED','SELF_OCCLUSION','h06','h07','h14','d05','d06')
OLD_BUDGET=('t10','t11')
ROOT_RUNNER='verification/m4_nearest_focus_occluder_edge_view_001/regression.py'


def sha(blob):
    return sha256(blob).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def output(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    blob=(json.dumps(value,allow_nan=False,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    with path.open('xb') as out:
        out.write(blob)
    assert path.read_bytes()==blob and read(path)==value


def total_addresses(prod):
    stats=prod.get('focus_occluder_edge',{})
    work=prod['work']
    stages=(stats,stats.get('patch_fallback',{}),stats.get('continuation',{}))
    measured=[]
    for item in stages:
        spans=item.get('candidates',{})
        measured.append(sum(len(s['samples']) for s in spans.values()))
    assert sum(measured)==work.get('focus_occluder_edge_probe_samples',0)
    assert measured[2]==work.get('focus_occluder_continuation_probe_samples',0)
    if stages[2]:
        assert len(stages[2].get('candidates',{}))<=1
        assert stages[2]['edge_local_samples']==measured[2]
        assert stages[2]['previous_local_samples']+measured[2]<=64
        for item in stages[2].get('candidates',{}).values():
            assert item['hits']==sum(v['target_hit'] for v in item['samples'])
    return measured


def installed_worker(root):
    path=root.parent/RUNNER_BATCH/'postflight/frozen_sources'/ROOT_RUNNER
    assert sha(path.read_bytes()) == RUNNER_SHA
    spec=spec_from_file_location('frozen_original_installed_endpoint',path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    checker=inspect.getsource(mod.run_case)
    test="assert sum(len(q['samples']) for q in edge.get('candidates', {}).values()) == edge_samples"
    assert checker.count(test)==1
    # The spawned worker remains the exact previous one. The caller consumes
    # the new bounded continuation receipt in addition to the original rows.
    checker=checker.replace(test,"total_addresses(producer)")
    mod.total_addresses=total_addresses
    exec(compile(checker,str(__file__)+'#closed_checker','exec'),vars(mod))
    return mod


def checked_archive(prior, kind):
    name,idx,digest,index_digest=ARCHIVE[kind]
    root=prior/'sealed'
    path=root/(name+'.zip')
    with path.open('rb') as f:
        assert file_digest(f,'sha256').hexdigest()==digest
    pin=(root/(idx+'.json')).read_bytes()
    assert sha(pin)==index_digest
    values=json.loads(pin)
    return ZipFile(path),values['members'] if kind=='raw' else values


def backed(prior,zipfile,index,name):
    bytes_=zipfile.read(name)
    assert index[name]=={'bytes':len(bytes_),'sha256':sha(bytes_)}
    assert bytes_==(prior/name).read_bytes()
    return bytes_


def pinned_input(prior,get,prod):
    for frame in prod['constructed_frames']:
        for key in ('image','arrays'):
            data=Path(frame[key+'_path']).resolve(strict=True).relative_to(prior).as_posix()
            assert sha(get(data))==frame[key+'_sha256']


def originals(prior):
    archive,index=checked_archive(prior,'independent')
    out={}
    with archive:
        def get(name):
            return backed(prior,archive,index,name)
        for k,digest in ORIGINAL.items():
            assert sha(get('review/admin/'+k))==digest
        for label in P05:
            source=json.loads(get(f'review/admin/holdout_inputs/{label}.json'))
            prefix=f'review/admin/holdout_runs/B/{label}'
            req,wire,prod=(json.loads(get(prefix+'/'+f+'.json')) for f in ('REQUEST','RESPONSE','PRODUCER'))
            assert req['params']['arguments']==source['arguments'] and req['id']==wire['id'] and not wire['result']['isError']
            assert prod['status']=='unknown' and prod['facts']['focus']['sample']['selected_surface_pixels']==0
            pinned_input(prior,get,prod)
            cap=json.dumps(source['capture'],separators=(',',':'),allow_nan=False).encode()
            out[label]=(cap,req,prod,'unknown',0,True,'serial_occlusion_known_failure',None,2)
    return out


def old_cases(prior):
    archive,index=checked_archive(prior,'raw')
    out={}
    with archive:
        def get(name):
            return backed(prior,archive,index,name)
        baseline=json.loads(get('preflight/installed_regression_final/RESULT.json'))
        assert baseline['passed'] and baseline['arms']['B']==A_SOURCE and len(baseline['cases'])==98
        for label,pair in baseline['cases'].items():
            b=pair['B']; stem=f'preflight/installed_regression_final/{label}/B'
            cap=get(stem+'/CAPTURE.json')
            req=json.loads(get(stem+'/TX.bin').splitlines()[1]); rx=json.loads(get(stem+'/RX.bin').splitlines()[1])
            raw=json.loads(get(stem+'/WORK.json'))['producer']
            error=b['status']=='error'
            assert req['id']==rx['id'] and rx['result']['isError']==error and len(raw)==int(not error) and b['capture_sha256']==sha(cap)
            prod=None if error else raw[0]
            if prod is not None:
                pinned_input(prior,get,prod)
            out[label]=(cap,req,prod,b['status'],b['pixels'],b['visible_truth'],b['group'],b['error'],b['actual_rasters'])
        return out,baseline


def matches(r):
    if r['status']!=r['baseline_expected_status'] or r['actual_rasters']!=r['baseline_expected_rasters']:
        return False
    if r['status']=='error':
        return r['error']==r['baseline_expected_error']
    return r['pixels']==r['baseline_expected_pixels'] and r['exact_historical_pose_png_arrays']


def selected(root, phase):
    prior=(root.parent/PREVIOUS).resolve(strict=True)
    runner=installed_worker(root)
    base=read(prior/'preflight/INSTALL_CUSTODY.json')
    assert base['source_sha256']==A_SOURCE
    if phase=='original':
        cases=originals(prior)
        folder=root/'preflight/known_p05_failure'
        folder.mkdir()
        rows={k:runner.run_case(folder/k,case,base) for k,case in cases.items()}
        passed=all(matches(r) for r in rows.values())
        output(folder/'RESULT.json',{'passed':passed,'cases':rows,'original_SHA256':ORIGINAL,'source_sha256':A_SOURCE,
                                    'software_rasters':sum(x['actual_rasters'] for x in rows.values()),
                                    'Blender':0,'model_calls':0})
        assert passed
        print(json.dumps({k:r['pixels'] for k,r in rows.items()}))
        return
    old,reference=old_cases(prior)
    cases={**old,**originals(prior)}
    old_closed=root/'preflight/known_p05_failure'
    assert read(old_closed/'RESULT.json')['passed'] and len(cases)==100
    folder=root/'preflight'/('installed_regression_baseline' if phase=='baseline' else 'installed_regression_final')
    folder.mkdir()
    rows={}
    if phase=='baseline':
        for name,case in sorted(cases.items()):
            if name in P05:
                r=runner.run_case(old_closed/name,case,base,archived=True)
            else:
                r=runner.run_case(folder/name,case,base)
            rows[name]=r
        wrong=sorted(k for k,v in rows.items() if not matches(v))
        result={'passed':not wrong,'root_source':A_SOURCE,'cases':rows,'mismatches':wrong,
                'count':len(rows),'Blender':0,'model_calls':0}
    else:
        a_folder=root/'preflight/installed_regression_baseline'
        a_data=read(a_folder/'RESULT.json')
        assert a_data['passed'] and a_data['root_source']==A_SOURCE
        b=read(root/'preflight/INSTALL_CUSTODY.json')
        for name,case in sorted(cases.items()):
            left=runner.run_case((old_closed if name in P05 else a_folder)/name,case,base,archived=True)
            assert matches(left) and left['pixels']==a_data['cases'][name]['pixels']
            right=runner.run_case(folder/name/'B',case,b)
            rows[name]={'A':left,'B':right}
            output(folder/name/'PAIR.json',rows[name])
        lost=sorted(k for k,x in rows.items() if x['A']['status']=='complete' and x['B']['status']!='complete')
        errors=sorted(k for k,x in rows.items() if x['A']['status']!='error' and x['B']['status']=='error')
        invented=sorted(k for k in NEGATIVES if rows[k]['B']['status']!='unknown')
        keep_budgets=all((rows[k]['A']['error'],rows[k]['A']['raster_attempts'])==
                         (rows[k]['B']['error'],rows[k]['B']['raster_attempts']) for k in OLD_BUDGET)
        recovery=all(rows[k]['B']['status']=='complete' and rows[k]['B']['pixels']>=16 for k in P05)
        old_preserved=all(rows[k]['B']['frames']==rows[k]['A']['frames'] for k in OLD_OPEN)
        previous_winners=sum(x['status']=='complete' for x in a_data['cases'].values())
        # The 98 old labels already incorporate the 62-case historic gate.
        assert reference['historical_78_successes_retained']==62 and reference['original_budget_errors']==list(OLD_BUDGET)
        result={'passed':not (lost or errors or invented) and keep_budgets and recovery and old_preserved,
                'arms':{'A':A_SOURCE,'B':b['source_sha256']},'cases':rows,'processes':2*len(rows),
                'historical_78_successes_retained':62 if not lost else None,'previous_100_successes':previous_winners,
                'lost':lost,'new_errors':errors,'false_positive':invented,'original_budget_errors_preserved':keep_budgets,
                'old_open_controls_byte_equal':old_preserved,'p05_recovered':recovery,'Blender':0,'model_calls':0,
                'controls':{k:{a:rows[k][a]['pixels'] for a in 'AB'} for k in (*P05,*OLD_OPEN,*NEGATIVES)},
                'denominators':{a:{'requests':len(rows),'rasters':sum(v[a]['actual_rasters'] for v in rows.values())} for a in 'AB'}}
    output(folder/'RESULT.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='cases'}))
    if not result['passed']:
        raise SystemExit(1)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    p.add_argument('phase',choices=('original','baseline','paired'))
    args=p.parse_args()
    assert args.root.name==BATCH
    selected(args.root,args.phase)

