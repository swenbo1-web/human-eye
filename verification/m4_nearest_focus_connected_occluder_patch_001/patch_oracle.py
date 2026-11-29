"""Check independently rendered owner space and local indexed occluder lineage."""

from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations
import math

import numpy as np


def require(ok, explanation):
    if not ok:
        raise ValueError(explanation)


def world_source(mesh):
    """Keep object-local source row and each oriented world triple in order."""
    verts=mesh['vertices']
    return [[verts[i] for i in face] for face in mesh['faces']]


def indexed_edges(faces, rows):
    result={}
    for i in rows:
        for a,b in combinations(faces[i],2):
            k=tuple(sorted((a,b)))
            result.setdefault(k,[]).append(i)
    return result


def adjacent_set(seed, edges):
    candidates=set()
    todo=[seed]
    while todo:
        row=todo.pop()
        if row not in candidates:
            candidates.add(row)
            todo.extend(other for visits in edges.values() if row in visits for other in visits if other!=row)
    return sorted(candidates)


def verified_patch(mesh, seed, whole, targets, normal, guard, oracle):
    vertices=[oracle.point(v) for v in mesh['vertices']]
    highest=max(oracle.dot(v,normal) for v in targets)
    rows=[i for i in whole if all(oracle.dot(vertices[j],normal)-highest>guard for j in mesh['faces'][i])]
    require(seed in rows, 'first_frame_source_face_does_not_wholly_qualify_as_forward_patch')
    patch=adjacent_set(seed,indexed_edges(mesh['faces'],rows))
    require(set(patch)<set(whole), 'local_forward_patch_ambiguous_with_complete_occluding_component')
    vertices_used={j for i in patch for j in mesh['faces'][i]}
    gaps=[oracle.dot(vertices[j],normal)-highest for j in vertices_used]
    return patch,vertices,vertices_used,(min(gaps),max(gaps))


def strict_centres(shape,pixel,size_px):
    """Enumerate the same strict polygon lattice using exact half-plane row intervals."""
    width,height=size_px
    if len(shape)<3:
        return set()
    area=pixel.area(shape)
    require(area!=0,'nonzero_projected_source_polygon_required_for_eligible_sparse_pixels')
    orientation=1 if area>0 else -1
    bounds=[]
    for (x,y),(u,v) in zip(shape,shape[1:]+shape[:1],strict=True):
        dx,dy=u-x,v-y
        bounds.append((-orientation*dy,orientation*dx,orientation*(dy*x-dx*y)))
    ymin=max(0,math.floor(min(p[1] for p in shape)-F(1,2))+1)
    ymax=min(height-1,math.ceil(max(p[1] for p in shape)-F(1,2))-1)
    points=set()
    for row in range(ymin,ymax+1):
        yt=F(2*row+1,2)
        lo,hi=0,width-1
        for a,b,c in bounds:
            value=b*yt+c
            if a==0:
                if value<=0:
                    lo,hi=1,0
                    break
                continue
            edge=(-value/a)-F(1,2)
            if a>0:
                lo=max(lo,math.floor(edge)+1)
            else:
                hi=min(hi,math.ceil(edge)-1)
            if lo>hi:
                break
        points.update((row,col) for col in range(lo,hi+1))
    return points


def clip(poly,coordinate,sign):
    bound=1 if sign>0 else -1
    out=[]
    for a,b in zip(poly,np.roll(poly,-1,axis=0),strict=True):
        left=sign*a[coordinate]<=1
        right=sign*b[coordinate]<=1
        if left:
            out.append(a)
        if left!=right:
            out.append(a+(b-a)*((bound-a[coordinate])/(b[coordinate]-a[coordinate])))
    return np.asarray(out)


