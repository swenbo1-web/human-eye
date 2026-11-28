"""Replay three sealed positive controls through the one installed aperture candidate."""
from copy import deepcopy
from hashlib import sha256
import argparse
import base64
import json
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile

BATCH = 'M4-NEAREST-FOCUS-APERTURE-MOVE-001'
PRIOR = 'M4-NEAREST-FOCUS-SLIT-TILT-001'
BASE_SOURCE = '55781a4828d6f7b186667cf550380b94b74d08ce040cfc7d2233f4868a34b278'
PRIOR_ARCHIVE = 'cc9642c8aff31f2c60d2c50171957680626647ace0d96036d6fd82f536aa9951'
PRIOR_INDEX = 'd32c32b7f913a44129199f8a4829b36bbd4dfa1cbc262d4274c14e2c6a49e0a3'
PRIOR_AUDIT = '4d322603172d1feb76728d54df95efc58b34adc00d1b474cced7228735936aae'
CASES = {'SLIT_NEAR_NORMAL':3,'SLIT_NEAR_TANGENT':6,'LEGACY_45':9}


def digest(raw):
    return sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def put(path, value):
    with path.open('x',encoding='utf8',newline='\n') as out:
        json.dump(value,out,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)
        out.write('\n')


def pin(path):
    b=path.read_bytes()
    return {'bytes':len(b),'sha256':digest(b)}


def source(root):
    old=root.parent/PRIOR
    index=old/'sealed/RAW_INDEX.json'
    audit=old/'FORMAL_AUDIT.json'
    archive=old/'sealed/ORIGINAL_RUNTIME.zip'
    assert pin(index)['sha256']==PRIOR_INDEX and pin(audit)['sha256']==PRIOR_AUDIT
    assert pin(archive)['sha256']==PRIOR_ARCHIVE
    indexed=read(index)['members']
    root_out=root/'preflight/retained_positive_controls'
    root_out.mkdir(exist_ok=False)
    captures={}
    with ZipFile(archive) as z:
        def aligned(member):
            raw=z.read(member)
            assert raw==(old/member).read_bytes() and indexed[member]=={'bytes':len(raw),'sha256':digest(raw)}
            captures[member]=indexed[member]
            return raw

        (root_out/'CAPTURE.json').write_bytes(aligned('slots/B/initial_capture.json'))
        arm=read(audit)['arms']['B']
        assert arm['runtime_source_sha256']==BASE_SOURCE
        for label,ordinal in CASES.items():
            target=root_out/label
            target.mkdir()
            for name in ('TX.bin','RX.bin'):
                (target/name).write_bytes(aligned(f'slots/B/wire/{ordinal:03}/{name}'))
            raw=read(target/'RX.bin')
            content=raw['result']['content']
            sample=json.loads(content[0]['text'])['facts']['focus']['sample']
            assert not raw['result']['isError'] and sample['selected_surface_pixels']>=16
            assert arm['cases'][label]['first_valid_frame']==2
            for i,item in enumerate(arm['cases'][label]['constructed_frames'],start=1):
                for kind in ('PNG','NPZ'):
                    path=Path(item[kind]['path'])
                    raw_frame=aligned(path.resolve().relative_to(old.resolve()).as_posix())
                    assert digest(raw_frame)==item[kind]['sha256']
                    (target/f'{i}.{kind.lower()}').write_bytes(raw_frame)
        put(root_out/'PROOF.json',{'passed':True,'source_archive_sha256':PRIOR_ARCHIVE,'source_index_sha256':PRIOR_INDEX,
                                  'source_audit_sha256':PRIOR_AUDIT,'indexed_members':captures,'old_source':BASE_SOURCE})


def worker(site, retained, folder):
    sys.path.insert(0,str(site))
    from human_eye_plugin.live_service import LiveSpatialService
    from human_eye_plugin.live_spatial_mcp import run_stdio_mcp_server
    from human_eye_plugin.runtime_identity import runtime_identity

    raw_capture=read(retained/'CAPTURE.json')
    try_close=[]
    producers=[]
    identity=runtime_identity()
    assert Path(sys.modules[LiveSpatialService.__module__].__file__).resolve().is_relative_to(site)

    class Host:
        def capture_scene(self):
            return deepcopy(raw_capture)

        def close(self):
            try_close.append('public_stdio_eof_closed_replay_host')

    config=folder/'config.json'
    put(config,{'schema_version':'1.0','enabled':True,'project_root':str(folder),'state_file':'state.json',
                'audit_file':'audit.jsonl','request_budget_s':30,'expected_identity':{'source_sha256':identity['source_sha256']}})
    service=LiveSpatialService(config,host=Host(),production_mode=True)
    observe=service._observe_active_observation

    def instrument(*args,**kwargs):
        result=observe(*args,**kwargs)
        producers.append(result)
        return result

    service._observe_active_observation=instrument
    try:
        run_stdio_mcp_server(service)
    finally:
        put(folder/'PRODUCERS.json',producers)
        put(folder/'CLOSED.json',try_close)


