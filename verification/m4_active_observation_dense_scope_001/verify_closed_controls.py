"""Check the authored closed controls from exact native Blender local rows."""
from fractions import Fraction
from pathlib import Path
from struct import pack, unpack
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import capture_contract as stock


def f32(x):
    return Fraction(unpack('f',pack('f',x))[0])


def area(poly):
    if len(poly)<3:
        return Fraction(0)
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1],strict=True)))/2


def side(v,w,p):
    return (w[0]-v[0])*(p[1]-v[1])-(w[1]-v[1])*(p[0]-v[0])


def clip(subject, half_plane):
    if not subject:
        return []
    out=[]
    for p,q in zip(subject[-1:]+subject[:-1],subject,strict=True):
        s,t=half_plane(p),half_plane(q)
        if (s<0)!=(t<0):
            out.append(tuple((s*b-t*a)/(s-t) for a,b in zip(p,q,strict=True)))
        if t>=0:
            out.append(q)
    return out


def clip_poly(subject, window):
    orientation=sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(window,window[1:]+window[:1],strict=True))
    assert orientation
    orientation=1 if orientation>0 else -1
    for p,q in zip(window,window[1:]+window[:1],strict=True):
        subject=clip(subject,lambda point:orientation*side(p,q,point))
    return subject


def score(fixture, label, source, case):
    shapes=source['scenarios'][label]['objects']
    target=next(obj for obj in shapes if obj['name']==case['target'])
    valid=[obj for obj in shapes if obj['matrix_world']==target['matrix_world'] and obj['visible']]
    common_matrix=target['matrix_world']
    assert case['physical_support']=='back_fin'
    # The chamber starts at the inside face of the back support, not
    # the outside wall behind the solid occupying that part of the box.
    low=tuple(map(f32,(-0.609375,-case['half_width'],case['bottom'])))
    high=tuple(map(f32,(case['front_edge'],case['half_width'],case['height'])))
    selected=[target['native']['vertices_local_m'][i] for i in target['native']['triangles'][0]]
    assert all(all(a<Fraction(x)<b for x,a,b in zip(p,low,high,strict=True)) for p in selected)
    covered={}
    for i in range(3):
        u,v=[k for k in range(3) if k!=i]
        rect=[(low[u],low[v]),(high[u],low[v]),(high[u],high[v]),(low[u],high[v])]
        for end,z in [('min',low[i]),('max',high[i])]:
            pieces=[]
            for current in valid:
                native=current['native']
                vertices=[tuple(map(Fraction,p)) for p in native['vertices_local_m']]
                for row,ids in enumerate(native['triangles']):
                    pp=[vertices[k] for k in ids]
                    if not all(p[i]==z for p in pp):
                        continue
                    contracted=clip_poly([(p[u],p[v]) for p in pp],rect)
                    if area(contracted)>0:
                        pieces.append((current['name'],row,contracted))
            coverage=None
            candidate_partitions=[[p for p in pieces if p[0]==name] for name in sorted({p[0] for p in pieces})]
            for partition in (*candidate_partitions,pieces):
                total=sum(area(poly) for _,_,poly in partition)
                if total!=area(rect):
                    continue
                disjoint=all(area(clip_poly(poly,p2))==0 for j,(_,_,poly) in enumerate(partition)
                             for _,_,p2 in partition[j+1:])
                if disjoint:
                    coverage=partition
                    break
            assert coverage is not None,(label,i,end,area(rect),len(pieces))
            covered[f'{i}_{end}']={'current_native_coordinate':str(z),'covered_area_local_m2':str(area(rect)),
                'used_partition_positive_area_overlap':False,'candidate_coplanar_triangle_rows':len(pieces),
                'triangle_rows':[{'name':name,'source_row':row} for name,row,_ in coverage]}
    return {'passed':True,'exact_native_local_box_lower':list(map(str,low)),'exact_native_local_box_upper':list(map(str,high)),
            'selected_source0_strictly_interior':True,'common_native_affine':common_matrix,'faces':covered}


def main(root):
    fixture=root/'preflight/fixture'
    current=fixture/'CURRENT_SOURCE.json'
    truth=fixture/'TRUTH.json'
    source=stock.read(current)
    cases=stock.read(truth)['cases']
    controls={k:score(fixture,k,source,cases[k]) for k in ('dense_blocked','dense_self_blocked')}
    record={'passed':True,'source':stock.pin(current),'truth':stock.pin(truth),
            'native_common_affine_exact_raw_local_coordinates':True,'no_raster_or_native_launch':True,
            'closed_faces_have_all_exact_positive_area_covered':True,'cases':controls}
    path=root/'preflight/dense_scope_calibration/CLOSED_CONTROL_PROOF.json'
    stock.save(path,record)
    print(stock.pin(path))


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True))

