"""Replay seventeen sealed active-observation positive controls through the one installed camera candidate."""
from copy import deepcopy
from hashlib import sha256
import importlib.util
import argparse
import base64
import json
from pathlib import Path
import subprocess
import sys
import time
from zipfile import ZipFile

BATCH = 'M4-NEAREST-FOCUS-STRAIGHT-CREASE-001'
BASE_SOURCE = '0a25aaed060deafe8170a2b071246a277c83ae927fee00a29b6a2667a383e170'
SOURCES = {
    'planar_fan': {
        'batch': 'M4-NEAREST-FOCUS-PLANAR-FAN-001',
        'archive': '0cc5c907039a4e509cca98f2e166ac8a7f73d5b89022905ef6893b3d1f9bdb0b',
        'index': '1419bda23220c80c8e72a3d7a6951e4013b6df1838af1c34595c201b3542af42',
        'audit': '9d4020ab1f3c5f87c028085d35f251472f729a5eab514a92bc58d007e1c6380d',
        'audit_path': 'postflight/FORMAL_AUDIT.json',
        'runtime': '5a711d6679280464e1324142b28940aea53743a8f0f026812b70713645bc06b3',
        'cases': {'d27':3,'c21':6}, 'probes': (31,0,3,3), 'section_planes': {'d27':2,'c21':2},
    },
    'coplanar': {
        'batch': 'M4-NEAREST-FOCUS-COPLANAR-SECTION-001',
        'archive': 'abfd45cd392de8866996eadec10f87c3dd02c6d1436bf7880815582becbbe88c',
        'index': 'fbb629b1ce744e5e916f600f70da20d37927e803a4d60443e3d1032d1b42272b',
        'audit': '5ebf915f24f3b0f70f7d6c014d6495da90a8a342f02dc9ef507b0919939b12cf',
        'audit_path': 'postflight/FORMAL_AUDIT.json',
        'runtime': '8a66cb1bc4f37d574513ffeddb6e523a99c29ec2b9b46aace92aadae8626a121',
        'cases': {'j7':3,'j4':6}, 'probes': (31,0,3,3), 'section_planes': {'j7':1,'j4':5},
    },
    'wall_order': {
        'batch': 'M4-NEAREST-FOCUS-WALL-ORDER-001',
        'archive': '77c1caf2474c48cc04c8b0ee42065545a546054f1d39d1910a8386a58d6178b1',
        'index': '41ade5b0037457eedd0de80a756afe5fabe69e62adb836d1479677e6129bbce6',
        'audit': '244a7a5f277ee6a72469b2edf81074f132aca44e689fe4b62b21c2841490abf4',
        'audit_path': 'postflight/FORMAL_AUDIT.json',
        'runtime': 'bafe6dcead2e3bbda42b1a960f254899a909bb6cbcd481e7885ea07d56176398',
        'cases': {'s3':3,'s3_REVERSED':6}, 'probes': (32,0,3,0), 'side_probes':4,
    },
    'side_channel': {
        'batch': 'M4-NEAREST-FOCUS-SIDE-CHANNEL-001',
        'archive': '1d23a7d99b34b18c6b2623c15a795e8cb3beef628ebaac2f4533057da166e695',
        'index': 'c0118e85c66f85fd019c94273279bd0b1c517117752705e532d04555346094ac',
        'audit': 'aa60ce28c6b78cd90fc8cd7bddd0a0f9ff3c1255a0d1b9af4730d27023fd69f0',
        'audit_path': 'postflight/FORMAL_AUDIT.json',
        'runtime': '3348190acecba952dbd2d069cfd89ef1e86dc44613927855702eeed967681a2e',
        'cases': {'k3':3,'SIDE_ARM':6}, 'same_pose_required': False,
    },
    'oblique': {
        'batch': 'M4-NEAREST-FOCUS-OBLIQUE-CHANNEL-001',
        'archive': '84c6c9048543407e543291dd0ce7b104fd334e06a3be237cc09208d480fb0978',
        'index': 'cd503b9d291a2cf35a504bb6f4698e2dbc17b7bf83ca9180eafbfe593f5bcb65',
        'audit': '5289632982ec7b5e052322bfdfa97df689482eb7e31635134d4538c2f58ef2b8',
        'audit_path': 'postflight/FORMAL_AUDIT.json',
        'runtime': '41349db5c0d26e4534a17a5c190b6be85f14258ee610d8eea36b862efe7a2213',
        'cases': {'j3':3}, 'probes': (31,0,3,3),
    },
    'convex_channel': {
        'batch': 'M4-NEAREST-FOCUS-CHANNEL-THROAT-001',
        'archive': '27c7434a61c854e702f1d5bb5918206c473c8c2e73b338aae94c68c7ede1999a',
        'index': '56aae1b34e5309cbbd5882bc2021a7da0a2057006cf5425ad9dec069dfbe96fc',
        'audit': '0f8f76194f6e2dd0d060a87c8c50557464d7c43033403873388ea92e77ee4541',
        'audit_path': 'postflight/FORMAL_AUDIT.json',
        'runtime': '653b261864daa768339b8b21a6cf802081395bc76994362bac51c9ea83b15c67',
        'cases': {'h3':3,'SHIFTED_NARROW':6}, 'probes': (31,0,3,3),
    },
    'thick': {
        'batch': 'M4-NEAREST-FOCUS-THICK-APERTURE-001',
        'archive': '5935426b03081a6153a3ff24e2fa703e47e9cec022cfa24c61ffc7349ebf6de1',
        'index': '7bddba545b768df299d448b04d55355748cc44a9ac5c3fbc24dc8ec8a52dcf1e',
        'audit': '587dd3337acbfddad3b725d8490d801f520c4a1085723cc4250dc98d1e48bc3d',
        'runtime': BASE_SOURCE, 'cases': {'w1': 3, 'SHIFTED': 6}, 'probes': (28,0,3,0),
    },
    'thin': {
        'batch': 'M4-NEAREST-FOCUS-APERTURE-MOVE-001',
        'archive': '2a50e19ecd3cefb4348f273266ce1fefa6fc1666fcf12628984633783d964f79',
        'index': '0dc0176cd9cfd82fefd97e00b8f722918ace95f976672e1cc9fa08160f95b34f',
        'audit': '713794416cc429417dc586ff4736bb9161a9b8b2fbe443e8666368a98aa0b819',
        'runtime': 'acee5c0318e4d308a36244e28be57372b367f71e63b11978e76647f11d103736',
        'cases': {'u1':3,'u2':6,'v1':7,'v2':8}, 'probes': (33,8,0,0),
    },
}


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


