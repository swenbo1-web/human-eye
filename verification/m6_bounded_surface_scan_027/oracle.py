"""Independent Fraction complete nearest-distance oracle for 027 controls.

No production distance, traversal, cache or threshold helper supplies truth.
Degenerate triangle rows denote their closed convex hull, as in the contract.
"""
from __future__ import annotations

from decimal import Decimal, localcontext
from fractions import Fraction as Q
import math
import struct


def q(x): return x if isinstance(x,Q) else Q(x)
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def add(a,b): return tuple(x+y for x,y in zip(a,b))
def mul(a,t): return tuple(x*t for x in a)
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def squared(a,b): return dot(sub(a,b),sub(a,b))


def hull(values):
    points=tuple(dict.fromkeys(tuple(map(q,p)) for p in values))
    if len(points)==3 and any(cross(sub(points[1],points[0]),sub(points[2],points[0]))): return points
    return (min(points),max(points)) if min(points)!=max(points) else (min(points),)


def edges(t): return list(zip(t,t[1:]+t[:1])) if len(t)==3 else [t] if len(t)==2 else []


def point_segment(p,a,b):
    v=sub(b,a); length=dot(v,v)
    t=max(Q(0),min(Q(1),dot(sub(p,a),v)/length)) if length else Q(0)
    point=add(a,mul(v,t))
    return squared(p,point),point


def inside(p,t):
    a,b,c=t;u,v,w=sub(b,a),sub(c,a),sub(p,a)
    aa,ab,bb=dot(u,u),dot(u,v),dot(v,v);d=aa*bb-ab*ab
    s=(bb*dot(w,u)-ab*dot(w,v))/d;t=(aa*dot(w,v)-ab*dot(w,u))/d
    return s>=0 and t>=0 and s+t<=1


def point_hull(p,t):
    candidates=[(squared(p,x),x) for x in t]+[point_segment(p,a,b) for a,b in edges(t)]
    if len(t)==3:
        n=cross(sub(t[1],t[0]),sub(t[2],t[0]));projected=sub(p,mul(n,dot(sub(p,t[0]),n)/dot(n,n)))
        if inside(projected,t): candidates.append((squared(p,projected),projected))
    return min(candidates)


def edge_distance(a,b,c,d):
    candidates=[]
    for p in (a,b):
        distance,point=point_segment(p,c,d);candidates.append((distance,p,point))
    for point in (c,d):
        distance,p=point_segment(point,a,b);candidates.append((distance,p,point))
    u,v,w=sub(b,a),sub(d,c),sub(a,c);aa,ab,bb=dot(u,u),dot(u,v),dot(v,v);det=aa*bb-ab*ab
    if det:
        s=(ab*dot(v,w)-bb*dot(u,w))/det;t=(aa*dot(v,w)-ab*dot(u,w))/det
        if 0<=s<=1 and 0<=t<=1:
            p,point=add(a,mul(u,s)),add(c,mul(v,t));candidates.append((squared(p,point),p,point))
    return min(candidates)


def segment_contact(a,b,t):
    n=cross(sub(t[1],t[0]),sub(t[2],t[0]));den=dot(n,sub(b,a))
    if den:
        ratio=-dot(n,sub(a,t[0]))/den
        if 0<=ratio<=1:
            p=add(a,mul(sub(b,a),ratio))
            if inside(p,t): return p
    return None


def triangle_distance(first,second):
    a,b=hull(first),hull(second);candidates=[]
    for p in a:
        distance,point=point_hull(p,b);candidates.append((distance,p,point))
    for point in b:
        distance,p=point_hull(point,a);candidates.append((distance,p,point))
    for x,y in edges(a):
        if len(b)==3:
            p=segment_contact(x,y,b)
            if p is not None: candidates.append((Q(0),p,p))
        for z,w in edges(b): candidates.append(edge_distance(x,y,z,w))
    if len(a)==3:
        for x,y in edges(b):
            p=segment_contact(x,y,a)
            if p is not None: candidates.append((Q(0),p,p))
    return min(candidates)


