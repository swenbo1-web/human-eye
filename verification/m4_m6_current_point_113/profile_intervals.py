"""Offline front-section audit. Does not import the product or its predicates.

The two world rays at the section endpoints define an affine family. For
each triangle compute the allowed parameter span by world-space determinants
on the actual binary values. A depth change inside an overlap is detectable
at its endpoints, even when a fixed sampling grid misses the entire span.
"""
from fractions import Fraction as Q

import numpy as np


def _require(value, why):
    if not value:
        raise ValueError(why)


def _cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def _dot(a, b):
    return sum(i*j for i,j in zip(a,b))


def _sub(a,b):
    return tuple(i-j for i,j in zip(a,b))


def _point(values):
    return tuple(Q(float(x)) for x in values)


def _rays(view, ends):
    m = view["world_camera"]
    pitch = Q(view["scale"])/view["full_resolution"][0]
    c = Q(view["full_resolution"][0],2)
    start = []
    for x,y in ends:
        uv = ((Q(x)-c)*pitch, (c-Q(y))*pitch)
        start.append(tuple(Q(r[3])+_dot(uv, _point(r[:2])) for r in m[:3]))
    return start, tuple(-Q(r[2]) for r in m[:3])


def _possible(arrays, view, ends):
    # Broad phase for rigid cameras. Round outwards in metres. The exact
    # predicates below decide every remaining overlap, including contacts.
    mat = np.asarray(view["world_camera"],float)
    vertices = np.asarray(arrays["world"],float)
    local = (vertices-mat[:3,3])@np.linalg.inv(mat[:3,:3]).T
    triangles = local[arrays["triangles"],:2]
    n = view["full_resolution"][0]
    line = (np.asarray(ends)-n/2)*[view["scale"]/n, -view["scale"]/n]
    pad = 1e-10*max(1.,np.abs(vertices).max(),np.abs(mat).max())
    return np.flatnonzero(((triangles.min(axis=1)<=line.max(axis=0)+pad)
                            & (triangles.max(axis=1)>=line.min(axis=0)-pad)).all(axis=1))


def _piece(corners, origins, direction, clip):
    a,b,c = corners
    e, f = _sub(b,a), _sub(c,a)
    perpendicular = _cross(direction,f)
    determinant = _dot(perpendicular,e)
    _require(determinant != 0, "degenerate_front_projection")
    endpoints = []
    for origin in origins:
        s = _sub(origin,a)
        q = _cross(s,e)
        u = _dot(s,perpendicular)/determinant
        v = _dot(direction,q)/determinant
        endpoints.append((1-u-v,u,v,_dot(f,q)/determinant))
    lo, hi = Q(0), Q(1)
    for x,y in list(zip(*endpoints))[:3]:
        if x < 0 and y < 0:
            return None
        if x < 0:
            lo = max(lo, -x/(y-x))
        if y < 0:
            hi = min(hi, x/(x-y))
    if hi < lo:
        return None
    a, b = endpoints
    z = [a[-1]+t*(b[-1]-a[-1]) for t in (lo,hi)]
    if max(z)<clip[0] or min(z)>clip[1]:
        return None
    _require(clip[0]<min(z) and max(z)<clip[1], "front_clip_crossing")
    return lo,hi,a,b


def _depth(item,t):
    return item[2][3]+t*(item[3][3]-item[2][3])


def _support(indices, item, t):
    weights = [u+t*(v-u) for u,v in zip(item[2],item[3])]
    return {int(i):w for i,w in zip(indices,weights) if w}


def trace_profile(arrays, view, clip, ends, material, expected, *, spans_out=None):
    """Return one verification ray per distinct winning interval."""
    origins, direction = _rays(view, ends)
    pieces, cuts = {}, {Q(0),Q(1)}
    triangles = arrays["triangles"]
    for index in _possible(arrays, view, ends):
        corners = [_point(a) for a in arrays["world"][triangles[index]]]
        item = _piece(corners,origins,direction,clip)
        if item is not None:
            cuts.update(item[:2])
            pieces[int(index)] = item

    boundaries = sorted(cuts)
    spans = []
    for lo,hi in zip(boundaries,boundaries[1:]):
        mid = (lo+hi)/2
        active = sorted((_depth(item,mid),face) for face,item in pieces.items()
                        if item[0]<=mid<=item[1])
        _require(active and (len(active)==1 or active[0][0]<active[1][0]), "gap_or_tie")
        winner = active[0][1]
        _require(int(arrays["material_slots"][winner])==material, "wrong_front_material")
        for t in (lo,hi):
            z = _depth(pieces[winner],t)
            for face,item in pieces.items():
                if face==winner or not item[0]<=t<=item[1]:
                    continue
                other = _depth(item,t)
                _require(z<=other, "interior_occlusion")
                if z==other:
                    _require(_support(triangles[winner],pieces[winner],t)==
                             _support(triangles[face],item,t), "unrelated_contact")
        if spans and winner==spans[-1][0]:
            spans[-1] = winner, spans[-1][1], hi
        else:
            if spans:
                a,b = (triangles[i].tolist() for i in (spans[-1][0],winner))
                links = set(zip(a,a[1:]+a[:1])) & set(zip(b[1:]+b[:1],b))
                _require(len(links)==1,"no_oriented_shared_edge")
            spans.append((winner,lo,hi))
    _require([i for i,_,_ in spans]==expected, "unsupported_path")
    if spans_out is not None:
        spans_out.extend(spans)
    return [(i,[float(Q(x)+(hi+lo)/2*(Q(y)-Q(x))) for x,y in zip(*ends)])
            for i,lo,hi in spans]