def source_group(root,group,spec):
    old=root.parent/spec['batch']
    index=old/'sealed/RAW_INDEX.json'
    audit=old/spec.get('audit_path','FORMAL_AUDIT.json')
    archive=old/'sealed/ORIGINAL_RUNTIME.zip'
    assert pin(index)['sha256']==spec['index'] and pin(audit)['sha256']==spec['audit']
    assert pin(archive)['sha256']==spec['archive']
    indexed=read(index)['members']
    root_out=root/'preflight/retained_positive_controls'/group
    root_out.mkdir(exist_ok=False,parents=True)
    captures={}
    with ZipFile(archive) as z:
        def aligned(member):
            raw=z.read(member)
            assert raw==(old/member).read_bytes() and indexed[member]=={'bytes':len(raw),'sha256':digest(raw)}
            captures[member]=indexed[member]
            return raw

        (root_out/'CAPTURE.json').write_bytes(aligned('slots/B/initial_capture.json'))
        if not spec.get('same_pose_required',True):
            (root_out/'TRUTH.json').write_bytes(aligned('preflight/fixture/TRUTH.json'))
        arm=read(audit)['arms']['B']
        assert arm['runtime_source_sha256']==spec['runtime']
        for label,ordinal in spec['cases'].items():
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
        put(root_out/'PROOF.json',{'passed':True,'source_archive_sha256':spec['archive'],'source_index_sha256':spec['index'],
                                  'source_audit_sha256':spec['audit'],'indexed_members':captures,'old_source':spec['runtime']})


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



