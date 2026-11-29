"""Compare both installed public endpoints on closed original and independent inputs."""

import argparse
from hashlib import file_digest, sha256
from importlib.util import module_from_spec, spec_from_file_location
import inspect
import json
from pathlib import Path
from zipfile import ZipFile

BATCH = 'M4-NEAREST-FOCUS-CONNECTED-OCCLUDER-PATCH-001'
PREVIOUS = 'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
A_SHA = 'e5d76460576cce51d4442e9926248b17b0151af89c4604ff60d8723c094762fc'
RUNNER = '2a305e98b80744274244affa8e6b595f6a4961b3e4228bf4e66cb1c24584a0ea'
DIAGNOSTIC = 'review/admin/connectivity_diagnostic'
FORMAL_CONTROLS = dict(ROTATED=27667, THICK_COVER=11393, SELF_OCCLUSION=0, CLOSED=0, VISIBLE=25279)
TOPOLOGY = dict(d01=14648, d02=0, d03=6662, d04=0, d05=0, d06=0)
NEGATIVES = {'d05','d06','h06','h07','h14','SELF_OCCLUSION','CLOSED'}


def read(path):
    return json.loads(path.read_bytes())


def sha(blob):
    return sha256(blob).hexdigest()


def write(path, doc):
    body = (json.dumps(doc, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)+'\n').encode()
    with path.open('xb') as out:
        out.write(body)
    assert path.read_bytes() == body and read(path) == doc


def runner(prior):
    path = prior/'postflight/frozen_sources/verification/m4_nearest_focus_occluder_edge_view_001/regression.py'
    assert sha(path.read_bytes()) == RUNNER
    spec = spec_from_file_location('previous_installed_replay', path)
    loaded = module_from_spec(spec)
    spec.loader.exec_module(loaded)
    # The previous worker remains byte-identical. Extend the closed-response checker
    # to account for both the original camera candidates and the bounded patch fallback.
    base_checker=inspect.getsource(loaded.run_case)
    previous_assertion="assert sum(len(q['samples']) for q in edge.get('candidates', {}).values()) == edge_samples"
    assert base_checker.count(previous_assertion)==1
    patch_check=(
        "patch = edge.get('patch_fallback', {})\n"
        "        assert len(edge.get('candidates', {})) + len(patch.get('candidates', {})) <= 4\n"
        "        whole_count = sum(len(q['samples']) for q in edge.get('candidates', {}).values())\n"
        "        patch_count = sum(len(q['samples']) for q in patch.get('candidates', {}).values())\n"
        "        assert producer['work'].get('focus_occluder_patch_probe_samples', 0) == patch_count\n"
        "        assert whole_count + patch_count == edge_samples"
    )
    checker_source=base_checker.replace(previous_assertion,patch_check)
    exec(compile(checker_source,str(__file__)+'#bounded_patch_replay_check','exec'),vars(loaded))
    return loaded


def open_archive(prior, supplemental=False):
    if supplemental:
        zip_name, index_name = 'INDEPENDENT_SUPPLEMENT.zip', 'INDEPENDENT_SUPPLEMENT_INDEX.json'
        zip_sha = '3a025f696f53e55b971f7da14c5bf972877e452af57c871e2507c0bda9a1dca2'
        index_sha = 'd4a306726d42a2f24d977ba2bc5cb0d4d4936847bbd5183a096f6bc790b81b7f'
    else:
        zip_name, index_name = 'ORIGINAL_RUNTIME.zip', 'RAW_INDEX.json'
        zip_sha = 'bd156ea11448a21ee60883199ac5ee15b88504a77020eee6c44f09814093b494'
        index_sha = '27b047e625010dac44f17fb15995280c7f58dfed245b149423bebfb84ca8f571'
    directory = prior/'sealed'
    index_raw = (directory/index_name).read_bytes()
    assert sha(index_raw) == index_sha
    with (directory/zip_name).open('rb') as stream:
        assert file_digest(stream,'sha256').hexdigest() == zip_sha
    index = json.loads(index_raw)
    return ZipFile(directory/zip_name), index if supplemental else index['members']


def fetch(prior, archive, index, member):
    blob = archive.read(member)
    assert index[member] == {'bytes':len(blob),'sha256':sha(blob)} and blob == (prior/member).read_bytes()
    return blob


def source_frames(legacy, prior, fetch_one, producer):
    for frame in producer['constructed_frames']:
        for name in ('image','arrays'):
            member = Path(frame[name+'_path']).resolve(strict=True).relative_to(prior).as_posix()
            assert sha(fetch_one(member)) == frame[name+'_sha256']


def packet_case(raw_capture, request, producer, pixels, group, visible):
    assert producer['facts']['focus']['sample']['selected_surface_pixels'] == pixels
    assert producer['status'] == ('complete' if pixels >= 16 else 'unknown')
    return (raw_capture, request, producer, producer['status'], pixels,
            visible, group, None, len(producer['constructed_frames']))


