"""Paired installed stdio regressions over the 64 fixed and 14 revealed cases."""
import argparse
import base64
from copy import deepcopy
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
from zipfile import ZipFile

import numpy as np
from PIL import Image

BATCH = 'M4-NEAREST-FOCUS-TASK-GEOMETRY-001'
PREVIOUS = 'M4-NEAREST-FOCUS-ENUMERABLE-VIEWS-001'
ARCHIVES = {
    'ORIGINAL_RUNTIME': (
        '4435618288f2015affed460e393c5a70e7af2da948fa08664d23550f9a52ffc5',
        'RAW_INDEX.json', 'a51cb998a4a11ed9f01e90aff7843c71ac2dee5794d381ca6d2fcd423c0339cd'),
    'INDEPENDENT_SUPPLEMENT': (
        'a9f3544d10f331a1237b5c6f693d6ea3ca35a0af557dbff14341a7c15749e64c',
        'INDEPENDENT_SUPPLEMENT_INDEX.json', '8bdf57e81c267afceff2f8cafd87f7b81c4dac012db4e93bae488e9eb3d85141'),
}
ARRAYS = ('color', 'depth', 'owners', 'triangle_ids', 'face_patch_offsets')
A_SOURCE = '167b4a449fc26c8753ef5b0f196819e29745f51cd5a72ff365a0ce72e40b378b'


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open('x', encoding='utf8', newline='\n') as stream:
        json.dump(value, stream, allow_nan=False, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write('\n')


def sha(content):
    return sha256(content).hexdigest()


def pin(path):
    content = path.read_bytes()
    return {'bytes': len(content), 'sha256': sha(content)}


def verified_archive(root, name):
    digest, index_name, index_sha = ARCHIVES[name]
    indexed = root/'sealed'/index_name
    assert pin(indexed)['sha256'] == index_sha
    index = read(indexed)
    path = root/'sealed'/(name+'.zip')
    with path.open('rb') as stream:
        assert file_digest(stream, 'sha256').hexdigest() == digest
    return path, index['members'] if name == 'ORIGINAL_RUNTIME' else index


def backed(prior, archive, index, member):
    data = archive.read(member)
    assert index[member] == {'bytes': len(data), 'sha256': sha(data)}
    assert data == (prior/member).read_bytes()
    return data


METRICS = 'b24c4df5746416ec03d5b0dc60dd59c4da93681d45eb6369a374ae8ceb0448c6'
DENSITY = '0c985592f900a595b7c1c4d9bfc96cc90cd7fa8519de9f69f0d8a8a7a6945172'


def verified_frames(prior, fetch, producer):
    if producer is not None:
        for frame in producer['constructed_frames']:
            for attr in ('image','arrays'):
                path = Path(frame[attr+'_path']).resolve(strict=True).relative_to(prior.resolve()).as_posix()
                assert sha(fetch(path)) == frame[attr+'_sha256']


def inventory(root):
    prior = root.parent/PREVIOUS
    primary, primary_index = verified_archive(prior, 'ORIGINAL_RUNTIME')
    supplement, supplement_index = verified_archive(prior, 'INDEPENDENT_SUPPLEMENT')
    metrics_path = prior/'review/admin/INDEPENDENT_METRICS.json'
    assert pin(metrics_path)['sha256'] == METRICS
    metrics = read(metrics_path)
    known_union = set(metrics['historical']['union_to_preserve'])
    assert len(known_union)==51
    result,references={},{}
    with ZipFile(primary) as archive:
        def original(name):
            return backed(prior,archive,primary_index,name)
        rows=json.loads(original('preflight/installed_regression/RESULT.json'))
        assert rows['arms']['B']==A_SOURCE and len(rows['cases'])==64
        for label,pair in rows['cases'].items():
            original_ref=rows['historical_references'][label]
            assert (label in known_union)==('complete' in (original_ref['early_status'],original_ref['direct_status']))
            old_cases={}
            for arm in 'AB':
                stem=f'preflight/installed_regression/{label}/{arm}'
                capture=original(stem+'/CAPTURE.json')
                tx=json.loads(original(stem+'/TX.bin').splitlines()[1])
                frames=json.loads(original(stem+'/WORK.json'))['producer']
                rx=json.loads(original(stem+'/RX.bin').splitlines()[1])
                row=pair[arm]
                error=row['status']=='error'
                old=None if error else frames[0]
                assert len(frames)==int(not error) and rx['result']['isError']==error
                assert sha(capture)==row['capture_sha256']
                verified_frames(prior,original,old)
                old_cases[arm]=(capture,tx,old,row['status'],row['pixels'],row['visible_truth'],
                               row['group'],row['error'],row['actual_rasters'])
            pre,base=(old_cases[arm] for arm in 'AB')
            assert pre[0]==base[0] and pre[1]['params']['arguments']==base[1]['params']['arguments']
            if pre[2] and base[2]:
                assert pre[2]['facts']['focus']['nearest_surface']==base[2]['facts']['focus']['nearest_surface']
            assert (label in known_union)==(base[3]=='complete')
            result[label]=base
            references[label]={'early_status':pre[3],'direct_status':base[3],
                               'early_pixels':pre[4],'direct_pixels':base[4],'legacy_24':original_ref['legacy_24'],
                               'known_51':label in known_union}
    with ZipFile(supplement) as archive:
        def original(name):
            return backed(prior,archive,supplement_index,name)
        def independent(name):
            return original('review/admin/'+name)
        suite=metrics['blind']
        indices=json.loads(independent('holdout_inputs/INDEX.json'))
        density_raw=independent('DENSITY_DIAGNOSIS.json')
        assert sha(density_raw)==DENSITY
        density=json.loads(density_raw)
        assert density['triangle_counts']==[218,6378] and density['calibrated']['candidates']==[29,0,35]
        assert len(indices)==suite['total']==14 and len(suite['reachable'])==11
        for label,item in suite['cases'].items():
            raw=independent(f'holdout_inputs/{label}.json')
            assert sha(raw)==indices[label]['sha256']
            source=json.loads(raw)
            prior_runs={}
            for arm in 'AB':
                suffix=f'holdout_runs/{arm}/{label}'
                tx=json.loads(independent(suffix+'/REQUEST.json'))
                rx=json.loads(independent(suffix+'/RESPONSE.json'))
                old=json.loads(independent(suffix+'/PRODUCER.json'))
                assert source['arguments']==tx['params']['arguments'] and not rx['result']['isError']
                row=item[arm]
                assert old['status']==row['status']
                verified_frames(prior,original,old)
                prior_runs[arm]=(tx,old,old['facts']['focus']['sample']['selected_surface_pixels'])
            tx,old,pixels=prior_runs['B']
            capture=json.dumps(source['capture'],allow_nan=False,separators=(',',':')).encode()
            result[label]=(capture,tx,old,old['status'],pixels,label in suite['reachable'],
                           'last_revealed_14',None,len(old['constructed_frames']))
            references[label]={'early_status':prior_runs['A'][1]['status'],'direct_status':old['status'],
                               'early_pixels':prior_runs['A'][2],'direct_pixels':pixels,
                               'legacy_24':False,'known_51':False}
    assert set(result)==set(references) and len(result)==78
    return result,references


def worker(folder, site):
    sys.path.insert(0, str(site))
    from human_eye_plugin import active_observation_images
    from human_eye_plugin.live_service import LiveSpatialService
    from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server
    from human_eye_plugin.runtime_identity import runtime_identity

    capture = read(folder/'CAPTURE.json')
    identity = runtime_identity()
    assert identity['source_kind'] == 'installed_distribution'
    close, raster, producers = [], [], []

    class Host:
        def capture_scene(self):
            return deepcopy(capture)

        def close(self):
            close.append('stdio_eof')

    config = folder/'config.json'
    write(config, {'schema_version':'1.0', 'enabled':True, 'project_root':str(folder),
                   'state_file':'state.json', 'audit_file':'audit.jsonl', 'request_budget_s':30,
                   'expected_identity':{'source_sha256':identity['source_sha256']}})
    service = LiveSpatialService(config, host=Host(), production_mode=True)
    observe = service._observe_active_observation
    original = active_observation_images.rasterize_attention

    def draw(*args, **kwargs):
        assert len(raster) < 2, 'third_raster_attempt'
        count = {'started_ns':perf_counter_ns(), 'completed':False}
        raster.append(count)
        try:
            result = original(*args, **kwargs)
            count['completed'] = True
            return result
        finally:
            count['closed_ns'] = perf_counter_ns()

    def dispatch(*args, **kwargs):
        result = observe(*args, **kwargs)
        producers.append(result)
        return result

    service._observe_active_observation = dispatch
    active_observation_images.rasterize_attention = draw
    started = perf_counter_ns()
    try:
        run_stdio_mcp_server(service)
    finally:
        active_observation_images.rasterize_attention = original
        write(folder/'WORK.json', {'rasters':raster, 'producer':producers, 'closed':close,
                                   'mcp_window_ns':perf_counter_ns()-started})


def verify_frame(folder, frame, focus):
    png, npz = (Path(frame[n]).resolve(strict=True) for n in ('image_path', 'arrays_path'))
    assert png.is_relative_to(folder) and npz.is_relative_to(folder)
    png_bytes = png.read_bytes()
    assert sha(png_bytes) == frame['image_sha256'] and pin(npz)['sha256'] == frame['arrays_sha256']
    with np.load(npz, allow_pickle=False) as data, Image.open(io.BytesIO(png_bytes)) as image:
        assert np.array_equal(np.asarray(image.convert('RGB')), data['color'])
        if focus is not None:
            owner = focus['object']['object_index']
            source = focus['primary_source_triangle_index']
            mask = (data['owners'] == owner) & (data['triangle_ids'] == data['face_patch_offsets'][owner]+source)
            assert np.isfinite(data['depth'][mask]).all()
            pixels = int(mask.sum())
            sample = focus.get('sample')
            if frame['image_ref'] == sample.get('image_ref'):
                assert sample['selected_surface_pixels'] == pixels
                pixel = sample.get('sampled_pixel')
                if pixel:
                    assert mask[pixel['row'], pixel['column']] and pixel['source_triangle_index'] == source
        else:
            pixels = None
    return png_bytes, {'view':frame['view_name'], 'pixels':pixels, 'png_sha256':sha(png_bytes)}


def old_arrays_equal(new, old):
    if len(new) != len(old):
        return False
    for a, b in zip(new, old, strict=True):
        if a['pose'] != b['pose'] or a['image_sha256'] != b['image_sha256']:
            return False
        with np.load(a['arrays_path'], allow_pickle=False) as x, np.load(b['arrays_path'], allow_pickle=False) as y:
            for name in ARRAYS:
                if (x[name].shape, x[name].dtype, x[name].tobytes()) != (y[name].shape, y[name].dtype, y[name].tobytes()):
                    return False
    return True


def run_case(folder, case, custody):
    capture, request, old, old_status, old_pixels, visible, group, old_error, old_rasters = case
    folder.mkdir(parents=True)
    (folder/'CAPTURE.json').write_bytes(capture)
    header = {'jsonrpc':'2.0', 'id':1, 'method':'initialize', 'params':{'protocolVersion':'2025-03-26',
              'capabilities':{}, 'clientInfo':{'name':'historical-focus-replay', 'version':'1'}}}
    tx = b''.join(json.dumps(x, separators=(',', ':')).encode()+b'\n' for x in (header, dict(request,id=2)))
    (folder/'TX.bin').write_bytes(tx)
    command = [sys.executable, '-IB', '-X', 'utf8', str(Path(__file__).resolve()), str(folder), 'worker',
               custody['installation']['path']]
    start = perf_counter_ns()
    host = subprocess.run(command, cwd=folder, capture_output=True, input=tx, timeout=90,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    elapsed = perf_counter_ns() - start
    (folder/'RX.bin').write_bytes(host.stdout)
    (folder/'STDERR.bin').write_bytes(host.stderr)
    write(folder/'PROCESS.json', {'exit':host.returncode, 'window_ns':elapsed})
    assert host.returncode == 0
    hello, answer = map(json.loads, host.stdout.splitlines())
    assert hello['id'] == 1 and answer['id'] == 2
    assert hello['result']['_meta']['human_eye']['source_sha256'] == custody['source_sha256']
    work = read(folder/'WORK.json')
    assert work['closed'] == ['stdio_eof']
    rasters = work['rasters']
    assert len(rasters) <= 2
    completed = sum(x['completed'] for x in rasters)
    content = answer['result']['content']
    native = [base64.b64decode(x['data'], validate=True) for x in content if x['type'] == 'image']
    public = json.loads(content[0]['text'])
    same_arrays = same_first_scene = False
    target = facts = local = stages = None
    frames = []
    if answer['result']['isError']:
        assert not work['producer'] and not native
        state = 'error'
        error = public['error']
        image_dir = folder/'state.json.active_observation'
        pngs = sorted(image_dir.rglob('*.png'))
        assert len(pngs) == completed
        for path in pngs:
            array = path.with_suffix('.npz')
            assert array.is_file()
            with np.load(array, allow_pickle=False) as data, Image.open(path) as image:
                assert np.array_equal(np.asarray(image.convert('RGB')), data['color'])
            frames.append({'view':None, 'pixels':None, 'png_sha256':pin(path)['sha256']})
    else:
        producer, = work['producer']
        focus = producer['facts']['focus']
        facts = focus['nearest_surface']
        assert old is None or (facts == old['facts']['focus']['nearest_surface']
                and focus['primary_source_triangle_index'] == old['facts']['focus']['primary_source_triangle_index'])
        constructed = producer['constructed_frames']
        assert len(constructed) == completed == producer['work']['raster_attempts']
        originals = {}
        for frame in constructed:
            data, f = verify_frame(folder, frame, focus)
            originals[frame['image_ref']] = data
            frames.append(f)
        assert native == [originals[f['image_ref']] for f in producer['frames']]
        state = producer['status']
        error = None
        sample = focus['sample']
        target = sample['selected_surface_pixels']
        assert (state == 'complete') == (target >= 16) and public['status'] == state
        old_frames = old['constructed_frames'] if old is not None else []
        same_arrays = old_arrays_equal(constructed, old_frames)
        same_first_scene = bool(constructed and old_frames) and old_arrays_equal(constructed[:1],old_frames[:1])
        assert old is None or same_first_scene, 'proposal_change_altered_the_real_full_scene_first_raster'
        assert 'focus_proposal_geometry' not in content[0]['text'], 'private_proposal_geometry_disclosed'
        stages = producer['stages']
        local = stages.get('focus_view_direction_selection',{}).get('rectangular_channel',{}).get('localized_probe', {})
        trace = local.get('foreground_feedback', {})
        for batch in trace.get('batches', []):
            start, stop = batch['sample_range']
            assert 0 < stop-start <= 8 and batch['total_samples'] <= 64
    return {'group':group, 'visible_truth':visible, 'status':state, 'pixels':target, 'error':error,
            'baseline_expected_status':old_status, 'baseline_expected_pixels':old_pixels,
            'baseline_expected_error':old_error, 'baseline_expected_rasters':old_rasters,
            'actual_rasters':completed, 'raster_attempts':len(rasters), 'frames':frames,
            'exact_historical_pose_png_arrays':same_arrays, 'same_first_scene_pose_and_arrays':same_first_scene,
            'capture_sha256':sha(capture),
            'facts_measured':facts is not None, 'local_probes':local.get('samples_checked') if local else None,
            'process_window_ns':elapsed, 'stdio_worker_window_ns':work['mcp_window_ns'],
            'service_ns':stages['service_total']['elapsed_ns'] if stages else None,
            'focus_selection_ns':stages.get('focus_view_direction_selection',{}).get('elapsed_ns') if stages else None,
            'native_png_bytes':sum(map(len,native)), 'request_bytes':len(tx), 'response_bytes':len(host.stdout)}


def compare(rows,references):
    result={}
    for name,pair in rows.items():
        a,b=(pair[k] for k in 'AB')
        historical=references[name]
        same_prior=(a['status']==a['baseline_expected_status'] and a['actual_rasters']==a['baseline_expected_rasters'])
        if a['status']=='error':
            same_prior &= a['error']==a['baseline_expected_error']
        else:
            same_prior &= a['pixels']==a['baseline_expected_pixels'] and a['exact_historical_pose_png_arrays']
        prior_success=any(historical[k]=='complete' for k in ('early_status','direct_status'))
        result[name]={'baseline_matches_history':same_prior,'previous_success':a['baseline_expected_status']=='complete',
                      'must_preserve_historical_union':prior_success,'candidate_success':b['status']=='complete',
                      'lost_success':a['baseline_expected_status']=='complete' and b['status']!='complete',
                      'lost_historical_union':prior_success and b['status']!='complete',
                      'recovered':a['status']!='complete' and b['status']=='complete' and b['visible_truth'],
                      'false_positive':b['status']=='complete' and not b['visible_truth'],
                      'new_tool_error':a['status']!='error' and b['status']=='error'}
    return result


def reproduce(root,base):
    source=inventory(root)[0]
    folder=root/'preflight/density_reproduction'
    folder.mkdir()
    rows={name:run_case(folder/name,source[name],base) for name in ('e13','e14')}
    expected={'e13':('complete',29),'e14':('unknown',0)}
    proof={}
    for name,row in rows.items():
        producer,=read(folder/name/'WORK.json')['producer']
        stages=producer['stages']
        state=stages['focus_view_direction_selection']['aperture']['state']
        proof[name]={'state':state,'status':row['status'],'pixels':row['pixels'],
                     'actual_rasters':row['actual_rasters'],'capture':pin(folder/name/'CAPTURE.json'),
                     'request':pin(folder/name/'TX.bin'),'public':pin(folder/name/'RX.bin')}
        assert (row['status'],row['pixels'])==expected[name] and row['exact_historical_pose_png_arrays']
    assert proof['e14']['state']=='geometry_limit'
    write(folder/'RESULT.json',{'passed':True,'proof':proof,'cases':rows,'Blender':0,'models':0,
                                 'old_density_record_sha256':DENSITY,'actual_source':base['source_sha256']})
    print(json.dumps(proof))


def run(root,mode):
    assert root.name==BATCH
    base=read(root.parent/PREVIOUS/'preflight/INSTALL_CUSTODY.json')
    assert base['source_sha256']==A_SOURCE
    if mode=='repro':
        reproduce(root,base)
        return
    candidate=read(root/'preflight/INSTALL_CUSTODY.json')
    custody={'A':base,'B':candidate}
    cases,references=inventory(root)
    folder=root/'preflight/installed_regression'
    folder.mkdir()
    pairs={}
    for i,name in enumerate(sorted(cases)):
        ordered='AB' if i%2==0 else 'BA'
        row={'order':ordered}
        for arm in ordered:
            row[arm]=run_case(folder/name/arm,cases[name],custody[arm])
        pairs[name]=row
        write(folder/name/'PAIR.json',row)
    assessment=compare(pairs,references)
    report={'passed':all(r['baseline_matches_history'] for r in assessment.values()),
            'arms':{k:v['source_sha256'] for k,v in custody.items()},
            'cases':pairs,'assessment':assessment,'historical_references':references,'processes':2*len(pairs),
            'Blender':0,'models':0,'prior_metrics_sha256':METRICS,
            'denominators':{arm:{'cases':len(pairs),
                      'completed_rasters':sum(p[arm]['actual_rasters'] for p in pairs.values()),
                      'attempted_rasters':sum(p[arm]['raster_attempts'] for p in pairs.values())} for arm in 'AB'}}
    for key in ('lost_success','lost_historical_union','recovered','false_positive','new_tool_error'):
        report[key]=sorted(k for k,v in assessment.items() if v[key])
    write(folder/'RESULT.json',report)
    print(json.dumps({k:v for k,v in report.items() if k not in {'cases','assessment','historical_references'}}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    parser.add_argument('mode',nargs='?',choices=('worker','repro'))
    parser.add_argument('site',type=Path,nargs='?')
    opts=parser.parse_args()
    if opts.mode=='worker':
        worker(opts.root,opts.site.resolve(strict=True))
    else:
        run(opts.root,opts.mode)