def check_side_evidence(retained, folder, label, producer, focus, images, frame):
    import numpy as np

    source=Path(__file__).resolve().parents[1]/'m4_nearest_focus_side_channel_001/grade.py'
    assert pin(source)['sha256']=='94fd0b13647877e7dcc2673d2c9d853f6db9e3f8c1d41f1252f5e382f801c38c'
    spec=importlib.util.spec_from_file_location('fixed_side_oracle',source)
    side=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(side)
    old=side.old
    case=read(retained/'TRUTH.json')['cases'][label]
    capture=read(retained/'CAPTURE.json')
    oid,target=old.named(capture,case['target'])
    _,housing=old.named(capture,case['housing'])
    winner,=case['expected_source_triangle_indices']
    sample=focus['sample']
    anchor=sample['sampled_pixel']
    check=old.audit_frame(folder,frame,capture,producer,oid,winner,anchor)
    assert check['winning_source_pixels']==sample['selected_surface_pixels']>=16
    assert len(images)==1 and images[0]==Path(check['PNG']['path']).read_bytes()
    assert sample['frame_identity']==frame['frame_identity'] and sample['image_ref']==frame['image_ref']
    direction,view,projection=old.verify_pose(frame)
    corners=old.source_triangle(target,winner)
    sections,_=side.prior.recover_channel(housing,corners)
    with np.load(check['NPZ']['path'],allow_pickle=False) as a:
        p=old.pixel_points(np.asarray([anchor['row']]),np.asarray([anchor['column']]),a['depth'],view,projection)[0]
    ray=side.ray_unblocked(old.rational_point(p),old.rational_point(direction),sections,capture,oid,winner)
    return {'actual_sections_crossed':ray['actual_sections_crossed'],
            'displayed_triangle_tests':ray['displayed_triangle_tests']}