def scene_depth(capture,pose,display,selector=None):
    """Recompute actual viewport centres in all original owner and source order."""
    w,h=pose['size_px']
    z=np.full((h,w),np.inf)
    owner=np.full((h,w),-1,np.int32)
    source=np.full_like(owner,-1)
    view,proj=(np.asarray(pose[k]) for k in ('view_matrix','projection_matrix'))
    require(np.array_equal(view[3],[0,0,0,1]) and np.array_equal(proj[3],[0,0,0,1]),'raw_pose_does_not_describe_actual_orthographic_frame')
    for oi,m in enumerate(capture['meshes']):
        if not display[m['object_id']] or (selector is not None and oi!=selector[0]):
            continue
        local=np.asarray(m['vertices'])@view[:3,:3].T+view[:3,3]
        screen=local@proj[:3,:3].T+proj[:3,3]
        coords=np.column_stack((screen,-local[:,2]))
        rows=range(len(m['faces'])) if selector is None else (selector[1],)
        for seq in rows:
            poly=coords[np.asarray(m['faces'][seq])]
            if np.any(poly[:,:3].min(0)>1) or np.any(poly[:,:3].max(0)<-1):
                continue
            if np.any(np.abs(poly[:,:3])>1):
                for dimension in range(3):
                    for direction in (-1,1):
                        if len(poly):
                            poly=clip(poly,dimension,direction)
            for i in range(1,len(poly)-1):
                t=poly[[0,i,i+1]]
                ax,bx,cx=(1+t[:,0])*(w-1)/2
                ay,by,cy=(1-t[:,1])*(h-1)/2
                area=(bx-ax)*(cy-ay)-(by-ay)*(cx-ax)
                if abs(area)<=np.finfo(float).eps*max(w,h)**2*8:
                    continue
                min_x=max(0,math.floor(min(ax,bx,cx)))
                max_x=min(w-1,math.ceil(max(ax,bx,cx)))
                min_y=max(0,math.floor(min(ay,by,cy)))
                max_y=min(h-1,math.ceil(max(ay,by,cy)))
                roi=np.s_[min_y:max_y+1,min_x:max_x+1]
                px=np.arange(min_x,max_x+1)[None,:]+.5
                py=np.arange(min_y,max_y+1)[:,None]+.5
                a=((bx-px)*(cy-py)-(by-py)*(cx-px))/area
                b=((cx-px)*(ay-py)-(cy-py)*(ax-px))/area
                c=1-a-b
                distance=a*t[0,3]+b*t[1,3]+c*t[2,3]
                hits=(a>=-1e-10)&(b>=-1e-10)&(c>=-1e-10)&(distance>0)&(distance<z[roi])
                z[roi][hits]=distance[hits]
                owner[roi][hits]=oi
                source[roi][hits]=seq
    return owner,source,z


def first_image_ownership(frame, pose, capture, selected, source, display, reconcile):
    expected,rows,depth=scene_depth(capture,pose,display)
    target,_,target_z=scene_depth(capture,pose,display,(selected,source))
    mask=target==selected
    exceptions=[]
    with np.load(frame['NPZ']['path'],allow_pickle=False) as a:
        got=a['owners']
        assigned=got>=0
        native_rows=np.where(assigned,a['triangle_ids']-a['face_patch_offsets'][np.maximum(got,0)],-1)
        original_depth=a['depth']
        same=(expected==got)&(rows==native_rows)
        disagree=np.argwhere(~same)
        for y,x in disagree:
            where=int(y),int(x)
            claimed=(int(got[where]),int(native_rows[where]))
            independently=(int(expected[where]),int(rows[where]))
            exceptions.append(reconcile(where,claimed,independently,float(original_depth[where]),float(depth[where])))
        here=assigned&same
        err=float(np.abs(original_depth[here]-depth[here]).max()) if here.any() else 0.0
        require(err<1e-9,'full_scene_independent_first_depth_plane_mismatch')
        actual=(got==selected)&(native_rows==source)
        require(int(actual.sum())==frame['winning_source_pixels'] and not np.any(actual&~mask),
                'actual_first_frame_target_extent_or_owner_outside_geometric_triangle_footprint')
        minimum=np.maximum(np.maximum(target_z[mask&assigned],original_depth[mask&assigned]),1)/(1<<36)
        fg=np.zeros(mask.shape,dtype=bool)
        fg[mask&assigned]=(target_z[mask&assigned]-original_depth[mask&assigned])>minimum
        counts=Counter(zip(got[fg].tolist(),native_rows[fg].tolist(),strict=True))
        full=Counter(zip(got[assigned].tolist(),native_rows[assigned].tolist(),strict=True))
    return {'source_projection_centres':int(mask.sum()),'task_source_first_pixels':int(actual.sum()),
            'strict_first_frame_foreground_pixels':int(fg.sum()),'other_or_tied_centres':int((mask&~fg&~actual).sum()),
            'same_frame_depth_reprojection_max_gap_m':err,'numerically_reconciled_owner_addresses':exceptions,
            'all_physical_raster_owner_source_counts':[[i,j,n] for (i,j),n in sorted(full.items())],
            'actual_foreground_local_source_triangles':[
                {'object_index':i,'actual_object_name':capture['meshes'][i]['name'],'source_triangle_index':j,'pixels':n}
                for (i,j),n in sorted(counts.items())],
            'projected_actual_target_mask_sha256':sha256(np.packbits(mask).tobytes()).hexdigest()}
