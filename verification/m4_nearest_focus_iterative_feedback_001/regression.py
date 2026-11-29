"""Replay frozen public observation cases and preserve the actual installed results."""
import argparse
import base64
from hashlib import sha256,file_digest
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
from zipfile import ZipFile

import numpy as np

BATCH = 'M4-NEAREST-FOCUS-ITERATIVE-FEEDBACK-001'
PREVIOUS = 'M4-NEAREST-FOCUS-FOREGROUND-FEEDBACK-001'
OLDER = 'M4-NEAREST-FOCUS-LOCALIZED-PROBES-001'
BASE = '8f722bbc5bddf78ac27fc2e0b8512189ad4e4a68b24db1186c0feb31af8de025'
ARCHIVE = 'bef0711ff2f85c49efb849f4b486b0e724e84afe264ffd1772c13fa58ac4a1a7'
INDEX = '088b1a66e481ce5f04e98db01616089935a73e11b8c58cdd09e789bbaed77587'
WORKER = 'preflight/regression/frozen_replay_worker.py'
WORKER_SHA = 'd8d8c3f23688a9822c8b1d647682d043ac8cccbeb129a7d6ad9a67996a6edfd7'
EARLIER = ('q61','q62','q63','q66','q67','q69','q71','q72')
DENSE = {'s82':(3,16),'s83':(6,20),'s84':(7,18)}
ARRAYS = ('color','depth','owners','triangle_ids','face_patch_offsets')


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open('x',encoding='utf8',newline='\n') as out:
        json.dump(value,out,sort_keys=True,indent=2,ensure_ascii=False)
        out.write('\n')


def digest(data):
    return sha256(data).hexdigest()


def pinned(path, sha):
    value=path.read_bytes()
    assert digest(value)==sha, path
    return value


def inventory(root, sealed):
    prior=root.parent/PREVIOUS
    current=prior/'review/admin'
    older=root.parent/OLDER/'review/admin'
    result={}
    sources=[
        (current,'holdout','a545d95f8e1c8d6131b053e90edbfeb2d3fa3ca59c8890dfc2a36c96d7a227d4',
         'a768b6786fed609107c323407589487991848f9dac37a870b741dcdb550bb2d7',
         '0e37eaa5a0e4873fc69b3248e1e3814b15d828a775003f58b3d06a3f20705c10'),
        (current/'limits','limit','a3f9a81a8784f24a9c7cb7af9d76a86b1796ad6049a26d98e35ca8a55c976ef1',
         'ad1950b2a859d671daf7f334a576c08b471b17b9b4002f2ca97c18d6e8910327',
         'f4ac8d58d3b5157140c4626337ed2357911ef4baad4de9a987ec535c69f0870b'),
        (older,'earlier',None,'f634cd6923bf9af7677c6d04ba99b9475cb0d08176dbe7a9a170b81b607a1e4a',None),
    ]
    for folder,group,inputs,review,cal in sources:
        score=json.loads(pinned(folder/'B_REVIEW.json',review))
        stamps=json.loads(pinned(folder/'holdout_inputs/INDEX.json',inputs)) if inputs else {}
        truth=json.loads(pinned(folder/'CAL_REVIEW.json',cal)) if cal else {}
        for label in EARLIER if group=='earlier' else sorted(score):
            case=folder/'holdout_inputs'/f'{label}.json'
            raw=pinned(case,stamps[label]['sha256']) if stamps else case.read_bytes()
            packet=json.loads(raw)
            saved=folder/'holdout_runs/B'/label
            request=read(saved/'REQUEST.json')
            assert request['params']['arguments']==packet['arguments']
            producer=read(saved/'PRODUCER.json')
            for original, ref in zip(producer['constructed_frames'],score[label]['frames'],strict=True):
                pinned(Path(original['image_path']),ref['png_sha256'])
                pinned(Path(original['arrays_path']),ref['npz_sha256'])
            result[label]=(group,packet['capture'],request,producer,score[label]['pixels'],
                           truth[label]['visible'] if truth else True,digest(raw))
    scene=json.loads(sealed('slots/B/initial_capture.json'))
    for label,(index,pixels) in DENSE.items():
        request=json.loads(sealed(f'slots/B/wire/{index:03d}/TX.bin'))
        producer=json.loads(sealed(f'slots/B/cases/{label}/PRODUCER.json'))
        result[label]=('dense',scene,request,producer,pixels,True,digest(sealed('slots/B/initial_capture.json')))
    assert len(result)==30
    return result


