"""Whole-triangle continuous cover by an actual native representative."""
from dataclasses import asdict, dataclass
import hashlib
import json
from math import gcd, isqrt
from numbers import Integral
from operator import index


MAX_COORDINATE_BITS = 256


def encode(obj):
    return json.dumps(obj,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(",",":")).encode()


def point(raw):
    if len(raw)!=3 or not all(isinstance(x,Integral) and not isinstance(x,bool) for x in raw):
        raise ValueError("coverage_requires_exact_integer_coordinates")
    result=tuple(map(int,raw))
    if any(abs(x).bit_length()>MAX_COORDINATE_BITS for x in result):
        raise ValueError("coverage_coordinate_bit_budget")
    return result


def triangle(raw):
    if len(raw)!=3:
        raise ValueError("coverage_requires_all_three_native_source_vertices")
    return tuple(map(point,raw))


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b,strict=True))


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def norm_sq(v):
    return sum(x*x for x in v)


def ceil_sqrt_ratio(n,d):
    lo=isqrt(n//d)
    return lo+(lo*lo*d<n)


@dataclass(frozen=True)
class Pairing:
    source_vertex: tuple
    barycentric: tuple
    denominator: int
    squared_error_numerator: int
    squared_error_denominator: int


@dataclass(frozen=True)
class CoverageCertificate:
    source_key: str
    generation: object
    block_rows: tuple
    representative_row: int
    representative_triangle: tuple
    native_triangles_sha256: str
    radius_units: int
    mappings: tuple
    bound_version: str="continuous_affine_vertex_cover_int_radius_026_v1"

    def matches(self,source_key,generation,block_rows,representative_row):
        return (self.source_key,self.generation,self.block_rows,self.representative_row)==(
            source_key,generation,tuple(block_rows),representative_row)

    def to_dict(self):
        return asdict(self)


def possible_weights(rep,v,edges,gram):
    a,b,c=rep
    # Orthogonal plane projection with exact barycentric signs. When the
    # orthogonal point lies outside or the triangle is degenerate, its closed
    # hull minimum is attained by one of the edge projections or vertices.
    u=b[0]-a[0],b[1]-a[1],b[2]-a[2]
    w=c[0]-a[0],c[1]-a[1],c[2]-a[2]
    uu,uw,ww,det=gram
    if det>0:
        p=sub(v,a)
        pu,pw=dot(p,u),dot(p,w)
        second=pu*ww-pw*uw
        third=pw*uu-pu*uw
        first=det-second-third
        if min(first,second,third)>=0:
            return [((first,second,third),det)]
    options=[]
    for i,j,vec,denom in edges:
        if not denom:
            continue
        t=max(0,min(denom,dot(sub(v,rep[i]),vec)))
        numerators=[0,0,0]
        numerators[i]=denom-t
        numerators[j]=t
        options.append((tuple(numerators),denom))
    return options or [((1,0,0),1)]


def correspondence(rep,v,edges,gram):
    best=None
    for w,d in possible_weights(rep,v,edges,gram):
        delta=tuple(v[axis]*d-sum(w[k]*rep[k][axis] for k in range(3)) for axis in range(3))
        num,den=norm_sq(delta),d*d
        if best is None or num*best[3]<best[2]*den:
            best=w,d,num,den
    w,d,num,den=best
    g=gcd(gcd(gcd(w[0],w[1]),w[2]),d)
    reduction=gcd(num,den)
    return Pairing(v,tuple(x//g for x in w),d//g,num//reduction,den//reduction)


def build_certificate(block_triangles_int,representative_triangle_int,*,source_key,generation,
                      block_rows,representative_row,budget=None):
    """Enclose every point in each original triangle using the same affine weights."""
    rows=tuple(map(index,block_rows))
    chosen=index(representative_row)
    if not source_key or generation is None or not rows or len(rows)>32 or len(rows)!=len(set(rows)):
        raise ValueError("coverage_source_scope_or_native_rows_unproven")
    original=tuple(map(triangle,block_triangles_int))
    rep=triangle(representative_triangle_int)
    if len(original)!=len(rows) or chosen not in rows or original[rows.index(chosen)]!=rep:
        raise ValueError("coverage_representative_must_be_bound_original_triangle")
    def charge(kind,amount=1):
        if budget is not None:
            budget.tick(kind,amount)
    charge("coverage_source_triangles",len(rows))
    verts=tuple(dict.fromkeys(vertex for tri in original for vertex in tri))
    a,b,c=rep
    u,v=sub(b,a),sub(c,a)
    uu,uv,vv=norm_sq(u),dot(u,v),norm_sq(v)
    gram=uu,uv,vv,uu*vv-uv*uv
    edges=[]
    for i,j in ((0,1),(1,2),(0,2)):
        vec=sub(rep[j],rep[i])
        edges.append((i,j,vec,norm_sq(vec)))
    mapped=[]
    radius=0
    for xyz in verts:
        charge("coverage_vertex_checks")
        mapping=correspondence(rep,xyz,edges,gram)
        mapped.append(mapping)
        radius=max(radius,ceil_sqrt_ratio(mapping.squared_error_numerator,mapping.squared_error_denominator))
    # For any shared barycentric a_i, p=sum a_i p_i is paired with q=sum a_i q_i.
    # Every q_i lies in this same native representative, hence q does too.
    # The triangle inequality gives ||p-q|| <= sum a_i ||p_i-q_i|| <= radius.
    digest=hashlib.sha256(encode(list(zip(rows,original,strict=True)))).hexdigest()
    return CoverageCertificate(source_key,generation,rows,chosen,rep,digest,radius,tuple(mapped))


def self_test():
    rep=((0,0,0),(12,0,0),(0,12,0))
    outside=((3,3,2),(1,1,1),(15,0,4))
    c=build_certificate([rep,outside],rep,source_key="k",generation=1,block_rows=[9,10],representative_row=9)
    assert c.radius_units==5
    m={x.source_vertex:x for x in c.mappings}
    assert m[(3,3,2)].barycentric==(2,1,1) and m[(3,3,2)].denominator==4
    assert m[(15,0,4)].squared_error_numerator==25
    assert c.matches("k",1,[9,10],9)
    assert not c.matches("k",2,[9,10],9)
    assert not c.matches("k",1,[10,9],9)
    line=((0,0,0),(2,0,0),(4,0,0))
    tri=((3,2,0),(4,2,0),(5,2,0))
    d=build_certificate([line,tri],line,source_key="line",generation=1,block_rows=[0,1],representative_row=0)
    assert d.radius_units==3
    try:
        build_certificate([rep,outside],rep,source_key="k",generation=1,block_rows=[9,9],representative_row=9)
        raise AssertionError("duplicate_native_rows_accepted")
    except ValueError:
        pass
    return {"status":"pass","checks":8,"scope":"integer barycentric witnesses, outward radii, degeneracy and binding"}


if __name__=="__main__":
    print(json.dumps(self_test()))
