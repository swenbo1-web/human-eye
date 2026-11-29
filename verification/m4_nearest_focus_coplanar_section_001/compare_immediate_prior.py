
"""Bind the k3 regression to the last admitted installation's sealed original frames."""
import argparse
import base64
import io
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np

BASE_INDEX='41ade5b0037457eedd0de80a756afe5fabe69e62adb836d1479677e6129bbce6'
BASE_ARCHIVE='77c1caf2474c48cc04c8b0ee42065545a546054f1d39d1910a8386a58d6178b1'
BASE_RUNTIME='bafe6dcead2e3bbda42b1a960f254899a909bb6cbcd481e7885ea07d56176398'
BATCH='M4-NEAREST-FOCUS-COPLANAR-SECTION-001'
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


def compare(root):
    root=root.resolve(strict=True)
    assert root.name==BATCH and not (root/'slots/B').exists()
    old=root.parent/'M4-NEAREST-FOCUS-WALL-ORDER-001'
    archive=old/'sealed/ORIGINAL_RUNTIME.zip'
    index_path=old/'sealed/RAW_INDEX.json'
    assert file_info(archive)['sha256']==BASE_ARCHIVE and file_info(index_path)['sha256']==BASE_INDEX
    index=json.loads(index_path.read_bytes())
    receipt=root/'preflight/prior_controls/RESULT.json'
    gate=root/'preflight/FROZEN_CANDIDATE.json'
    first=json.loads(receipt.read_bytes())
    frozen=json.loads(gate.read_bytes())
    old_pin={'path':str(receipt),'sha256':file_info(receipt)['sha256'],'bytes':receipt.stat().st_size}
    assert any(item==old_pin for item in frozen['inputs'])
    assert first['passed'] and first['raster_count']==26
    assert [n for n,v in first['controls'].items() if not v['PNG_and_owner_source_depth_arrays_equal']]==['k3']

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
        assert new_wire[0]['result']['_meta']['human_eye']['source_sha256']==first['runtime_source_sha256']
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
    history=root/'preflight/first_candidate_gate'
    history.mkdir(exist_ok=False)
    for path in (gate,receipt):
        assert path.resolve(strict=True).is_relative_to(root/'preflight')
        path.rename(history/path.name)
    put(history/'FAILURE.json',{'passed':False,'reason':'actual_candidate_changed_old_qualified_original_frame/k3',
         'comparison_used_older_side_channel_reference':True,'candidate_changed':False,'formal_B_started':False,
         'offline_tool_requests_during_this_comparison':0,'offline_raster_count':0,
         'gate':file_info(history/gate.name),'initial_receipt':file_info(history/receipt.name)})
    derived=deepcopy(first)
    derived['controls']['k3']['earliest_side_channel_png_arrays_equal']=False
    derived['controls']['k3']['PNG_and_owner_source_depth_arrays_equal']=True
    derived['controls']['k3']['immediate_registered_baseline_comparison']={
        'passed':True,'baseline_runtime_sha256':BASE_RUNTIME,'candidate_runtime_sha256':first['runtime_source_sha256'],
        'baseline_archive_sha256':BASE_ARCHIVE,'baseline_index_sha256':BASE_INDEX,
        'sealed_original_members':witnessed,'frames':sides,'identical_TX_and_capture':True,
        'baseline_pixels':26688,'candidate_pixels':26688,'original_receipt_sha256':old_pin['sha256']}
    put(receipt,derived)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    compare(cli.parse_args().root)
