"""Source-row, exact nearest-surface and actual-image checks independent of selection."""

from collections import defaultdict
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations, product
import json

import numpy as np


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def point(p):
    return tuple(F(x) for x in p)


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b,strict=True))


def shift(a,b,t):
    return tuple(x+t*y for x,y in zip(a,b,strict=True))


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def norm_sq(a):
    return dot(a,a)


def triangle(mesh,row):
    return tuple(point(mesh['vertices'][i]) for i in mesh['faces'][row])


def inside(p,tri):
    a,b,c=tri
    n=cross(sub(b,a),sub(c,a))
    return norm_sq(n)>0 and dot(sub(p,a),n)==0 and all(
        dot(cross(sub(y,x),sub(p,x)),n)>=0 for x,y in zip(tri,tri[1:]+tri[:1],strict=True))


def point_segment_sq(p,x,y):
    v=sub(y,x)
    t=min(F(1),max(F(0),dot(sub(p,x),v)/norm_sq(v))) if norm_sq(v) else F(0)
    return norm_sq(sub(p,shift(x,v,t)))


def point_triangle_sq(p, tri):
    n=cross(sub(tri[1],tri[0]),sub(tri[2],tri[0]))
    q=shift(p,n,-dot(n,sub(p,tri[0]))/norm_sq(n)) if norm_sq(n) else p
    if inside(q,tri):
        return norm_sq(sub(p,q))
    return min(point_segment_sq(p,a,b) for a,b in combinations(tri,2))


def crossing(a,b,tri):
    n=cross(sub(tri[1],tri[0]),sub(tri[2],tri[0]))
    dv=sub(b,a)
    slope=dot(n,dv)
    if not slope:
        return False
    t=dot(n,sub(tri[0],a))/slope
    return 0<=t<=1 and inside(shift(a,dv,t),tri)


def segment_sq(a,b,c,d):
    u,v,w=sub(b,a),sub(d,c),sub(a,c)
    uu,vv,uv=norm_sq(u),norm_sq(v),dot(u,v)
    determinant=uu*vv-uv*uv
    if determinant:
        uw,vw=dot(u,w),dot(v,w)
        x=(uv*vw-vv*uw)/determinant
        y=(uu*vw-uv*uw)/determinant
        if 0<=x<=1 and 0<=y<=1:
            return norm_sq(sub(shift(a,u,x),shift(c,v,y)))
    return min(point_segment_sq(a,c,d),point_segment_sq(b,c,d),point_segment_sq(c,a,b),point_segment_sq(d,a,b))


def triangle_sq(a,b):
    if any(crossing(x,y,b) for x,y in combinations(a,2)) or any(crossing(x,y,a) for x,y in combinations(b,2)):
        return F(0)
    return min(*(point_triangle_sq(x,b) for x in a),*(point_triangle_sq(x,a) for x in b),
               *(segment_sq(*x,*y) for x,y in product(combinations(a,2),combinations(b,2))))


def exact_nearest(a,b):
    pieces=[triangle(a,i) for i in range(len(a['faces']))]
    gauges=[triangle(b,j) for j in range(len(b['faces']))]
    pairs=[(triangle_sq(x,y),i,j) for (i,x),(j,y) in product(enumerate(pieces),enumerate(gauges))]
    d=min(row[0] for row in pairs)
    return d,{(i,j) for gap,i,j in pairs if gap==d}


