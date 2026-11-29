"""World-space checks for the actual foreground on frame one and the way visible source pixels leave a chamber."""
from collections import Counter
from hashlib import sha256
import math
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from edge_inputs import prior,subject
from scope_optics import raster

def first_foreground(cap,target,index,pose):
    oi=subject(cap,target);mesh=cap['meshes'][oi]
    reduced=dict(mesh,faces=[mesh['faces'][index]])
    cap_one=dict(cap,meshes=[reduced],display_snapshot=dict(objects=[dict(host_id=mesh['object_id'],visible_get=True)]))
    o,source,z_sparse,_=raster(cap_one,pose)
    owner,face,depth,_=raster(cap,pose)
    footprint=o==0;front=footprint&(owner>=0)&(depth<z_sparse-1e-9)
    visible=footprint&(owner==oi)&(face==index)
    counts=Counter(zip(owner[front].tolist(),face[front].tolist()))
    top=[dict(object_index=i,object_name=cap['meshes'][i]['name'],source_triangle=j,pixels=n) for (i,j),n in counts.most_common()]
    equal=footprint&~visible&~front
    return dict(target_footprint=int(footprint.sum()),target_visible=int(visible.sum()),foreground_pixels=int(front.sum()),
                other_or_tied=int(equal.sum()),foreground_rows=top), (owner,face,depth)

def coordinates(pose,owner,rows,depth,oi,si):
    r,c=np.where((owner==oi)&(rows==si))
    if not len(r):return np.empty((0,3))
    view=np.array(pose['view_matrix']);p=np.array(pose['projection_matrix'])@view
    w,h=pose['size_px']
    b=np.stack([(c+.5)*2/(w-1)-1-p[0,3],1-(r+.5)*2/(h-1)-p[1,3],-depth[r,c]-view[2,3]],axis=1)
    return b@np.linalg.inv(np.stack([p[0,:3],p[1,:3],view[2,:3]])).T

def direction(pose):
    u=np.asarray(pose['target_to_eye_unit'],dtype=float);assert np.isclose(np.linalg.norm(u),1,rtol=1e-9)
    return u

def chamber_egress(truth,pose,points):
    rot=np.asarray(truth['rotation']);local=(points-truth['origin'])@rot
    u=direction(pose)@rot
    if len(local):
        assert np.max(np.abs(local[:,2]))<1e-9
        assert np.all(local[:,:2]>=np.array([-.042,-.027])-1e-9)
        assert np.all((local[:,0]+.042)/.088+(local[:,1]+.027)/.066<=1+1e-8)
    bounds=((truth['back_edge'],truth['front_edge']),(-truth['half_width'],truth['half_width']),(truth['bottom'],truth['height']))
    ts=np.full((len(local),6),np.inf)
    for axis,pair in enumerate(bounds):
        if abs(u[axis])<1e-14:continue
        side=int(u[axis]>0)
        ts[:,2*axis+side]=(pair[side]-local[:,axis])/u[axis]
    exits=Counter(np.argmin(ts,axis=1).tolist()) if len(local) else {}
    names=['minus_x','plus_x','minus_y','plus_y','floor','roof']
    counts={names[k]:int(v) for k,v in exits.items()}
    if truth['closed']:assert not len(local)
    elif truth['shape']!='hidden_roof':assert sum(counts.values())==counts.get('plus_x',0)
    return dict(local_direction=u.tolist(),elevation_relative_degrees=math.degrees(math.asin(np.clip(u[2],-1,1))),
                actual_source_pixels=len(local),exit_planes=counts)

def native_roof(cap,target,pose,points):
    # Read the two roof rows from the native source; for this specific unmodified asset their union is exactly a rectangle.
    m=cap['meshes'][subject(cap,'M4_Far_00')]
    vs=np.array(m['vertices']);tri=vs[np.array(m['faces'][512:514])]
    lo,hi=tri.reshape(-1,3).min(0),tri.reshape(-1,3).max(0)
    assert lo.tolist()==[1.,0.,2.] and hi.tolist()==[2.,1.,2.] and len(np.unique(tri.reshape(-1,3),axis=0))==4
    u=direction(pose);counts={}
    if len(points):
        assert u[2]>0 and np.max(np.abs(points[:,2]-1.875))<1e-9
        cross=points+(hi[2]-points[:,2,None])/u[2]*u
        inside=(cross[:,0]>lo[0]+1e-9)&(cross[:,0]<hi[0]-1e-9)&(cross[:,1]>lo[1]+1e-9)&(cross[:,1]<hi[1]-1e-9)
        assert not np.any(inside)
        for axis in (0,1):
            counts['XY'[axis]+'-']=int(np.sum(cross[:,axis]<=lo[axis]+1e-9))
            counts['XY'[axis]+'+']=int(np.sum(cross[:,axis]>=hi[axis]-1e-9))
    return dict(elevation_degrees=math.degrees(math.asin(np.clip(u[2],-1,1))),
                original_roof=[512,513],actual_source_pixels=len(points),crossing_outside_edges=counts)

def add_geometry(data,truth,prod):
    target=prod['facts']['focus']['object']['object_name']
    si=prod['facts']['focus']['primary_source_triangle_index'];frames=prod['constructed_frames']
    if si is None or not frames:return {}
    cap=data['capture'];oi=subject(cap,target)
    first,first_arr=first_foreground(cap,target,si,frames[0]['pose'])
    assert frames[0]['view_name']=='SCENE'
    last=prod['frames'][0];pose=last['pose']
    arr=first_arr if last['image_sha256']==frames[0]['image_sha256'] and last['pose']==frames[0]['pose'] else raster(cap,pose)[:3]
    points=coordinates(pose,*arr,oi,si)
    out=dict(initial=first,first_png=frames[0]['image_sha256'],delivered_png=last['image_sha256'],
             delivered_direction=direction(pose).tolist(),initial_direction=direction(frames[0]['pose']).tolist())
    if truth.get('asset')=='independent_holdout':
        out['egress']=chamber_egress(truth,pose,points)
    if data['id'] in ('r02','r04'):
        out['native_roof']=native_roof(cap,target,pose,points)
    return out