def run(root):
    import numpy as np

    retained=root/'preflight/retained_positive_controls'
    assert read(retained/'PROOF.json')['passed']
    custody=read(root/'preflight/INSTALL_CUSTODY.json')
    assert custody['passed'] and custody['runtime_sources']==146 and custody['source_sha256']!=BASE_SOURCE
    site=Path(custody['installation']['path']).resolve(strict=True)
    folder=root/'preflight/prior_controls'
    folder.mkdir(exist_ok=False)
    messages=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26',
         'capabilities':{},'clientInfo':{'name':'sealed-aperture-controls','version':'1'}}}]
    messages.extend(dict(read(retained/label/'TX.bin'),id=i) for i,label in enumerate(CASES,start=2))
    raw=b''.join(json.dumps(item,separators=(',',':'),allow_nan=False).encode()+b'\n' for item in messages)
    (folder/'TX.bin').write_bytes(raw)
    argv=[sys.executable,'-IB','-X','utf8',str(Path(__file__).resolve()),'worker',str(site),str(retained),str(folder)]
    start=time.perf_counter_ns()
    attempt=subprocess.run(argv,cwd=folder,capture_output=True,input=raw,timeout=75,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    (folder/'RX.bin').write_bytes(attempt.stdout)
    (folder/'stderr.bin').write_bytes(attempt.stderr)
    put(folder/'PROCESS.json',{'argv':argv,'started_ns':start,'closed_ns':time.perf_counter_ns(),
                               'exit':attempt.returncode})
    passed=False
    observed={}
    try:
        assert attempt.returncode==0 and read(folder/'CLOSED.json')==['public_stdio_eof_closed_replay_host']
        result=list(map(json.loads,attempt.stdout.splitlines()))
        assert [r['id'] for r in result]==[1,2,3,4]
        assert result[0]['result']['_meta']['human_eye']['source_sha256']==custody['source_sha256']
        for label,packet,producer in zip(CASES,result[1:],read(folder/'PRODUCERS.json'),strict=True):
            original=read(retained/label/'RX.bin')['result']
            current=packet['result']
            assert not current['isError']
            old_body,new_body=(json.loads(item['content'][0]['text']) for item in (original,current))
            old_focus,new_focus=(item['facts']['focus'] for item in (old_body,new_body))
            for field in ('object','region_ref','scope','primary_source_triangle_index','task_source_triangle_indices',
                          'reference','nearest_surface','views'):
                assert old_focus[field]==new_focus[field],(label,field)
            assert old_focus['sample']['sampled_pixel']==new_focus['sample']['sampled_pixel']
            assert old_body['status']==new_body['status']=='complete'
            frames=producer['constructed_frames']
            assert producer['work']['raster_attempts']==len(frames)==2
            work=producer['work']
            assert work.get('focus_aperture_probe_views',0)==0 and work.get('focus_aperture_proposals',0)==0
            parts=lambda result:[base64.b64decode(x['data'],validate=True) for x in result['content'] if x['type']=='image']
            assert parts(original)==parts(current)
            for i,frame in enumerate(frames,start=1):
                img=Path(frame['image_path']).resolve(strict=True)
                arrays=Path(frame['arrays_path']).resolve(strict=True)
                assert img.is_relative_to(folder) and arrays.is_relative_to(folder)
                assert img.read_bytes()==(retained/label/f'{i}.png').read_bytes(), (label,i)
                with np.load(arrays,allow_pickle=False) as a,np.load(retained/label/f'{i}.npz',allow_pickle=False) as b:
                    assert all(a[key].tobytes()==b[key].tobytes() for key in ('color','depth','owners','triangle_ids','face_patch_offsets'))
            initial_count=9 if label=='LEGACY_45' else 25
            assert work['focus_view_probe_views']==initial_count
            observed[label]={'PNG_and_owner_source_depth_arrays_equal':True,'true_pixels':new_focus['sample']['primary_surface_pixels'],
                'raster_count':2,'probe_views':initial_count,'aperture_views':0,'candidate_source':custody['source_sha256']}
        passed=True
    finally:
        put(folder/'RESULT.json',{'passed':passed,'controls':observed,'formal_Blender':0,'models':0,'raster_count':2*len(observed),
                                  'runtime_source_sha256':custody['source_sha256'],'closed_process_exit':attempt.returncode,
                                  'input_control_pins':pin(retained/'PROOF.json'),'raw_tx':pin(folder/'TX.bin'),'raw_rx':pin(folder/'RX.bin')})
    return int(not passed)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=('source','run','worker'))
    p.add_argument('paths',nargs='+',type=lambda x:Path(x).resolve(strict=True))
    a=p.parse_args()
    if a.phase=='worker':
        worker(*a.paths)
    else:
        root,=a.paths
        assert root.name==BATCH
        if a.phase=='source':
            source(root)
        else:
            raise SystemExit(run(root))

