
"""Bind the k3 regression to the immediate base installation's sealed original frames."""
import base64
import io
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

BASE_INDEX='fbb629b1ce744e5e916f600f70da20d37927e803a4d60443e3d1032d1b42272b'
BASE_ARCHIVE='abfd45cd392de8866996eadec10f87c3dd02c6d1436bf7880815582becbbe88c'
BASE_RUNTIME='8a66cb1bc4f37d574513ffeddb6e523a99c29ec2b9b46aace92aadae8626a121'
BATCH='M4-NEAREST-FOCUS-PLANAR-FAN-001'
ARRAYS=('color','depth','owners','triangle_ids','face_patch_offsets')
PATH='preflight/prior_controls/side_channel'
CAPTURE='preflight/retained_positive_controls/side_channel/CAPTURE.json'


def hash_bytes(raw):
    return sha256(raw).hexdigest()


def file_info(path):
    raw=path.read_bytes()
    return {'sha256':hash_bytes(raw),'bytes':len(raw)}


def put(path,obj):
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(obj,f,ensure_ascii=False,sort_keys=True,indent=2)
        f.write('\n')


def compare(root, controls, runtime):
    root=root.resolve(strict=True)
    assert root.name==BATCH and not (root/'slots/B').exists()
    old=root.parent/'M4-NEAREST-FOCUS-COPLANAR-SECTION-001'
    archive=old/'sealed/ORIGINAL_RUNTIME.zip'
    index_path=old/'sealed/RAW_INDEX.json'
    assert file_info(archive)['sha256']==BASE_ARCHIVE and file_info(index_path)['sha256']==BASE_INDEX
    index=json.loads(index_path.read_bytes())
    assert [k for k,v in controls.items() if not v['PNG_and_owner_source_depth_arrays_equal']]==['k3']
    witnessed={}
    with ZipFile(archive) as z:
        def sealed(member):
            raw=z.read(member)
            assert {'bytes':len(raw),'sha256':hash_bytes(raw)}==index['members'][member]
            assert (old/member).read_bytes()==raw
            witnessed[member]=index['members'][member]
            return raw
        assert (root/CAPTURE).read_bytes()==sealed(CAPTURE)
        assert (root/PATH/'TX.bin').read_bytes()==sealed(f'{PATH}/TX.bin')
        old_wire=[json.loads(x) for x in sealed(f'{PATH}/RX.bin').splitlines()]
        new_wire=[json.loads(x) for x in (root/PATH/'RX.bin').read_bytes().splitlines()]
        assert old_wire[0]['result']['_meta']['human_eye']['source_sha256']==BASE_RUNTIME
        assert new_wire[0]['result']['_meta']['human_eye']['source_sha256']==runtime
        assert json.loads(sealed(f'{PATH}/PROCESS.json'))['exit']==0
        assert json.loads((root/PATH/'PROCESS.json').read_bytes())['exit']==0
        old_prod=json.loads(sealed(f'{PATH}/PRODUCERS.json'))[0]
        new_prod=json.loads((root/PATH/'PRODUCERS.json').read_bytes())[0]
        for current,payload in ((old_prod,old_wire[1]),(new_prod,new_wire[1])):
            returned=json.loads(payload['result']['content'][0]['text'])
            assert payload['id']==2 and not payload['result']['isError']
            assert current['status']==returned['status']=='complete'
            assert returned['facts']['focus']['sample']['selected_surface_pixels']==26688
            assert len(current['constructed_frames'])==2
            assert current['frames']==[current['constructed_frames'][1]]
        sides=[]
        for a,b in zip(old_prod['constructed_frames'],new_prod['constructed_frames'],strict=True):
            assert a['pose']==b['pose'] and a['view_name']==b['view_name']
            png=sealed(Path(a['image_path']).resolve(strict=True).relative_to(old.resolve(strict=True)).as_posix())
            npz=sealed(Path(a['arrays_path']).resolve(strict=True).relative_to(old.resolve(strict=True)).as_posix())
            p=Path(b['image_path']).resolve(strict=True)
            q=Path(b['arrays_path']).resolve(strict=True)
            assert p.is_relative_to(root/PATH) and q.is_relative_to(root/PATH)
            assert p.read_bytes()==png and hash_bytes(png)==a['image_sha256']==b['image_sha256']
            assert hash_bytes(npz)==a['arrays_sha256'] and file_info(q)['sha256']==b['arrays_sha256']
            with np.load(io.BytesIO(npz),allow_pickle=False) as x,np.load(q,allow_pickle=False) as y:
                assert all(x[name].shape==y[name].shape and x[name].dtype==y[name].dtype and
                           x[name].tobytes()==y[name].tobytes() for name in ARRAYS)
            sides.append({'view':b['view_name'],'png_sha256':hash_bytes(png),'candidate_npz_sha256':b['arrays_sha256'],
                          'baseline_npz_sha256':a['arrays_sha256'],'identical_arrays':list(ARRAYS)})
        for wire in (old_wire,new_wire):
            image,=(base64.b64decode(row['data'],validate=True) for row in wire[1]['result']['content'] if row['type']=='image')
            assert hash_bytes(image)==sides[1]['png_sha256']
    proof={
        'passed':True,'baseline_runtime_sha256':BASE_RUNTIME,'candidate_runtime_sha256':runtime,
        'baseline_archive_sha256':BASE_ARCHIVE,'baseline_index_sha256':BASE_INDEX,
        'sealed_original_members':witnessed,'frames':sides,'identical_TX_and_capture':True,
        'baseline_pixels':26688,'candidate_pixels':26688}
    controls['k3']['earliest_side_channel_png_arrays_equal']=False
    controls['k3']['PNG_and_owner_source_depth_arrays_equal']=True
    controls['k3']['immediate_registered_baseline_comparison']=proof
    return proof