def object_id(name):
    compact=json.dumps(['',name],sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
    return 'blender:'+sha256(compact).hexdigest()


def scene_binding(capture, authored, display, label):
    """Verify captured order and map only authored annotations by current stable ID."""
    frozen={n['name']:n for n in authored['objects']}
    rows=capture['meshes']
    names=[r['name'] for r in rows]
    actual_ids=[r['object_id'] for r in rows]
    expected_ids=[object_id(n) for n in names]
    require(len(frozen)==len(authored['objects'])==len(set(names))==len(names)
            and set(frozen)==set(names),'native_order_duplicate_missing_or_foreign_name/'+label)
    require(actual_ids==expected_ids==sorted(set(actual_ids)) and set(display)==set(actual_ids)
            and set(capture['host_identity']['object_instances'])==set(actual_ids),
            'native_capture_not_original_stock_stable_local_ordinal_and_display/'+label)
    for row in rows:
        item=frozen[row['name']]
        geo=item['evaluated']
        require(row['vertices']==geo['vertices_world'] and row['faces']==geo['triangles']
                and display[row['object_id']]==item['visible'], 'native_order_same_name_changed_source_or_visibility/'+label)
    return [{'object_index':i,'object_name':r['name'],'object_id':r['object_id'],'source_rows':len(r['faces'])}
            for i,r in enumerate(rows)]


def persistent_capture(capture):
    display=capture['display_snapshot']
    return {'unit':capture['unit'],'source':capture['source'],'coordinate_frame':capture['coordinate_frame'],
            'meshes':capture['meshes'],
            'visibility':[{k:v for k,v in row.items() if k!='instance_id'} for row in display['objects']],
            'view_layer_name':display['view_layer']['name'],'display_status':display['status']}


def persistent_sha(capture):
    return sha256(json.dumps(persistent_capture(capture),sort_keys=True,separators=(',',':'),
                             ensure_ascii=True,allow_nan=False).encode()).hexdigest()


def box_closed(mesh, rows):
    ids={v for i in rows for v in mesh['faces'][i]}
    vertices=[point(mesh['vertices'][i]) for i in ids]
    bounds=tuple(zip(*(tuple(map(fn,zip(*vertices,strict=True))) for fn in (min,max)),strict=True))
    corners=set(product(*bounds))
    require(len(ids)==len(corners)==8 and set(vertices)==corners and len(rows)==12,
            'authored_cage_or_solid_does_not_have_eight_actual_box_corners')
    planes=defaultdict(list)
    incidence=defaultdict(list)
    for r in rows:
        face=mesh['faces'][r]
        a,b,c=triangle(mesh,r)
        supported=[(axis,k) for axis,(lo,hi) in enumerate(bounds) for k in (lo,hi) if a[axis]==b[axis]==c[axis]==k]
        require(len(supported)==1 and norm_sq(cross(sub(b,a),sub(c,a)))>0,'actual_closed_box_face_not_on_its_own_panel')
        planes[supported[0]].append(set(face))
        for i,j in zip(face,face[1:]+face[:1],strict=True):
            incidence[tuple(sorted((i,j)))].append((i,j))
    # The actual raster is two-sided. Prove each plane is completely tiled
    # regardless of the winding of the original selected lower face.
    require(len(incidence)==18 and all(len(v)==2 for v in incidence.values())
            and len(planes)==6 and all(len(f)==2 and len(f[0]|f[1])==4 and len(f[0]&f[1])==2 for f in planes.values()),
            'actual_occlusion_shell_not_complete_closed_boundary')
    for (axis,_),faces in planes.items():
        i,j=faces[0]&faces[1]
        require(all(mesh['vertices'][i][d]!=mesh['vertices'][j][d] for d in range(3) if d!=axis),
                'actual_occlusion_panel_shared_edge_is_not_its_internal_diagonal')
    return bounds


def component_of(mesh,seed):
    """Use actual indexed shared edges and retain every incidence including seams."""
    incidence=defaultdict(list)
    for row,tri in enumerate(mesh['faces']):
        for a,b in zip(tri,tri[1:]+tri[:1],strict=True):
            if a!=b:
                incidence[tuple(sorted((a,b)))].append((row,a,b))
    neighbors=defaultdict(set)
    for entries in incidence.values():
        ids={row for row,_,_ in entries}
        for row in ids:
            neighbors[row].update(ids-{row})
    result=set()
    pending=[seed]
    while pending:
        r=pending.pop()
        if r not in result:
            result.add(r)
            pending.extend(neighbors[r]-result)
    return sorted(result),incidence


def actual_edge_support(mesh,indices,component,edge_axis,normal):
    pair=tuple(indices)
    require(len(pair)==2 and pair[0]!=pair[1], 'invalid_actual_source_indexed_edge')
    points=[point(v) for v in mesh['vertices']]
    a,b=(points[i] for i in pair)
    n,t=point(normal),point(edge_axis)
    require(norm_sq(t)>0 and abs(float(dot(t,n)))<2e-12 and abs(float(dot(sub(b,a),t)))<2e-10,
            'actual_contour_outward_direction_not_perpendicular_to_current_indexed_edge')
    used={idx for row in component for idx in mesh['faces'][row]}
    support=dot(a,t)
    depth=[dot(points[i],n) for i in used]
    inward=[support-dot(points[i],t) for i in used-set(pair)]
    require(inward and min(inward)>F(-1,10**9) and max(inward)>F(1,10**8),
            'projected_triangle_seam_or_non_exterior_edge_claimed_as_occluder_contour')
    incident=[row for row in component if set(pair)<=set(mesh['faces'][row])]
    require(incident and len(incident)<=2, 'edge_not_a_current_supported_boundary_or_silhouette')
    if len(incident)==2:
        normals=[]
        for row in incident:
            face=triangle(mesh,row)
            normals.append(cross(sub(face[1],face[0]),sub(face[2],face[0])))
        require(norm_sq(cross(*normals))>0,'coplanar_internal_edge_claimed_as_true_occluding_contour')
    return {'current_incident_source_rows':incident,'actual_component_vertex_count':len(used),
            'exact_support_projection':str(support),'exact_component_front_range':[str(min(depth)),str(max(depth))]}


def validate_frame_pixels(checked, pose, capture, selected, source, display, exact):
    """Re-evaluate all claimed source pixels against all original displayed faces."""
    with np.load(checked['NPZ']['path'],allow_pickle=False) as frame:
        pixels=(frame['owners']==selected)&(frame['triangle_ids']==frame['face_patch_offsets'][selected]+source)
        iy,ix=np.nonzero(pixels)
        raw_depth=frame['depth'][iy,ix].copy()
    require(len(iy)==checked['winning_source_pixels'],'actual_full_array_source_count_changed')
    if not len(iy):
        return {'source_pixels_recomputed':0,'independently_competing_displayed_faces':0,'numeric_source_edges':[]}
    width,height=pose['size_px']
    vm=np.asarray(pose['view_matrix'])
    pm=np.asarray(pose['projection_matrix'])
    centers=np.column_stack((ix+.5,iy+.5))
    screen_low,screen_high=centers.min(axis=0),centers.max(axis=0)
    front=np.repeat(np.inf,len(iy))
    winner=np.full((len(iy),2),-1,dtype=np.int64)
    tested=0
    all_faces=0
    for owner,mesh in enumerate(capture['meshes']):
        if not display[mesh['object_id']]:
            continue
        verts=np.column_stack((mesh['vertices'],np.ones(len(mesh['vertices']))))
        camera=verts@vm.T
        clip=camera@pm.T
        require(np.isfinite(clip).all() and np.all(clip[:,3]==1), 'final_original_camera_not_affine_complete_scene')
        projection=np.column_stack(((clip[:,0]+1)*(width-1)/2,(1-clip[:,1])*(height-1)/2,clip[:,2],-camera[:,2]))
        faces=projection[np.asarray(mesh['faces'],dtype=np.int64)]
        all_faces+=len(faces)
        lows=faces[:,:,:2].min(axis=1)
        highs=faces[:,:,:2].max(axis=1)
        candidates=np.flatnonzero((lows<=screen_high+2e-10).all(axis=1)&(highs>=screen_low-2e-10).all(axis=1))
        for row in candidates:
            a,b,c=faces[row]
            ab,ac=(b-a)[:2],(c-a)[:2]
            det=ab[0]*ac[1]-ab[1]*ac[0]
            if abs(det)<=1e-15:
                continue
            possible=np.flatnonzero((centers>=lows[row]-2e-10).all(axis=1)&(centers<=highs[row]+2e-10).all(axis=1))
            if not len(possible):
                continue
            tested+=1
            x,y=(centers[possible]-a[:2]).T
            u=(x*ac[1]-y*ac[0])/det
            v=(ab[0]*y-ab[1]*x)/det
            clip=a[2]+u*(b[2]-a[2])+v*(c[2]-a[2])
            distance=a[3]+u*(b[3]-a[3])+v*(c[3]-a[3])
            mask=(u>=0)&(v>=0)&(u+v<=1)&(clip>=-1)&(clip<=1)&(distance>0)&(distance<front[possible])
            local=possible[mask]
            front[local]=distance[mask]
            winner[local]=(owner,row)
    divergent=np.flatnonzero((winner[:,0]!=selected)|(winner[:,1]!=source)|
                             ~np.isclose(front,raw_depth,rtol=0,atol=5e-10))
    edges=[]
    for index in divergent:
        at=int(iy[index]),int(ix[index])
        edges.append(exact(at,float(raw_depth[index])))
    return {'source_pixels_recomputed':len(iy),'independently_competing_displayed_faces':all_faces,
            'actual_face_bounds_overlapping_mask':tested,'numeric_source_edges':edges}
