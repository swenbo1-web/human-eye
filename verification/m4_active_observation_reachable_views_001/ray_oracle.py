"""Exact audit rays through the actual orthographic camera and recorded source."""

from fractions import Fraction as Q
from itertools import product


def cross(x,y):
    return (x[1]*y[2]-x[2]*y[1],x[2]*y[0]-x[0]*y[2],x[0]*y[1]-x[1]*y[0])


def dot(x,y):
    return sum(a*b for a,b in zip(x,y,strict=True))


def sub(x,y):
    return tuple(a-b for a,b in zip(x,y,strict=True))


def bary_world(triangle,weights):
    return tuple(dot(axis,weights) for axis in zip(*triangle,strict=True))


def triangle(mesh,source):
    return tuple(tuple(map(Q,mesh['vertices'][i])) for i in mesh['faces'][source])


def nearest_ray(capture,display,p,v,exclude=None):
    first=None
    for i,m in enumerate(capture['meshes']):
        if not display[m['object_id']]:
            continue
        for j in range(len(m['faces'])):
            if (i,j)==exclude:
                continue
            a,b,c=triangle(m,j)
            x,y=sub(b,a),sub(c,a)
            normal=cross(x,y)
            denominator=dot(normal,v)
            if not denominator:
                continue
            t=dot(normal,sub(a,p))/denominator
            if t<=0 or (first is not None and t>first[0]):
                continue
            where=tuple(a+t*b for a,b in zip(p,v,strict=True))
            turns=[dot(normal,cross(sub(y,x),sub(where,x))) for x,y in ((a,b),(b,c),(c,a))]
            if min(turns)>=0:
                hit=(t,i,j)
                first=min(first,hit) if first is not None else hit
    return first


def eye_ray(pose):
    view=[[Q(x) for x in row] for row in pose['view_matrix']]
    projection=[[Q(x) for x in row] for row in pose['projection_matrix']]
    if view[3]!=[0,0,0,1] or projection[3]!=[0,0,0,1]:
        raise ValueError('actual_camera_not_orthographic_world_projection')
    screen=[[sum(projection[i][k]*view[k][j] for k in range(4)) for j in range(4)] for i in (0,1)]
    ray=cross(screen[0][:3],screen[1][:3])
    if not any(ray):
        raise ValueError('actual_camera_screen_rows_have_no_finite_direction')
    oriented=ray if dot(ray,view[2][:3])>0 else tuple(-x for x in ray)
    return screen,oriented,view[2]


def weights(pose,screen,tri,row,col):
    width,height=pose['size_px']
    xy=(Q(2*int(col)+1,width-1)-1,1-Q(2*int(row)+1,height-1))
    p=[tuple(dot(y,(*v,1)) for y in screen) for v in tri]
    a,b=sub(p[1],p[0]),sub(p[2],p[0])
    xy=sub(xy,p[0])
    def det(x,y):
        return x[0]*y[1]-x[1]*y[0]
    area=det(a,b)
    if not area:
        return None
    u,v=det(xy,b)/area,det(a,xy)/area
    return (1-u-v,u,v)


def proof_at_pixel(capture,display,pose,source,row,col):
    tri=triangle(capture['meshes'][source[0]],source[1])
    screen,ray,z=eye_ray(pose)
    bary=weights(pose,screen,tri,row,col)
    if bary is None or min(bary)<=0:
        raise ValueError('calibration_pixel_not_in_true_current_selected_source_triangle')
    point=bary_world(tri,bary)
    origin=bary_world(tri,(Q(1,3),)*3)
    return {'barycentric_exact':list(map(str,bary)),'ray_world_exact':list(map(str,ray)),
            'positive_eye_depth_m_exact':str(-dot(z,(*point,1))),'origin_world_exact':list(map(str,point)),
            'actual_intersection':nearest_ray(capture,display,point,ray,exclude=source),
            'centroid_intersection':nearest_ray(capture,display,origin,ray,exclude=source)}


def slope(axes,ray):
    if any(dot(a,b) for i,a in enumerate(axes) for b in axes[:i]):
        raise ValueError('angular_chart_axes_are_not_original_orthogonal_world_coordinates')
    x,y,z=(dot(a,ray)/dot(a,a) for a in axes)
    return z,((x/z,y/z) if z else ())


def closed_manifold(mesh):
    # Coordinate welding is exact and does not change any reported source row.
    incidence={}
    seen=set()
    volume=Q(0)
    for row in range(len(mesh['faces'])):
        a,b,c=triangle(mesh,row)
        if not any(cross(sub(b,a),sub(c,a))) or tuple(sorted((a,b,c))) in seen:
            return None
        seen.add(tuple(sorted((a,b,c))))
        volume+=dot(a,cross(b,c))/6
        for x,y in ((a,b),(b,c),(c,a)):
            key=tuple(sorted((x,y)))
            incidence.setdefault(key,[]).append(x<y)
    if not incidence or not volume or any(sorted(v)!=[False,True] for v in incidence.values()):
        return None
    return {'actual_original_faces':len(mesh['faces']),'closed_paired_edges':len(incidence),'signed_volume_exact':str(volume)}