def run_group(root,group,spec):
    import numpy as np

    retained=root/'preflight/retained_positive_controls'/group
    assert read(retained/'PROOF.json')['passed']
    custody=read(root/'preflight/INSTALL_CUSTODY.json')
    assert custody['passed'] and custody['runtime_sources']==146 and custody['source_sha256']!=BASE_SOURCE
    site=Path(custody['installation']['path']).resolve(strict=True)
    folder=root/'preflight/prior_controls'/group
    folder.mkdir(exist_ok=False,parents=True)
    messages=[{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2025-03-26',
         'capabilities':{},'clientInfo':{'name':'sealed-aperture-controls','version':'1'}}}]
    messages.extend(dict(read(retained/label/'TX.bin'),id=i) for i,label in enumerate(spec['cases'],start=2))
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
        assert [r['id'] for r in result]==list(range(1,len(spec['cases'])+2))
        assert result[0]['result']['_meta']['human_eye']['source_sha256']==custody['source_sha256']
        for label,packet,producer in zip(spec['cases'],result[1:],read(folder/'PRODUCERS.json'),strict=True):
            original=read(retained/label/'RX.bin')['result']
            current=packet['result']
            assert not current['isError']
            old_body,new_body=(json.loads(item['content'][0]['text']) for item in (original,current))
            old_focus,new_focus=(item['facts']['focus'] for item in (old_body,new_body))
            for field in ('object','region_ref','scope','primary_source_triangle_index','task_source_triangle_indices',
                          'reference','nearest_surface'):
                assert old_focus[field]==new_focus[field],(label,field)
            assert old_body['status']==new_body['status']=='complete'
            frames=producer['constructed_frames']
            assert producer['work']['raster_attempts']==len(frames)==2
            work=producer['work']
            parts=lambda result:[base64.b64decode(x['data'],validate=True) for x in result['content'] if x['type']=='image']
            equal=[]
            for i,frame in enumerate(frames,start=1):
                img=Path(frame['image_path']).resolve(strict=True)
                arrays=Path(frame['arrays_path']).resolve(strict=True)
                assert img.is_relative_to(folder) and arrays.is_relative_to(folder)
                png_same=img.read_bytes()==(retained/label/f'{i}.png').read_bytes()
                with np.load(arrays,allow_pickle=False) as a,np.load(retained/label/f'{i}.npz',allow_pickle=False) as b:
                    arr_same=all(a[key].tobytes()==b[key].tobytes() for key in ('color','depth','owners','triangle_ids','face_patch_offsets'))
                equal.append(png_same and arr_same)
            assert equal[0], (label,'first_image_or_arrays_changed')
            if not spec.get('same_pose_required',True):
                hit=check_side_evidence(retained, folder, label, producer, new_focus, parts(current), frames[-1])
                observed[label]={'PNG_and_owner_source_depth_arrays_equal':all(equal),
                    'true_pixels':new_focus['sample']['primary_surface_pixels'],'raster_count':2,
                    'same_first_frame_pixels_and_arrays':equal[0],'same_second_frame_pixels_and_arrays':equal[1],
                    'complete_current_side_ray':hit,'probe_views':work['focus_view_probe_views'],
                    'candidate_source':custody['source_sha256']}
                continue
            assert all(equal) and parts(original)==parts(current)
            assert old_focus['views']==new_focus['views']
            assert old_focus['sample']['sampled_pixel']==new_focus['sample']['sampled_pixel']
            assert work.get('focus_side_channel_probe_views',0)==spec.get('side_probes',0)
            total, thin, thick, channel = spec['probes']
            assert work.get('focus_channel_throat_probe_views',0)==channel
            assert work.get('focus_channel_throat_probe_samples',0)==64*channel
            assert work['focus_view_probe_views']==total
            assert work['focus_aperture_probe_views']==thin and work['focus_thick_aperture_probe_views']==thick
            side=producer['stages']['focus_view_direction_selection'].get('side_channel',{})
            if 'section_planes' in spec:
                throat=producer['stages']['focus_view_direction_selection']['channel_throat']
                assert throat['section_planes']==spec['section_planes'][label]
            if spec.get('side_probes'):
                assert [side[k] for k in ('projected_wall_triangles','box_checks','box_skips','cell_triangle_checks')]==[48,554,262,292]
            observed[label]={'PNG_and_owner_source_depth_arrays_equal':True,'true_pixels':new_focus['sample']['primary_surface_pixels'],
                'raster_count':2,'probe_views':total,'thin_aperture_views':thin,'thick_aperture_views':thick,
                'channel_throat_views':channel,'candidate_source':custody['source_sha256'],
                'side_probes':spec.get('side_probes',0),
                'side_wall_meters':[side[k] for k in ('projected_wall_triangles','box_checks','box_skips','cell_triangle_checks')] if side else None}
        passed=True
    finally:
        put(folder/'RESULT.json',{'passed':passed,'controls':observed,'formal_Blender':0,'models':0,'raster_count':2*len(observed),
                                  'runtime_source_sha256':custody['source_sha256'],'closed_process_exit':attempt.returncode,
                                  'input_control_pins':pin(retained/'PROOF.json'),'raw_tx':pin(folder/'TX.bin'),'raw_rx':pin(folder/'RX.bin')})
    return int(not passed)


def source(root):
    receipts={}
    for group,spec in SOURCES.items():
        source_group(root,group,spec)
        receipts[group]=pin(root/'preflight/retained_positive_controls'/group/'PROOF.json')
    put(root/'preflight/retained_positive_controls/PROOF.json',{'passed':True,'groups':receipts})


def run(root):
    location=root/'preflight/prior_controls'
    for group,spec in SOURCES.items():
        if run_group(root,group,spec):
            return 1
    sources=[read(location/group/'RESULT.json') for group in SOURCES]
    candidate=read(root/'preflight/INSTALL_CUSTODY.json')['source_sha256']
    passed=all(item['passed'] and item['closed_process_exit']==0
               and item['runtime_source_sha256']==candidate for item in sources)
    controls={name:row for part in sources for name,row in part['controls'].items()}
    if passed:
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from compare_immediate_prior import compare
        proof=compare(root,controls,candidate)
        put(location/'K3_IMMEDIATE_BASELINE.json',proof)
    put(location/'RESULT.json',{'passed':passed,'controls':controls,'formal_Blender':0,'models':0,
        'raster_count':sum(item['raster_count'] for item in sources),'runtime_source_sha256':candidate,
        'closed_process_exit':0 if passed else None,
        'groups':{group:pin(location/group/'RESULT.json') for group in SOURCES}})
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