def independent_cases(legacy, prior, include_openings):
    archive, index = open_archive(prior, True)
    result = {}
    with archive:
        def get(member):
            return fetch(prior, archive, index, member)

        folders = [(DIAGNOSTIC, TOPOLOGY, 'seam_weld_diagnostic')]
        if include_openings:
            folders += [('review/admin', {**{f'h0{i}':14648 for i in range(1,5)}, 'h06':0,'h07':0,'h14':0},
                         'independent_opening_or_closed')]
        for prefix, rows, group in folders:
            records = json.loads(get(prefix+'/holdout_inputs/INDEX.json')) if prefix == 'review/admin' else None
            for label,pixels in rows.items():
                member = prefix+f'/holdout_inputs/{label}.json'
                source = get(member)
                if records:
                    assert sha(source)==records[label]['sha256']
                source = json.loads(source)
                base = prefix+f'/holdout_runs/B/{label}'
                request, rx, producer = (json.loads(get(f'{base}/{name}.json')) for name in ('REQUEST','RESPONSE','PRODUCER'))
                assert request['params']['arguments'] == source['arguments'] and request['id']==rx['id'] and not rx['result']['isError']
                source_frames(legacy,prior,get,producer)
                cap = json.dumps(source['capture'],ensure_ascii=True,allow_nan=False,separators=(',',':')).encode()
                result[label] = packet_case(cap,request,producer,pixels,group,label not in NEGATIVES)
    return result


def history_cases(legacy, prior):
    result, reference = {}, {}
    archive,index = open_archive(prior)
    with archive:
        def get(member):
            return fetch(prior,archive,index,member)
        original = json.loads(get('preflight/installed_regression_final/RESULT.json'))
        assert original['arms']['B']==A_SHA and len(original['cases'])==80 and original['passed']
        for label,pair in original['cases'].items():
            current = pair['B']
            phase = 'installed_regression' if current['closed_original_reused'] else 'installed_regression_final'
            prefix = f'preflight/{phase}/{label}/B'
            raw = get(prefix+'/CAPTURE.json')
            tx = json.loads(get(prefix+'/TX.bin').splitlines()[1])
            rx = json.loads(get(prefix+'/RX.bin').splitlines()[1])
            prods = json.loads(get(prefix+'/WORK.json'))['producer']
            failed = current['status']=='error'
            assert rx['result']['isError']==failed and len(prods)==int(not failed)
            assert sha(raw)==current['capture_sha256']
            prod = None if failed else prods[0]
            if prod:
                source_frames(legacy,prior,get,prod)
            result[label] = (raw,tx,prod,current['status'],current['pixels'],current['visible_truth'],current['group'],
                             current['error'],current['actual_rasters'])
            reference[label] = original['historical_references'][label]
        scopes = json.loads(get('slots/B/SCOPES.json'))
        wire = [json.loads(line) for line in get('slots/B/wire/INDEX.jsonl').splitlines()]
        assert len(wire)==10
        for label,pixels in FORMAL_CONTROLS.items():
            member = f'slots/B/scenarios/{label}/before.json'
            scope, = (x['before'] for x in scopes['scenarios'] if x['scenario']==label)
            blob = get(member)
            assert sha(blob)==scope['path']['sha256']
            exchange, = [i for i, x in enumerate(wire,1) if x['label']==label]
            req = json.loads(get(f'slots/B/wire/{exchange:03}/TX.bin'))
            rx = json.loads(get(f'slots/B/wire/{exchange:03}/RX.bin'))
            assert req['id']==rx['id'] and not rx['result']['isError']
            prod = json.loads(get(f'slots/B/cases/{label}/PRODUCER.json'))
            source_frames(legacy,prior,get,prod)
            result[label] = packet_case(blob,req,prod,pixels,'previous_cold_host_control',label not in NEGATIVES)
    return result,reference


def reproduces(row):
    if row['status'] != row['baseline_expected_status'] or row['actual_rasters'] != row['baseline_expected_rasters']:
        return False
    if row['status']=='error':
        return row['error']==row['baseline_expected_error']
    return row['pixels']==row['baseline_expected_pixels'] and row['exact_historical_pose_png_arrays']


