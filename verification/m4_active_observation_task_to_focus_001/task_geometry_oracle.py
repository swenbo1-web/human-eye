"""Independent exact evaluated-world role, distance and material-area tests."""

from fractions import Fraction as F
from itertools import combinations


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def bounds(mesh):
    raw=list(zip(*mesh['vertices'],strict=True))
    return tuple((F(min(v)),F(max(v))) for v in raw)


def extent(box):
    return tuple(hi-lo for lo,hi in box)


def match(box,e,t):
    return all(abs(size-required)<=t for size,required in zip(extent(box),e,strict=True))


def twice_area(rows):
    if not rows:
        return F(0)
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(rows,(*rows[1:],rows[0]),strict=True))


def turn(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def clip(points,against):
    for a,b in zip(against,(*against[1:],against[0]),strict=True):
        original=points
        points=[]
        if not original:
            break
        prev=original[-1]
        u=turn(a,b,prev)
        for r in original:
            v=turn(a,b,r)
            if (u<0)!=(v<0):
                f=u/(u-v)
                points.append(tuple(x+(y-x)*f for x,y in zip(prev,r,strict=True)))
            if v>=0:
                points.append(r)
            prev,u=r,v
    return points


def planar_material(mesh):
    report=[]
    for row in mesh['faces']:
        raw=[tuple(map(F,mesh['vertices'][k][:2])) for k in row]
        measure=twice_area(raw)
        if measure:
            report.append(raw if measure>0 else list(reversed(raw)))
    count=sum(twice_area(clip(a,b))>0 for a,b in combinations(report,2))
    require(count==0,'known_rail_material_proof_would_double_count_projected_triangle_area')
    return sum(twice_area(poly) for poly in report)/2,count


def exact_roles(capture,label,expected,geometry):
    objects=capture['meshes']
    boxes=[bounds(m) for m in objects]
    cross_area={}
    overlap=0
    horizontal=[i for i,r in enumerate(boxes) if extent(r)[0]>0 and extent(r)[1]>0 and extent(r)[2]==0]
    if label.startswith('rail_'):
        for i in horizontal:
            cross_area[i],cross=planar_material(objects[i])
            overlap+=cross
        all_areas={objects[i]['name']:str(a) for i,a in cross_area.items()}
        require(len(horizontal)==5 and all_areas['M05']=='448' and all_areas['M21']=='7/4'
                and extent(boxes[next(i for i in horizontal if objects[i]['name']=='M05')])==(32,32,0)
                and extent(boxes[next(i for i in horizontal if objects[i]['name']=='M21')])==(2,2,0),
                'actual_rail_ring_or_L_shape_would_not_reproduce_current_exact_material_contract')
        if label=='rail_literal_square':
            qualifiers=[i for i in horizontal if extent(boxes[i])==(2,2,0) and cross_area[i]==4]
            require(not qualifiers,'literal_horizontal_filled_square_rejection_does_not_follow_original_rail_geometry')
            return {'focal':[],'references':[],'winners':[],'rail_xy_area_by_object_m2':all_areas,
                    'target':None,'literal_l_shape_is_not_filled_square':True,'positive_overlap_pair_count':overlap}
        axis=0
        target_box=(2,2,0)
        ref_size=(1,11,6)
        t=F(0)
        positive=label in ('rail_floor','rail_none')
        if label=='rail_floor':
            area=max(cross_area.values())
            focal=[i for i in horizontal if cross_area[i]==area]
        else:
            focal=[i for i,v in enumerate(boxes) if extent(v)==target_box]
    else:
        require(label=='assembly_panel','unsupported_current_public_task_matrix_case')
        axis=1
        positive=True
        target_box=tuple(F(x,1000) for x in (380,22,130))
        ref_size=tuple(F(x,1000) for x in (140,40,120))
        t=F(1,100000)
        focal=[i for i,v in enumerate(boxes) if match(v,target_box,t)]
        all_areas={}
    require(len(focal)==1 and [objects[i]['name'] for i in focal]==expected['focal_candidates'],
            'current_world_extent_or_real_material_area_does_not_uniquely_match_target_truth')
    i=focal[0]
    target=objects[i]
    valid=lambda b:(b[axis][0]>boxes[i][axis][1] if positive else b[axis][1]<boxes[i][axis][0])
    refs=[j for j,b in enumerate(boxes) if j!=i and match(b,ref_size,t) and valid(b)]
    require(set(objects[j]['name'] for j in refs)==set(expected['reference_candidates']),
            'strict_whole_world_axis_interval_side_or_requested_dimension_tolerance_not_satisfied')
    values={}
    ties={}
    for j in refs:
        d,tuples=geometry.exact_nearest(target,objects[j])
        values[j]=d
        ties[j]=sorted(tuples)
    nearest=min(values.values(),default=None)
    winners=[j for j,d in values.items() if d==nearest]
    current_names=[objects[j]['name'] for j in winners]
    require(set(current_names)==set(expected.get('winners',[]))
            and ({objects[j]['name']:str(v) for j,v in values.items()}==expected.get('distances_squared_m2',{}))
            and all(ties[j]==[tuple(pair) for pair in expected['nearest_source_pairs'][objects[j]['name']]] for j in winners),
            'independent_complete_triangle_pair_relationship_or_distinct_equal_reference_nearest_truth_changed')
    return {'focal':focal,'references':refs,'winners':winners,'target':i,
            'distance_sq_m2':None if nearest is None else str(nearest),
            'comparisons':{objects[j]['name']:str(d) for j,d in values.items()},
            'source_row_pairs':{str(j):ties[j] for j in winners},'rail_xy_area_by_object_m2':all_areas,
            'positive_overlap_pair_count':overlap,
            'measurement_limits':{'world_axis':axis,'strict_world_side':1 if positive else -1,'tolerance_m':str(t)}}