def interior_test(capture,display,object_index,source):
    m=capture['meshes'][object_index]
    manifold=closed_manifold(m)
    if manifold is None:
        return None
    point=bary_world(triangle(capture['meshes'][source[0]],source[1]),(Q(1,3),)*3)
    # Independent parity with a deterministic set of directions and exact boundary detection.
    for v in ((Q(1),Q(7,11),Q(13,17)),(Q(17,23),Q(1),Q(19,29)),(Q(5,13),Q(7,19),Q(1))):
        times=[]
        boundary=False
        for i in range(len(m['faces'])):
            a,b,c=triangle(m,i)
            n=cross(sub(b,a),sub(c,a))
            d=dot(n,v)
            if d==0:
                continue
            t=dot(n,sub(a,point))/d
            if t<0:
                continue
            q=tuple(x+t*y for x,y in zip(point,v,strict=True))
            turn=[dot(n,cross(sub(y,x),sub(q,x))) for x,y in ((a,b),(b,c),(c,a))]
            if min(turn)>=0:
                if t==0 or min(turn)==0:
                    boundary=True
                    break
                times.append(t)
        if not boundary:
            return {**manifold,'actual_inside':len(times)%2==1,'crossings':len(times),
                    'source_centroid_m_exact':list(map(str,point))}
    return None


def local_grid(mesh,matrix,denominator):
    axes=[tuple(map(Q,r[:3])) for r in matrix[:3]]
    origin=tuple(Q(r[3]) for r in matrix[:3])
    cols=list(zip(*axes,strict=True))
    d=dot(cols[0],cross(cols[1],cols[2]))
    if not d:
        raise ValueError('native_wall_or_source_affine_not_invertible')
    rem=[]
    snapped=[]
    for x in mesh['vertices']:
        delta=sub(tuple(map(Q,x)),origin)
        p=(dot(delta,cross(cols[1],cols[2]))/d,
           dot(cols[0],cross(delta,cols[2]))/d,
           dot(cols[0],cross(cols[1],delta))/d)
        q=tuple(Q(round(v*denominator),denominator) for v in p)
        error=max(abs(a-b) for a,b in zip(p,q,strict=True))
        if error>Q(1,2**44):
            raise ValueError('actual_saved_world_corner_not_independently_on_native_local_grid_within_binary64_error')
        rem.append(error)
        snapped.append(q)
    return snapped,max(rem,default=Q(0))


def bounded_chamber(capture,mapping,denominator,closed):
    owner={m['name']:m for m in capture['meshes']}
    records={}
    matrix=mapping['Component A']['matrix_world_actual_f32']
    for name,row in mapping.items():
        if row['matrix_world_actual_f32']!=matrix:
            raise ValueError('native_enclosure_wall_does_not_share_the_certified_affine_frame')
        mesh=owner[row['stock_name']]
        coords,residual=local_grid(mesh,matrix,denominator)
        bounds=tuple((min(v),max(v)) for v in zip(*coords,strict=True))
        if name.startswith('J'):
            if not row['visible'] or closed_manifold(mesh) is None or len(coords)!=8 or set(coords)!=set(product(*bounds)):
                raise ValueError('archived_closure_uses_hidden_or_incompletely_tessellated_real_native_wall')
            side_rows={}
            for f in mesh['faces']:
                tri=[coords[i] for i in f]
                keys=[(i,n) for i,(lo,hi) in enumerate(bounds) for n,value in enumerate((lo,hi))
                      if all(x[i]==value for x in tri)]
                if len(keys)!=1:
                    raise ValueError('actual_native_closed_box_source_face_not_on_a_concrete_exterior_panel')
                side_rows.setdefault(keys[0],set()).add(tuple(sorted(tri)))
            for (axis,_),tris in side_rows.items():
                p,q=[i for i in range(3) if i!=axis]
                common=set.intersection(*(set(t) for t in tris))
                if len(tris)!=2 or len(common)!=2 or any(len({x[a] for x in common})!=2 for a in (p,q)):
                    raise ValueError('native_solid_occluder_is_not_a_full_exact_rectangular_side')
            if len(side_rows)!=6:
                raise ValueError('one_of_six_actual_native_occluding_box_faces_is_absent')
        records[name]=(bounds,residual)
    expect={(0,0):'J2',(0,1):'J6',(1,0):'J3',(1,1):'J4',(2,0):'J5',(2,1):'J1'}
    chamber=(
        (records['J2'][0][0][1],records['J1'][0][0][1]),
        (records['J3'][0][1][1],records['J4'][0][1][0]),
        (records['J5'][0][2][1],records['J1'][0][2][0]),
    )
    obj=records['Component A'][0]
    if not all(lo<a<=b<hi for (a,b),(lo,hi) in zip(obj,chamber,strict=True)):
        raise ValueError('actual_target_source_triangle_not_strictly_inside_derived_chamber')
    cover={}
    for (axis,sign),name in expect.items():
        if name not in records:
            if closed or (axis,sign)!=(0,1):
                raise ValueError('closed_negative_missing_original_wall')
            cover[f'{axis}:{sign}']=None
            continue
        current=records[name][0]
        if current[axis][1-sign]!=chamber[axis][sign] or any(
            (l>a or h<b) for i,((l,h),(a,b)) in enumerate(zip(current,chamber,strict=True)) if i!=axis):
            raise ValueError('original_solid_wall_does_not_cover_actually_relevant_complete_chamber_face')
        cover[f'{axis}:{sign}']=name
    return {'closed_in_actual_native_local_grid':closed,'boundaries':[[str(x),str(y)] for x,y in chamber],
            'closed_faces_covered_by_actual_mesh':cover,'max_inversion_binary64_error_exact':str(max(r for _,r in records.values()))}