def run(root, mode):
    assert root.name==BATCH
    prior = (root.parent/PREVIOUS).resolve(strict=True)
    legacy = runner(prior)
    a = read(prior/'preflight/INSTALL_CUSTODY.json')
    assert a['source_sha256']==A_SHA
    if mode=='reproduce':
        cases = independent_cases(legacy,prior,False)
        output = root/'preflight/known_weld_failure'
        output.mkdir()
        pairs = {label:legacy.run_case(output/label,case,a) for label,case in sorted(cases.items())}
        passed = all(reproduces(row) for row in pairs.values())
        write(output/'RESULT.json', {'passed':passed,'arms':{'A':A_SHA},'cases':pairs,'processes':6,
                                    'Blender':0,'models':0})
        print(json.dumps({'passed':passed,'pixels':{k:q['pixels'] for k,q in pairs.items()}}))
        if not passed:
            raise SystemExit(1)
        return
    ff, references = history_cases(legacy,prior)
    extra = independent_cases(legacy,prior,True)
    assert not ff.keys() & extra.keys()
    cases = {**ff,**extra}
    assert len(cases)==98 and len(references)==80 and set(TOPOLOGY)<=cases.keys()
    previous = root/'preflight/known_weld_failure'
    repro = read(previous/'RESULT.json')
    assert repro['passed'] and repro['processes']==6 and repro['arms']=={'A':A_SHA}
    baseline_output = root/'preflight/installed_regression_baseline'
    if mode=='baseline':
        baseline_output.mkdir()
        rows={}
        for label,case in sorted(cases.items()):
            if label in TOPOLOGY:
                row=legacy.run_case(previous/label,case,a,archived=True)
                assert row['pixels']==repro['cases'][label]['pixels']
            else:
                row=legacy.run_case(baseline_output/label,case,a)
            rows[label]=row
        mismatches=sorted(label for label,row in rows.items() if not reproduces(row))
        write(baseline_output/'RESULT.json', {'passed':not mismatches,'arms':{'A':A_SHA},'cases':rows,
                      'processes':len(rows),'existing_closed_processes':len(TOPOLOGY),'baseline_mismatches':mismatches})
        print(json.dumps({'passed':not mismatches,'baseline_mismatches':mismatches,'processes':len(rows)}))
        if mismatches:
            raise SystemExit(1)
        return
    baseline_inputs=read(baseline_output/'RESULT.json')
    assert baseline_inputs['passed'] and baseline_inputs['arms']=={'A':A_SHA} and set(baseline_inputs['cases'])==set(cases)
    b = read(root/'preflight/INSTALL_CUSTODY.json')
    report = root/'preflight/installed_regression_final'
    report.mkdir()
    rows={}
    for label,case in sorted(cases.items()):
        closed=(previous if label in TOPOLOGY else baseline_output)/label
        first=legacy.run_case(closed,case,a,archived=True)
        assert first['pixels']==baseline_inputs['cases'][label]['pixels'] and reproduces(first)
        second=legacy.run_case(report/label/'B',case,b)
        pair={'A':first,'B':second}
        rows[label]=pair
        write(report/label/'PAIR.json',pair)
    known = [label for label,row in references.items() if row['known_62']]
    mismatches = sorted(k for k,v in rows.items() if not reproduces(v['A']))
    lost=sorted(k for k,v in rows.items() if v['A']['status']=='complete' and v['B']['status']!='complete')
    false=sorted(k for k in NEGATIVES if rows[k]['B']['status']!='unknown')
    new_errors=sorted(k for k,v in rows.items() if v['A']['status']!='error' and v['B']['status']=='error')
    old_errors=sorted(k for k,v in rows.items() if v['A']['status']=='error')
    preserve_errors=all(rows[k]['B']['error']==rows[k]['A']['error']
                        and rows[k]['B']['raster_attempts']==rows[k]['A']['raster_attempts'] for k in old_errors)
    weld_recovered=all(rows[k]['B']['status']=='complete' and rows[k]['B']['pixels']>=16 for k in ('d02','d04'))
    retained=sum(rows[k]['B']['status']=='complete' for k in known)
    required_openings = [f'h{i:02}' for i in range(1,5)]
    preserve_directions=all(rows[k]['B']['frames']==rows[k]['A']['frames'] for k in required_openings)
    old_controls = {k:{a:rows[k][a]['pixels'] for a in 'AB'}
                    for k in ('r02','g09','e13','e14',*FORMAL_CONTROLS,*required_openings,*TOPOLOGY)}
    passed=not (mismatches or lost or false or new_errors) and preserve_errors and old_errors==['t10','t11'] and (
        weld_recovered and retained==len(known)==62 and preserve_directions)
    summary={'passed':passed, 'arms':{'A':A_SHA,'B':b['source_sha256']}, 'processes':len(rows)*2,
             'existing_closed_processes':len(TOPOLOGY),'Blender':0,'models':0,
             'historical_78_successes_retained':retained, 'baseline_mismatches':mismatches,'lost_successes':lost,
             'new_errors':new_errors,'false_positive':false,'original_budget_errors':old_errors,
             'original_budget_errors_preserved':preserve_errors,'four_opening_frames_preserved':preserve_directions,
             'weld_recovered':weld_recovered,'controls':old_controls,
             'denominators':{a:{'labels':len(rows),'actual_rasters':sum(v[a]['actual_rasters'] for v in rows.values())}
                             for a in 'AB'},'cases':rows}
    write(report/'RESULT.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k!='cases'},ensure_ascii=False))
    if not passed:
        raise SystemExit(1)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda arg:Path(arg).resolve(strict=True))
    p.add_argument('mode',choices=('reproduce','baseline','paired'))
    opt=p.parse_args()
    run(opt.root,opt.mode)

