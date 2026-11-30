"""Verify original and auxiliary image parts without replacing the saved wire."""
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json

import numpy as np
from PIL import Image

SCHEMA='active-observation-focus-locator-v1'


def file_in_slot(folder,text):
    path=Path(text)
    actual=path.resolve(strict=True)
    assert path.is_absolute() and actual.is_relative_to(folder.resolve()),text
    return actual


def rgb(data):
    with Image.open(BytesIO(data)) as image:
        assert image.format=='PNG'
        return np.array(image.convert('RGB'))


def contrast_pixels(original,mask):
    target=np.zeros(mask.shape,dtype=bool)
    for l,r in (((slice(None,-1),slice(None)),(slice(1,None),slice(None))),
                ((slice(None),slice(None,-1)),(slice(None),slice(1,None)))):
        boundary=mask[l]!=mask[r]
        delta=original[l].astype(np.int32)-original[r]
        marked=boundary&((delta*delta).sum(axis=-1)>=24**2)
        target[l]|=marked&mask[l]
        target[r]|=marked&mask[r]
    return int(np.count_nonzero(target))


def verify_locator(folder,reply,producer,public,originals):
    blocks=reply['result']['content']
    packets=[(i,b64decode(b['data'],validate=True)) for i,b in enumerate(blocks) if b['type']=='image']
    assert all(blocks[i]['mimeType']=='image/png' for i,_ in packets)
    old=[originals[f['image_ref']] for f in producer['frames']]
    data=public.get('focus_locator')
    if data is None:
        assert [x for _,x in packets]==old
        return {'original_images':len(old),'original_bytes':sum(map(len,old)),'locator_images':0,'locator_bytes':0}
    assert public['status']=='complete' and len(old)==1 and len(packets)==2 and data['schema']==SCHEMA
    assert blocks[0]['type']=='text' and data['original_content_block_index']==packets[0][0]==1
    assert data['native_content_block_index']==packets[1][0]==2 and packets[0][1]==old[0]
    frame,=producer['frames']
    focus=producer['facts']['focus']
    sample=focus['sample']
    expected={'source_frame_identity':frame['frame_identity'],'source_image_ref':frame['image_ref'],
              'source_image_sha256':frame['image_sha256'],'source_arrays_sha256':frame['arrays_sha256'],
              'source_owner_mapping_identity':frame['owner_mapping_identity'],
              'source_host_binding_sha256':frame['host_binding_sha256'],
              'source_triangle_index':focus['primary_source_triangle_index']}
    assert all(data[k]==v for k,v in expected.items()) and sample['frame_identity']==frame['frame_identity']
    original_path=file_in_slot(folder,frame['image_path'])
    assert data['original_image_path']==original_path.as_posix() and data['locator_identity']!=frame['frame_identity']
    assert file_in_slot(folder,data['original_image_path']).read_bytes()==old[0]
    added=packets[1][1]
    path=file_in_slot(folder,data['image_path'])
    assert data['image_path']==path.as_posix() and path!=original_path and path.read_bytes()==added and len(added)==data['PNG_bytes']
    assert sha256(added).hexdigest()==data['image_sha256']
    npz=file_in_slot(folder,frame['arrays_path'])
    assert sha256(npz.read_bytes()).hexdigest()==frame['arrays_sha256']
    i=data['object_index']
    row=data['source_triangle_index']
    with np.load(npz,allow_pickle=False) as arrays:
        primary=(arrays['owners']==i)&(arrays['triangle_ids']==int(arrays['face_patch_offsets'][i])+row)
        primary&=np.isfinite(arrays['depth'])&(arrays['depth']>0)
    marker=sample['sampled_pixel']
    assert primary[marker['row'],marker['column']]
    base_color=rgb(old[0])
    highlight=rgb(added)
    assert base_color.shape==highlight.shape and np.array_equal((base_color!=highlight).any(axis=-1),primary)
    visible=int(primary.sum())
    contrasting=contrast_pixels(base_color,primary)
    mask_sha=sha256(primary.tobytes(order='C')).hexdigest()
    payload=(SCHEMA,{**expected,'object_index':i},mask_sha,data['image_sha256'],visible,contrasting)
    identity=sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
    assert data['mask_sha256']==mask_sha and data['locator_identity']==identity
    assert data['label']=='Visible source triangle locator (highlighted pixels)'
    assert data['scope']=='one_visible_current_evaluated_source_triangle' and '_source_array_signature' not in data
    assert visible==data['visible_source_pixels']==sample['primary_surface_pixels']>=16
    assert contrasting==data['contrasting_boundary_pixels']<4 and (primary.all() or contrast_pixels(highlight,primary)>=4)
    return {'original_images':1,'original_bytes':len(old[0]),'locator_images':1,'locator_bytes':len(added),
            'source_frame_identity':frame['frame_identity'],'identity':data['locator_identity'],
            'visible_source_pixels':visible,'original_contrast_pixels':contrasting,
            'locator_contrast_pixels':contrast_pixels(highlight,primary)}
