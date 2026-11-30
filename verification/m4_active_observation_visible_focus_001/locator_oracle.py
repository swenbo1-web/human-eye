"""Recompute visible original source support and RGB boundaries from closed pixels."""

from collections import deque
from hashlib import sha256
from io import BytesIO

import numpy as np
from PIL import Image


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def opened_rgb(data):
    with Image.open(BytesIO(data)) as image:
        require(image.format=='PNG' and image.mode=='RGB' and image.size==(512,512),
                'auxiliary_or_original_is_not_the_committed_same_screen_RGB_PNG')
        return np.asarray(image).copy()


def mask_and_rgb(path,target,source):
    with np.load(path,allow_pickle=False) as d:
        finite=np.isfinite(d['depth'])&(d['depth']>0)
        mask=finite & (d['owners']==target) & (d['triangle_ids']==d['face_patch_offsets'][target]+source)
        return mask,d['color'].copy()


def boundary(mask,rgb,threshold=24):
    dim=np.zeros(mask.shape,dtype=bool)
    target_edges=0
    changed_edges=0
    contrasting_edges=0
    for axis in (0,1):
        whole=[slice(None)]*2
        start=whole.copy()
        end=whole.copy()
        start[axis]=slice(None,-1)
        end[axis]=slice(1,None)
        a,b=tuple(start),tuple(end)
        contour=mask[a]^mask[b]
        delta=rgb[a].astype(np.int32)-rgb[b].astype(np.int32)
        squared=(delta**2).sum(axis=2)
        contrasting=contour&(squared>=threshold**2)
        target_edges+=int(contour.sum())
        changed_edges+=int((contour&(squared>0)).sum())
        contrasting_edges+=int(contrasting.sum())
        dim[a]|=contrasting&mask[a]
        dim[b]|=contrasting&mask[b]
    return {'target_boundary_edges':target_edges,'RGB_changed_edges':changed_edges,'RGB_at_least_24_edges':contrasting_edges,
            'contrasting_target_boundary_pixels':int(dim.sum()),'visible_source_pixels':int(mask.sum())}


def components(mask):
    data={tuple(map(int,raw)) for raw in np.argwhere(mask)}
    found=[]
    while data:
        seed=data.pop()
        queue=deque([seed])
        n=0
        low=list(seed)
        high=list(seed)
        while queue:
            r,c=queue.popleft()
            n+=1
            low=[min(low[0],r),min(low[1],c)]
            high=[max(high[0],r),max(high[1],c)]
            for y,x in ((r-1,c),(r+1,c),(r,c-1),(r,c+1)):
                if (y,x) in data:
                    data.remove((y,x))
                    queue.append((y,x))
        found.append({'pixels':n,'row_column_bounds_inclusive':[low,high]})
    return sorted(found,key=lambda r:(-r['pixels'],r['row_column_bounds_inclusive']))


def deltas(original,auxiliary,mask):
    changed=np.any(auxiliary!=original,axis=2)
    return {'modified_total_pixels':int(changed.sum()),'modified_target_pixels':int((changed&mask).sum()),
            'modified_non_target_pixels':int((changed&~mask).sum()),
            'support_mask_sha256':sha256(np.ascontiguousarray(mask).tobytes()).hexdigest(),
            'changed_mask_sha256':sha256(np.ascontiguousarray(changed).tobytes()).hexdigest(),
            'target_four_connected_components':components(mask),'marked_four_connected_components':components(changed),
            'target_support_exactly_equals_changed':np.array_equal(changed,mask)}
