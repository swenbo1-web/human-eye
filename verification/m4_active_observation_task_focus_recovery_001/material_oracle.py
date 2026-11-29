"""Independent exact occupied XY area by vertical integration."""

from fractions import Fraction as Q
from itertools import combinations


def sub(a,b):
    return a[0]-b[0],a[1]-b[1]


def cross(a,b):
    return a[0]*b[1]-a[1]*b[0]


def oriented(a,b,c):
    return cross(sub(b,a),sub(c,a))


def x_of_crossing(a,b,c,d):
    v=sub(b,a)
    w=sub(d,c)
    determinant=cross(v,w)
    if not determinant:
        return None
    delta=sub(c,a)
    t=cross(delta,w)/determinant
    u=cross(delta,v)/determinant
    return a[0]+t*v[0] if 0<t<1 and 0<u<1 else None


def xy_triangles(mesh):
    vertices=[tuple(map(Q,p[:2])) for p in mesh['vertices']]
    return [tuple(vertices[i] for i in face) for face in mesh['faces']]


def occupied_xy(mesh,queries=()):
    original=xy_triangles(mesh)
    area_sum=sum(abs(oriented(*poly))/2 for poly in original)
    triangles={tuple(sorted(poly)) for poly in original if oriented(*poly)}
    edges=sorted({tuple(sorted((a,b))) for p in triangles for a,b in combinations(p,2) if a[0]!=b[0]})
    events={v[0] for poly in triangles for v in poly}
    active=[]
    crossings=set()
    for a,b in edges:
        low_y,high_y=sorted((a[1],b[1]))
        active=[e for e in active if e[1][0]>a[0]]
        for c,d,min_y,max_y in active:
            if max(low_y,min_y)<min(high_y,max_y) or (low_y==high_y and min_y<low_y<max_y) or (min_y==max_y and low_y<min_y<high_y):
                at=x_of_crossing(a,b,c,d)
                if at is not None:
                    crossings.add(at)
        active.append((a,b,low_y,high_y))
    events=sorted(events|crossings)
    windows=[(p[0][0],p[-1][0],p) for p in triangles]
    slabs=[]
    for left,right in zip(events,events[1:]):
        x=(left+right)/2
        intervals=[]
        for min_x,max_x,tri in windows:
            if not min_x<x<max_x:
                continue
            intersections=[]
            for a,b in combinations(tri,2):
                if a[0]<x<b[0]:
                    intersections.append(a[1]+(x-a[0])*(b[1]-a[1])/(b[0]-a[0]))
            y,z=sorted(intersections)
            intervals.append((y,z))
        filled=Q(0)
        high=None
        for y,z in sorted(intervals):
            if high is None or y>high:
                filled+=z-y
                high=z
            elif z>high:
                filled+=z-high
                high=z
        slabs.append((right-left)*filled)
    exact=sum(slabs,Q(0))
    covered=[]
    for q in queries:
        p=tuple(map(Q,q))
        inside=False
        for a,b,c in triangles:
            signs=[oriented(a,b,p),oriented(b,c,p),oriented(c,a,p)]
            if min(signs)>=0 or max(signs)<=0:
                inside=True
                break
        covered.append(inside)
    return {'area_m2_exact':str(exact),'source_triangle_area_sum_m2_exact':str(area_sum),
            'overlap_excess_m2_exact':str(area_sum-exact),'unique_nondegenerate_xy_triangles':len(triangles),
            'source_triangles':len(original),'proper_crossing_x_events':len(crossings),
            'exact_vertical_slabs':len(slabs),'query_occupied':covered}


def xy_box_area(box):
    return (box[0][1]-box[0][0])*(box[1][1]-box[1][0])


def assert_fixture_footprint(capture,roles,geometry_roles,expected=(448,Q(7,4))):
    by_name={m['name']:m for m in capture['meshes']}
    ring,l_shape=(by_name[roles[k]] for k in ('ring','l_shape'))
    lo_x,lo_y=geometry_roles.bounds(ring)[:2]
    centre=(sum(lo_x)/2,sum(lo_y)/2)
    rim=(lo_x[0]+1,lo_y[0]+1)
    l_x,l_y=geometry_roles.bounds(l_shape)[:2]
    l_corners=[(l_x[0]+u,l_y[0]+v) for u in (Q(1,4),Q(7,4)) for v in (Q(1,4),Q(7,4))]
    ring_proof=occupied_xy(ring,(centre,rim))
    l_proof=occupied_xy(l_shape,l_corners)
    if Q(ring_proof['area_m2_exact'])!=expected[0] or Q(l_proof['area_m2_exact'])!=expected[1]:
        raise ValueError('actual_ring_or_L_projection_area_differs_from_independent_calibration')
    if ring_proof['query_occupied']!=[False,True]:
        raise ValueError('actual_roundtrip_xy_union_filled_the_ring_hole_or_lost_occupied_perimeter')
    if all(l_proof['query_occupied']) or not any(l_proof['query_occupied']):
        raise ValueError('actual_L_support_probe_cannot_distinguish_cutout_from_occupied_material')
    return {'ring':{**ring_proof,'hole_xy_exact':list(map(str,centre)),'rim_xy_exact':list(map(str,rim)),
                    'xy_box_area_exact':str(xy_box_area(geometry_roles.bounds(ring)))},
            'l_shape':{**l_proof,'samples_in_bbox_xy_exact':[list(map(str,p)) for p in l_corners],
                       'xy_box_area_exact':str(xy_box_area(geometry_roles.bounds(l_shape)))}}