def check_frames(folder, producer, content):
    focus=producer['facts']['focus']
    name=focus['object']['object_index']
    source=focus['primary_source_triangle_index']
    frames=[]
    raw_images={}
    for frame in producer['constructed_frames']:
        png,npz=(Path(frame[k]).resolve(strict=True) for k in ('image_path','arrays_path'))
        assert png.is_relative_to(folder) and npz.is_relative_to(folder)
        color=pinned(png,frame['image_sha256'])
        pinned(npz,frame['arrays_sha256'])
        raw_images[frame['image_ref']]=color
        with np.load(npz,allow_pickle=False) as rows:
            selected=(rows['owners']==name)&(rows['triangle_ids']==rows['face_patch_offsets'][name]+source)
            assert np.isfinite(rows['depth'][selected]).all()
            frames.append({'view':frame['view_name'],'pixels':int(selected.sum()),'png_sha256':digest(color)})
            sample=focus.get('sample')
            if sample and sample['image_ref']==frame['image_ref']:
                assert sample['selected_surface_pixels']==int(selected.sum())
                pixel=sample.get('sampled_pixel')
                if pixel:
                    assert selected[pixel['row'],pixel['column']] and pixel['source_triangle_index']==source
    actual=[base64.b64decode(x['data'],validate=True) for x in content if x['type']=='image']
    assert actual==[raw_images[f['image_ref']] for f in producer['frames']]
    assert 1<=len(frames)<=2 and len(frames)==producer['work']['raster_attempts']
    return frames


def run_case(folder, case, custody, worker):
    group,source,request,old,prior_pixels,visible,source_sha=case
    folder.mkdir(parents=True,exist_ok=False)
    retained=folder/'source';retained.mkdir()
    write(retained/'CAPTURE.json',source)
    init={'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26',
          'capabilities':{},'clientInfo':{'name':'frozen-compatibility','version':'1'}}}
    tx=b''.join(json.dumps(o,separators=(',',':'),allow_nan=False).encode()+b'\n'
                for o in (init,dict(request,id=2)))
    (folder/'TX.bin').write_bytes(tx)
    argv=[sys.executable,'-IB','-X','utf8',str(worker),'worker',custody['installation']['path'],
          str(retained),str(folder)]
    start=perf_counter_ns()
    p=subprocess.run(argv,cwd=folder,input=tx,capture_output=True,timeout=75,
                     creationflags=subprocess.CREATE_NO_WINDOW)
    elapsed=perf_counter_ns()-start
    (folder/'RX.bin').write_bytes(p.stdout)
    (folder/'STDERR.bin').write_bytes(p.stderr)
    write(folder/'PROCESS.json',{'exit':p.returncode,'window_ns':elapsed})
    assert p.returncode==0 and read(folder/'CLOSED.json')==['public_stdio_eof_closed_replay_host']
    accept,answer=map(json.loads,p.stdout.splitlines())
    assert accept['id']==1 and accept['result']['_meta']['human_eye']['source_sha256']==custody['source_sha256']
    assert answer['id']==2 and not answer['result']['isError']
    produced,=read(folder/'PRODUCERS.json')
    content=answer['result']['content']
    frames=check_frames(folder,produced,content)
    focus=produced['facts']['focus']; old_focus=old['facts']['focus']
    assert focus['nearest_surface']==old_focus['nearest_surface']
    assert focus['primary_source_triangle_index']==old_focus['primary_source_triangle_index']
    pixels=focus['sample']['selected_surface_pixels']
    qualified=produced['status']=='complete'
    assert qualified==(pixels>=16)
    assert not qualified or visible
    original=old['constructed_frames']
    first,second=produced['constructed_frames'],original
    same_frames=len(first)==len(second) and all(a['pose']==b['pose'] and a['image_sha256']==b['image_sha256']
                                               for a,b in zip(first,second))
    same_arrays=False
    if same_frames:
        same_arrays=True
        for a,b in zip(first,second):
            with np.load(a['arrays_path'],allow_pickle=False) as x,np.load(b['arrays_path'],allow_pickle=False) as y:
                same_arrays &= all((x[k].shape,x[k].dtype,x[k].tobytes())==
                                   (y[k].shape,y[k].dtype,y[k].tobytes()) for k in ARRAYS)
    stage=produced['stages']
    return {'group':group,'prior_pixels':prior_pixels,'pixels':pixels,'visible_truth':visible,
            'qualified':qualified,'source_input_sha256':source_sha,'actual_rasters':len(frames),
            'same_pose_png_depth_owners_source':same_frames and same_arrays,'frames':frames,'worker_exit':0,
            'service_ns':stage['service_total']['elapsed_ns'],'process_window_ns':elapsed,
            'prior_service_ns':old['stages']['service_total']['elapsed_ns'],
            'feedback_used':bool(stage.get('focus_view_direction_selection',{}).get('rectangular_channel',{})
                .get('localized_probe',{}).get('foreground_feedback',{}).get('batches'))}


