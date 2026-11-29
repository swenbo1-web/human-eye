"""Paired installed stdio regressions over the 78 fixed and two prior control cases."""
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

BATCH = 'M4-NEAREST-FOCUS-OCCLUDER-EDGE-VIEW-001'
PREVIOUS = 'M4-NEAREST-FOCUS-TASK-GEOMETRY-001'
ARCHIVES = {
    'ORIGINAL_RUNTIME': (
        '9377b624bf42ddf42002de2dc512827cb80d07144126750cb0396b936613713a',
        'RAW_INDEX.json', 'e880d3fff198f5b4cc0dc617baa9b14374d17cdf14690bf583e0687792f5fb12'),
    'INDEPENDENT_SUPPLEMENT': (
        '8c7ed5a7ec800b3a9c89ab5c085448df3ce3f54764b4fa983b2b01b211a0752a',
        'INDEPENDENT_SUPPLEMENT_INDEX.json', '5a701acf239960afcb090fda2a9fb3390f9c742a782724281773713bc0158217'),
}
ARRAYS = ('color', 'depth', 'owners', 'triangle_ids', 'face_patch_offsets')
A_SOURCE = '90608258f1b6881cd2d999f97227f6326c794e4c761b3a4f467658173f169f40'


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


METRICS = '22a24eed1b8b88e6d2303362d53c9c0d9d7b09d758b77be6ac27f20344637fa9'
LIMITS = '6b2876cef7c017549d18d50173b2161dba6c24b34fc64875d4a2b9474e54c19f'
R02 = 'ed0b76fbaad5f08379d0b23971ed124ffcc3124c3aad48497702e24272344cbe'


def verified_frames(prior, fetch, producer):
    if producer is not None:
        for frame in producer['constructed_frames']:
            for attr in ('image','arrays'):
                path=Path(frame[attr+'_path']).resolve(strict=True).relative_to(prior.resolve()).as_posix()
                assert sha(fetch(path))==frame[attr+'_sha256']


def known_inputs(root, only_controls=False):
    prior=root.parent/PREVIOUS
    primary,primary_index=verified_archive(prior,'ORIGINAL_RUNTIME')
    supplement,supplement_index=verified_archive(prior,'INDEPENDENT_SUPPLEMENT')
    metrics_path=prior/'review/admin/INDEPENDENT_METRICS.json'
    assert pin(metrics_path)['sha256']==METRICS
    metrics=read(metrics_path)
    assert metrics['archived_history']['all_solved']=={'A':61,'B':62}
    result,references={},{}
    if not only_controls:
        with ZipFile(primary) as archive:
            def original(member):
                return backed(prior,archive,primary_index,member)
            rows=json.loads(original('preflight/installed_regression/RESULT.json'))
            assert rows['arms']['B']==A_SOURCE and len(rows['cases'])==78
            assert rows['new_tool_error']==rows['false_positive']==rows['lost_historical_union']==[]
            for label,pair in rows['cases'].items():
                old={}
                for arm in 'AB':
                    stem=f'preflight/installed_regression/{label}/{arm}'
                    capture=original(stem+'/CAPTURE.json')
                    public=json.loads(original(stem+'/TX.bin').splitlines()[1])
                    rx=json.loads(original(stem+'/RX.bin').splitlines()[1])
                    producers=json.loads(original(stem+'/WORK.json'))['producer']
                    row=pair[arm]
                    error=row['status']=='error'
                    assert rx['result']['isError']==error and len(producers)==int(not error)
                    assert sha(capture)==row['capture_sha256']
                    producer=None if error else producers[0]
                    verified_frames(prior,original,producer)
                    old[arm]=(capture,public,producer,row['status'],row['pixels'],row['visible_truth'],
                              row['group'],row['error'],row['actual_rasters'])
                a,b=(old[arm] for arm in 'AB')
                assert a[0]==b[0] and a[1]['params']['arguments']==b[1]['params']['arguments']
                assert a[3]!='complete' or b[3]=='complete'
                result[label]=b
                references[label]={'early_status':a[3],'direct_status':b[3],
                                   'early_pixels':a[4],'direct_pixels':b[4],
                                   'legacy_24':rows['historical_references'][label]['legacy_24'],
                                   'known_62':b[3]=='complete','suite':'historical_78'}
            assert sum(r['known_62'] for r in references.values())==62
    with ZipFile(supplement) as archive:
        def original(member):
            return backed(prior,archive,supplement_index,member)
        def independent(name):
            return original('review/admin/'+name)
        proofs=independent('LIMITS_REVIEW.json')
        assert sha(proofs)==LIMITS and json.loads(proofs)['overhang']['native_roof_faces']==[512,513]
        table=json.loads(independent('holdout_inputs/INDEX.json'))
        for label in ('g09','r02'):
            raw=independent(f'holdout_inputs/{label}.json')
            assert sha(raw)==table[label]['sha256'] and (label!='r02' or sha(raw)==R02)
            source=json.loads(raw)
            known={}
            for arm in 'AB':
                folder=f'holdout_runs/{arm}/{label}'
                tx=json.loads(independent(folder+'/REQUEST.json'))
                rx=json.loads(independent(folder+'/RESPONSE.json'))
                producer=json.loads(independent(folder+'/PRODUCER.json'))
                assert tx['params']['arguments']==source['arguments'] and not rx['result']['isError']
                verified_frames(prior,original,producer)
                known[arm]=(tx,producer,producer['facts']['focus']['sample']['selected_surface_pixels'])
            request,producer,pixels=known['B']
            capture=source['capture']
            if label=='r02':
                assert len(capture['meshes'])==21 and sum(len(o['faces']) for o in capture['meshes'])==6162
                assert pixels==0 and producer['status']=='unknown'
            else:
                assert pixels==30 and producer['status']=='complete'
            raw_capture=json.dumps(capture,allow_nan=False,separators=(',',':')).encode()
            result[label]=(raw_capture,request,producer,producer['status'],pixels,True,'additional_controls',
                           None,len(producer['constructed_frames']))
            references[label]={'early_status':known['A'][1]['status'],'direct_status':producer['status'],
                               'early_pixels':known['A'][2],'direct_pixels':pixels,
                               'legacy_24':False,'known_62':False,'suite':'additional_controls'}
    assert set(result)==set(references) and len(result)==(2 if only_controls else 80)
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