def exact_partition(coarse,fine):
    parents=xy_triangles(coarse)
    children=xy_triangles(fine)
    assigned=[[] for _ in parents]
    for i,tri in enumerate(children):
        sign=oriented(*tri)
        winners=[]
        for j,p in enumerate(parents):
            if sign*oriented(*p)>0 and all(sign*oriented(a,b,v)>=0
                for a,b in ((p[0],p[1]),(p[1],p[2]),(p[2],p[0])) for v in tri):
                winners.append(j)
        if len(winners)!=1:
            raise ValueError('dense_original_source_row_is_not_a_unique_oriented_child_of_exact_parent')
        assigned[winners[0]].append(i)
    for j,parent in enumerate(parents):
        expected=abs(oriented(*parent))
        if expected!=sum(abs(oriented(*children[i])) for i in assigned[j]):
            raise ValueError('dense_child_world_surfaces_do_not_supply_exact_parent_area')
    single=occupied_xy(coarse)
    dense=occupied_xy(fine)
    if single['area_m2_exact']!=dense['area_m2_exact'] or dense['overlap_excess_m2_exact']!='0':
        raise ValueError('retessellated_world_projection_not_complete_without_overlap')
    return {'coarse_triangles':len(parents),'dense_triangles':len(children),
            'dense_source_rows_by_original_parent':assigned,'material_area_m2_exact':dense['area_m2_exact']}


def known_profiles(label):
    plate={'target':(2,2,0),'reference':(1,11,6),'axis':0,'sign':-1,'tolerance':Q(0)}
    if label in ('rail_panel','role01','role02','role03','role04'):
        return plate
    if label=='rail_none':
        return {**plate,'sign':1}
    if label=='rail_literal_square':
        return {**plate,'filled_square':True}
    if label=='rail_floor' or label=='dense_floor' or label.startswith('floor_with_tessellated_'):
        return {**plate,'target':None,'sign':1}
    if label=='assembly_panel':
        return {'target':tuple(Q(x,1000) for x in (380,22,130)),
                'reference':tuple(Q(x,1000) for x in (140,40,120)),
                'axis':1,'sign':1,'tolerance':Q(1,100000)}
    raise ValueError('unknown_signed_task_profile/'+label)


def exact_nearest(a,b,geometry):
    def source(mesh):
        triangles=[geometry.triangle(mesh,i) for i in range(len(mesh['faces']))]
        bounds=[tuple((min(v),max(v)) for v in zip(*tri,strict=True)) for tri in triangles]
        return triangles,bounds

    sides,boxes=source(a)
    refs,ref_boxes=source(b)
    def lower(x,y):
        return sum(max(lo-hj,lj-hi,0)**2 for (lo,hi),(lj,hj) in zip(x,y,strict=True))
    pending=sorted((lower(x,y),i,j) for i,x in enumerate(boxes) for j,y in enumerate(ref_boxes))
    best=None
    rows=set()
    for bound,i,j in pending:
        if best is not None and bound>best:
            break
        gap=geometry.triangle_sq(sides[i],refs[j])
        if best is None or gap<best:
            best=gap
            rows={(i,j)}
        elif gap==best:
            rows.add((i,j))
    return best,rows


def exact_roles(capture,label,geometry_roles,geometry):
    m=capture['meshes']
    boxes=[geometry_roles.bounds(x) for x in m]
    extents=[geometry_roles.extent(x) for x in boxes]
    spec=known_profiles(label)
    horizontal=[i for i,(x,y,z) in enumerate(extents) if x>0 and y>0 and z==0]
    areas={}
    if spec.get('filled_square') or spec['target'] is None:
        areas={i:occupied_xy(m[i]) for i in horizontal}
    if spec['target'] is None:
        ranked={i:Q(p['area_m2_exact']) for i,p in areas.items()}
        peak=max(ranked.values(),default=None)
        focal=[i for i,value in ranked.items() if value==peak]
    else:
        focal=[i for i,box in enumerate(boxes) if geometry_roles.match(box,spec['target'],spec['tolerance'])]
        if spec.get('filled_square'):
            focal=[i for i in focal if Q(areas[i]['area_m2_exact'])==4]
    target=focal[0] if len(focal)==1 else None
    ref=[]
    area_names={m[i]['name']:p['area_m2_exact'] for i,p in areas.items()}
    areas_by_index={str(i):dict(proof,xy_box_area_m2_exact=str(xy_box_area(boxes[i]))) for i,proof in areas.items()}
    if target is not None:
        axis=spec['axis']
        lo,hi=boxes[target][axis]
        ref=[i for i,box in enumerate(boxes) if i!=target and geometry_roles.match(box,spec['reference'],spec['tolerance'])
             and (box[axis][0]>hi if spec['sign']>0 else box[axis][1]<lo)]
    geometry_by_ref={i:exact_nearest(m[target],m[i],geometry) for i in ref}
    for i,(d,pairs) in geometry_by_ref.items():
        if d is None or not pairs:
            raise ValueError('independent_surface_truth_not_available_for_world_dimension_qualifier')
    distance=min((d for d,p in geometry_by_ref.values()),default=None)
    winners=[i for i,(d,_) in geometry_by_ref.items() if d==distance]
    return {'target':target,'focal':focal,'references':ref,'winners':winners,
            'distance_sq_m2':str(distance) if distance is not None else None,
            'source_row_pairs':{str(i):sorted(geometry_by_ref[i][1]) for i in winners},
            'comparisons':{m[i]['name']:str(d) for i,(d,_) in geometry_by_ref.items()},
            'comparisons_by_current_index':{str(i):str(d) for i,(d,_) in geometry_by_ref.items()},
            'rail_xy_area_by_object_m2':area_names,'occupied_source_area_by_index':areas_by_index,
            'actual_target_name':m[target]['name'] if target is not None else None,
            'actual_reference_names':[m[i]['name'] for i in winners]}