def exact_mesh_distance(left,right):
    a=[tuple(map(q,p)) for p in left.vertices];b=[tuple(map(q,p)) for p in right.vertices]
    best=pair=witness=None;count=0
    for i,fa in enumerate(left.faces):
        for j,fb in enumerate(right.faces):
            count+=1;value,p,point=triangle_distance([a[k] for k in fa],[b[k] for k in fb])
            if best is None or (value,i,j)<(best,*pair): best,pair,witness=value,(i,j),(p,point)
    return {'distance_squared':best,'input_pair':pair,'independent_witness':witness,'pair_count':count}


def key_squared(key):
    n,d,e=key
    return Q(n,d)*Q(2)**e


def rounded_sqrt(value):
    if value==0:return 0.
    with localcontext() as c:
        c.prec=200;x=float((Decimal(value.numerator)/Decimal(value.denominator)).sqrt())
    for v in (x,math.nextafter(x,0),math.nextafter(x,math.inf)):
        if not math.isfinite(v) or v<0:continue
        lo,hi=math.nextafter(v,0),math.nextafter(v,math.inf)
        if not math.isfinite(hi):continue
        lower,upper=(Q(lo)+Q(v))/2,(Q(hi)+Q(v))/2;even=struct.unpack('<Q',struct.pack('<d',v))[0]%2==0
        if (value>lower*lower or even and value==lower*lower) and (value<upper*upper or even and value==upper*upper): return v
    raise AssertionError('independent correctly rounded sqrt cell unavailable')


PUBLIC_FIELDS=('measurement_valid','distance_m','point_a_world','point_b_world','direction_a_to_b','witness_status',
               'direction_status','reason','witness_reason','direction_reason','witness_triangle_indices',
               'exact_witness_triangles','method','topology','_exact_distance_sq')


def semantic_result(value):
    return {k:value[k] for k in PUBLIC_FIELDS if k in value}


def binary_floats(value):
    if isinstance(value,float):return {'binary64':value.hex()}
    if isinstance(value,dict):return {k:binary_floats(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [binary_floats(v) for v in value]
    return value


def validate_measurement(result,holder,left,right,truth):
    assert result['measurement_valid'] is True
    assert key_squared(result['_exact_distance_sq'])==truth['distance_squared']
    assert result['distance_m']==rounded_sqrt(truth['distance_squared'])
    pair=holder['pair'];origin,factor=pair[2],pair[3]
    points=tuple(tuple(origin[k]+Q(p[k],factor) for k in range(3)) for p in holder['witness_points'])
    assert squared(*points)==truth['distance_squared']
    for side,mesh in enumerate((left,right)):
        tri=hull([mesh.vertices[k] for k in mesh.faces[truth['input_pair'][side]]])
        assert point_hull(points[side],tri)[0]==0
    selected=result.get('witness_triangle_indices') or result.get('exact_witness_triangles',{}).get('indices')
    if selected is not None:assert tuple(selected)==truth['input_pair']
    return {'distance_squared':str(truth['distance_squared']),'canonical_input_pair':list(truth['input_pair']),
            'exact_selected_world_points':[[str(x) for x in p] for p in points],
            'public':binary_floats(semantic_result(result))}


def self_test():
    from types import SimpleNamespace
    a=SimpleNamespace(vertices=[(0.,0.,0.)]*3,faces=[(0,1,2)])
    b=SimpleNamespace(vertices=[(1.,0.,1.),(0.,1.,1.),(0.,1.,1.)],faces=[(0,1,2)])
    assert exact_mesh_distance(a,b)['distance_squared']==Q(3,2)
    b.vertices=[(1.,0.,1.),(0.,2.,1.),(0.,2.,1.)]
    assert exact_mesh_distance(a,b)['distance_squared']==Q(9,5)
    assert rounded_sqrt(Q(9,4))==1.5
    return {'status':'pass','independent_math_only':True,'checks':['rational feature minimum3/2','rational feature minimum9/5','exact-square publication9/4']}