def run(root,phase):
    assert root.name==BATCH
    prior=root.parent/PREVIOUS
    archive_path=prior/'sealed/ORIGINAL_RUNTIME.zip'
    with archive_path.open('rb') as stream:
        assert file_digest(stream,'sha256').hexdigest()==ARCHIVE
    hashes=json.loads(pinned(prior/'sealed/RAW_INDEX.json',INDEX))['members']
    folder=root/'preflight'/{'baseline':'baseline_regression_sanity','candidate':'regression','timing':'interleaved_timing'}[phase]
    folder.mkdir(exist_ok=False)
    worker=folder/'frozen_replay_worker.py'
    with ZipFile(archive_path) as archive:
        def sealed(member):
            raw=archive.read(member)
            assert hashes[member]=={'bytes':len(raw),'sha256':digest(raw)}
            assert (prior/member).read_bytes()==raw
            return raw
        raw=sealed(WORKER);assert digest(raw)==WORKER_SHA
        worker.write_bytes(raw)
        cases=inventory(root,sealed)
    baseline=read(prior/'preflight/INSTALL_CUSTODY.json')
    assert baseline['source_sha256']==BASE
    if phase=='timing':
        candidate=read(root/'preflight/INSTALL_CUSTODY.json')
        pairs={}
        for label,order in [('a12','AB'),('a12','BA'),('a12','AB'),('face_limit','BA'),('owner_limit','AB')]:
            key=f'{len(pairs)+1:02d}-{label}'
            pairs[key]={'order':order,'case':label}
            for arm in order:
                pairs[key][arm]=run_case(folder/key/arm,cases[label],baseline if arm=='A' else candidate,worker)
        write(folder/'RESULT.json',{'passed':True,'zero_Blender':True,'zero_models':True,
              'cold_stdio_processes':10,'actual_rasters':sum(p[a]['actual_rasters'] for p in pairs.values() for a in 'AB'),
              'pairs':pairs})
        return
    custody=baseline if phase=='baseline' else read(root/'preflight/INSTALL_CUSTODY.json')
    result={label:run_case(folder/label,case,custody,worker) for label,case in cases.items()}
    if phase=='baseline':
        assert all(row['pixels']==row['prior_pixels'] and row['same_pose_png_depth_owners_source']
                   for row in result.values())
    write(folder/'RESULT.json',{'passed':True,'zero_Blender':True,'zero_models':True,
          'runtime_source_sha256':custody['source_sha256'],'cases':result,
          'raster_count':sum(row['actual_rasters'] for row in result.values()),
          'previous_success_retained':sum(row['prior_pixels']>=16 and row['qualified'] for row in result.values()),
          'previous_success_total':sum(row['prior_pixels']>=16 for row in result.values()),
          'baseline_index_sha256':INDEX,'baseline_archive_sha256':ARCHIVE,'worker_sha256':WORKER_SHA})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=lambda p:Path(p).resolve(strict=True))
    p.add_argument('phase',choices=('baseline','candidate','timing'))
    a=p.parse_args();run(a.root,a.phase)
