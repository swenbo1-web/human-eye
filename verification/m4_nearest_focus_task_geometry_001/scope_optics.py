"""Independent orthographic first-depth raster. Input is the complete displayed capture, including excluded proposal geometry."""
from fractions import Fraction
from pathlib import Path
from hashlib import sha256
import sys

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from scope_inputs import prior
from numerical_boundaries import cut
from review_geometry import nearest,tri_xyz,tri_distance2,components

def raster(cap,pose):
    w,h=pose['size_px']
    depth=np.full((h,w),np.inf)
    owner=np.full((h,w),-1,dtype=np.int32);row=np.full_like(owner,-1)
    view=np.array(pose['view_matrix']);proj=np.array(pose['projection_matrix'])
    assert np.array_equal(view[3],[0.,0.,0.,1.]) and np.array_equal(proj[3],[0.,0.,0.,1.])
    display={v['host_id']:v['visible_get'] for v in cap['display_snapshot']['objects']}
    total=0;survived=0
    for oi,mesh in enumerate(cap['meshes']):
        if not display[mesh['object_id']]:continue
        cam=np.array(mesh['vertices'])@view[:3,:3].T+view[:3,3]
        ndc=cam@proj[:3,:3].T+proj[:3,3];points=np.c_[ndc,-cam[:,2]]
        indices=np.array(mesh['faces'],dtype=np.intp)
        if not indices.size:continue
        vertices=ndc[indices];total+=len(indices)
        keep=(vertices.min(1)<=1).all(1)&(vertices.max(1)>=-1).all(1)
        inside=(np.abs(vertices)<=1).all(axis=(1,2))
        survived+=int(keep.sum())
        for si in np.flatnonzero(keep):
            t=points[indices[si]]
            polygon=t if inside[si] else cut(t)
            for j in range(1,len(polygon)-1):
                t=polygon[[0,j,j+1]]
                ax,bx,cx=(1+t[:,0])*(w-1)/2
                ay,by,cy=(1-t[:,1])*(h-1)/2
                area=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
                if abs(area)<=np.finfo(float).eps*max(w,h)**2*8:continue
                x0,x1=max(0,int(np.floor(min(ax,bx,cx)))),min(w-1,int(np.ceil(max(ax,bx,cx))))
                y0,y1=max(0,int(np.floor(min(ay,by,cy)))),min(h-1,int(np.ceil(max(ay,by,cy))))
                if x0>x1 or y0>y1:continue
                roi=np.s_[y0:y1+1,x0:x1+1]
                x=np.arange(x0,x1+1)[None,:]+.5;y=np.arange(y0,y1+1)[:,None]+.5
                a=((bx-x)*(cy-y)-(by-y)*(cx-x))/area;b=((cx-x)*(ay-y)-(cy-y)*(ax-x))/area
                c=1-a-b
                z=a*t[0,3]+b*t[1,3]+c*t[2,3]
                wins=(a>=-1e-10)&(b>=-1e-10)&(c>=-1e-10)&(z>0)&(z<depth[roi])
                depth[roi][wins]=z[wins];owner[roi][wins]=oi;row[roi][wins]=si
    return owner,row,depth,dict(displayed_faces=total,intersecting_clip_box=survived)

def subject(cap,target):
    return next(i for i,m in enumerate(cap['meshes']) if m['name']==target)

def check_frame(cap,target,source,frame):
    oi=subject(cap,target)
    owners,rows,depth,context=raster(cap,frame['pose'])
    with Image.open(frame['image_path']) as png, np.load(frame['arrays_path'],allow_pickle=False) as a:
        raw=Path(frame['image_path']).read_bytes()
        rgb=np.asarray(png.convert('RGB'),dtype=np.int16)
        assert sha256(raw).hexdigest()==frame['image_sha256']
        assert np.array_equal(rgb,a['color'][...,:3])
        got=a['owners'];valid=got>=0
        gotrows=np.where(valid,a['triangle_ids']-a['face_patch_offsets'][np.maximum(got,0)],-1)
        mismatch=(got!=owners)|(gotrows!=rows)
        actual=(got==oi)&(gotrows==source);expected=(owners==oi)&(rows==source)
        assert np.array_equal(actual,expected),('target mask disagreement',int(np.sum(actual!=expected)))
        both=valid&(got==owners)&(gotrows==rows)
        residual=float(np.abs(a['depth'][both]-depth[both]).max()) if np.any(both) else 0
        assert residual<1e-9,('depth',residual)
        rr,cc=np.where(actual)
        # Count adjacent image edges around target-owned pixels, with a simple, explicitly specified test.
        padded=np.pad(actual,1);color=np.pad(rgb,((1,1),(1,1),(0,0)),mode='edge')
        boundaries=0;different=0
        for dy,dx in [(0,-1),(0,1),(-1,0),(1,0)]:
            interior=(rr+dy>=0)&(rr+dy<actual.shape[0])&(cc+dx>=0)&(cc+dx<actual.shape[1])
            edges=interior&~padded[1+rr+dy,1+cc+dx]
            boundaries+=int(edges.sum())
            different+=int((np.any(rgb[rr,cc]!=color[1+rr+dy,1+cc+dx],axis=1)&edges).sum())
        # Source-owner equality on other objects is diagnostic in case the native host clips a shared edge differently.
        return dict(**context,selected=int(len(rr)),target_source_row=source,mask_sha=sha256(np.packbits(actual).tobytes()).hexdigest(),
                    image_sha=frame['image_sha256'],png_bytes=len(raw),four_components=components(actual),
                    all_objects_owner_or_source_mismatches=int(mismatch.sum()),max_matching_depth_error_m=residual,
                    target_neighbor_edges=boundaries,different_RGB=different)

def native_sculpt_distance(cap,target,reference):
    # The entire sculpt is strictly inside a cubic reference. The closest boundary is its highest flat box face.
    a=cap['meshes'][subject(cap,target)];b=cap['meshes'][subject(cap,reference)]
    v=np.array(a['vertices']);rv=np.array(b['vertices'])
    lo,hi=rv.min(0),rv.max(0)
    lower=v.min(0)-lo;upper=hi-v.max(0)
    gaps=np.r_[lower,upper];assert np.all(gaps>0) and int(np.argmin(gaps))==5 and sorted(gaps)[0]<sorted(gaps)[1]
    top=np.flatnonzero(v[:,2]==v[:,2].max())
    result=(Fraction(float(hi[2]))-Fraction(float(v[:,2].max())))**2
    mesh_rows=np.flatnonzero(np.isin(np.asarray(a['faces']),top).any(1))
    box_rows=[j for j,t in enumerate(b['faces']) if np.all(rv[t,2]==hi[2])]
    assert all(any(np.all(rv[face,k]==end[k]) for end in [lo,hi] for k in range(3)) for face in b['faces'])
    deals=[(int(i),int(j)) for i in mesh_rows for j in box_rows if tri_distance2(tri_xyz(a,int(i)),tri_xyz(b,j))==result]
    assert deals
    return result,deals