def run_case(folder, case, custody, *, archived=False):
    capture, request, old, old_status, old_pixels, visible, group, old_error, old_rasters = case
    header = {'jsonrpc':'2.0', 'id':1, 'method':'initialize', 'params':{'protocolVersion':'2025-03-26',
              'capabilities':{}, 'clientInfo':{'name':'historical-focus-replay', 'version':'1'}}}
    tx = b''.join(json.dumps(x, separators=(',', ':')).encode()+b'\n' for x in (header, dict(request,id=2)))
    if archived:
        assert (folder/'CAPTURE.json').read_bytes() == capture and (folder/'TX.bin').read_bytes() == tx
        process = read(folder/'PROCESS.json')
        assert process['exit'] == 0
        elapsed = process['window_ns']
        stdout = (folder/'RX.bin').read_bytes()
    else:
        folder.mkdir(parents=True)
        (folder/'CAPTURE.json').write_bytes(capture)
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
        stdout = host.stdout
    hello, answer = map(json.loads, stdout.splitlines())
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
    edge_samples = 0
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
        assert 'focus_occluder_edge' not in public, 'private_edge_view_evidence_disclosed'
        stages = producer['stages']
        local = stages.get('focus_view_direction_selection',{}).get('rectangular_channel',{}).get('localized_probe', {})
        edge = producer.get('focus_occluder_edge', {})
        edge_samples = producer['work'].get('focus_occluder_edge_probe_samples', 0)
        assert local.get('samples_checked', 0) + edge_samples <= 64
        assert sum(len(q['samples']) for q in edge.get('candidates', {}).values()) == edge_samples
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
            'native_png_bytes':sum(map(len,native)), 'request_bytes':len(tx), 'response_bytes':len(stdout), 'edge_probes':edge_samples, 'closed_original_reused':archived}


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
    source=known_inputs(root,only_controls=True)[0]
    output=root/'preflight/s034_reproduction'
    output.mkdir()
    actual=run_case(output/'r02',source['r02'],base)
    assert actual['status']=='unknown' and actual['pixels']==0 and actual['actual_rasters']==2
    assert actual['exact_historical_pose_png_arrays']
    producer,=read(output/'r02/WORK.json')['producer']
    assert not any(producer['stages']['focus_view_direction_selection']['votes'].values())
    write(output/'RESULT.json',{'passed':True,'historical_r02_sha256':R02,'source':base['source_sha256'],
                                'Blender':0,'models':0,'original':actual,'limits_review_sha256':LIMITS})
    print(json.dumps(actual))


def run(root,mode):
    assert root.name==BATCH
    base=read(root.parent/PREVIOUS/'preflight/INSTALL_CUSTODY.json')
    assert base['source_sha256']==A_SOURCE
    if mode=='repro':
        reproduce(root,base)
        return
    candidate=read(root/'preflight/INSTALL_CUSTODY.json')
    custody={'A':base,'B':candidate}
    cases,references=known_inputs(root)
    original=root/'preflight/installed_regression'
    folder=root/'preflight/installed_regression_final'
    folder.mkdir()
    pairs={}
    for i,name in enumerate(sorted(cases)):
        ordered='AB' if i%2==0 else 'BA'
        row={'order':ordered}
        for arm in ordered:
            closed=original/name/arm
            archived=(closed/'PROCESS.json').is_file()
            row[arm]=run_case(closed if archived else folder/name/arm, cases[name], custody[arm], archived=archived)
        (folder/name).mkdir(exist_ok=True)
        pairs[name]=row
        write(folder/name/'PAIR.json',row)
    assessment=compare(pairs,references)
    report={'passed':all(r['baseline_matches_history'] for r in assessment.values()),
            'arms':{k:v['source_sha256'] for k,v in custody.items()},
            'cases':pairs,'assessment':assessment,'historical_references':references,'processes':2*len(pairs),
            'Blender':0,'models':0,'prior_metrics_sha256':METRICS,
            'existing_closed_processes':sum(p[a]['closed_original_reused'] for p in pairs.values() for a in 'AB'),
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
