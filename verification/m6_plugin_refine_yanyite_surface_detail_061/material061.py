"""Exact material partition and healthy overlay for independent 061 scoring."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, pairwise
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_plugin_refine_yanyite_patch_060"))

from overlay060 import (FourCornerSplit, area, require, same_native_domain,
                        signed_triangle)


Q = Fraction
SIMPLEX = ((Q(0),Q(0)),(Q(1),Q(0)),(Q(0),Q(1)))


def polygon_cycle(points):
    return pairwise((*points,points[0])) if points else ()


def signed_area(points):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in polygon_cycle(points))/2


def tidy(points):
    result=[]
    for point in points:
        if not result or result[-1]!=point:
            result.append(point)
    if len(result)>1 and result[0]==result[-1]:
        result.pop()
    return result


def intersect(subject, boundary):
    """Exact oriented convex polygon intersection, excluding duplicate vertices."""
    clip=boundary if signed_area(boundary)>0 else boundary[::-1]
    result=list(subject)
    for a,b in polygon_cycle(clip):
        if not result:
            break
        points=[]
        for p,q in polygon_cycle(result):
            ps,qs=signed_triangle(a,b,p),signed_triangle(a,b,q)
            if (ps<0)!=(qs<0):
                t=ps/(ps-qs)
                points.append(tuple(u+t*(v-u) for u,v in zip(p,q,strict=True)))
            if qs>=0:
                points.append(q)
        result=tidy(points)
    return result


def barycentric(point, triangle):
    a,b,c=triangle
    divisor=signed_triangle(a,b,c)
    require(divisor!=0,"An affine scoring triangle is degenerate")
    return (signed_triangle(point,b,c)/divisor,signed_triangle(a,point,c)/divisor,
            signed_triangle(a,b,point)/divisor)


def plain(values):
    return tuple(Q(value) for value in values)


def valid_address(values):
    weights=plain(values)
    require(len(weights)==3 and sum(weights)==1 and all(v>=0 for v in weights),
            "A child material position has an invalid original barycentric address")
    return weights


def point_uv(weights, vertices):
    return tuple(sum(w*p[i] for w,p in zip(weights,vertices,strict=True)) for i in range(2))


def flat(weights):
    return weights[1:]


def evaluate(weights, points):
    return np.asarray(weights,dtype=np.float64)@points


def convex_contains(triangle, point):
    return min(barycentric(point,triangle))>=0


@dataclass(frozen=True)
class Child:
    row: int
    nodes: tuple[int,int,int]
    bary: tuple[tuple[Fraction,Fraction,Fraction],...]


def child_map(source, actual, triangle_rows, declarations):
    """Bind every declared child to genuine saved triangle-node order, then validate partition."""
    table={}
    actual_world=np.asarray(actual["world"])
    actual_triangles=np.asarray(actual["triangles"])
    require(actual_world.ndim==2 and actual_world.shape[1]==3 and np.isfinite(actual_world).all()
            and actual_triangles.ndim==2 and actual_triangles.shape[1]==3
            and actual_triangles.dtype.kind in "iu" and actual_triangles.min()>=0
            and actual_triangles.max()<len(actual_world), "Invalid saved native detail mesh")
    used=set()
    for row in declarations:
        parent=row["parent_face"]
        require(type(parent) is int and parent in triangle_rows and parent not in table, "Unexpected or repeated parent")
        face=source.raw_face(parent)
        require(list(face.loops)==row["parent_loops"] and source.triangles[parent].tolist()==row["parent_vertices"],
                "Lineage parent disagrees with original authoritative native corners")
        children=[]
        for declaration in row["children"]:
            idx=declaration["triangle_row"]
            declared=tuple(declaration["node_indices"])
            require(type(idx) is int and 0<=idx<len(actual_triangles) and idx not in used and
                    len(declared)==3 and len(set(declared))==3 and list(declared)==actual_triangles[idx].tolist(),
                    "Readback source triangle does not match declared child order")
            used.add(idx)
            weights=tuple(map(valid_address,declaration["barycentric"]))
            require(len(weights)==3,"A native child has no parent material map")
            children.append(Child(idx,declared,weights))
        validate_partition(children,actual_world)
        table[parent]=children
    return table


def validate_partition(children, world):
    require(bool(children),"No readback triangles cover this original parent")
    points=[tuple(map(flat,part.bary)) for part in children]
    require(all(signed_area(triangle)>0 for triangle in points),
            "Child map has a flipped or degenerate material triangle")
    require(sum(map(signed_area,points))==Q(1,2),"Child material areas do not tile one closed original parent")
    for a,b in combinations(points,2):
        require(signed_area(intersect(a,b))==0,"Child material triangles have positive-area overlap")
    usage=Counter(tuple(sorted((p,q))) for tri in points for p,q in polygon_cycle(tri))
    for (a,b),count in usage.items():
        boundary=any(x==y==0 for x,y in zip((1-sum(a),*a),(1-sum(b),*b),strict=True))
        require(count==(1 if boundary else 2),"Child material mesh has an unpaired inner seam")
    positions={}
    for triangle,part in zip(points,children,strict=True):
        for point,index in zip(triangle,part.nodes,strict=True):
            actual=world[index]
            require(point not in positions or np.array_equal(actual,positions[point]),
                    "Coincident material positions split into different readback points")
            positions[point]=actual


def crosses_input(triangle, target_points, segments):
    """Exact closed-simplex test. The caller chooses the strict or direct denominator."""
    if any(convex_contains(triangle,point) for point in target_points):
        return True
    for a,b in segments:
        qa,qb=Q(0),Q(1)
        for x,y in polygon_cycle(triangle):
            low,high=signed_triangle(x,y,a),signed_triangle(x,y,b)
            if low<0 and high<0:
                qa=Q(1)
                qb=Q(0)
                break
            if low<0:
                qa=max(qa,low/(low-high))
            elif high<0:
                qb=min(qb,low/(low-high))
        if qa<=qb:
            return True
    return False


@dataclass(frozen=True)
class Tile:
    parent: int
    child: int | None
    before: np.ndarray
    current: np.ndarray
    target: np.ndarray
    area_mm2: float
    known: bool
    touches_input: bool


def _triangulate(points):
    if len(points)<3:
        return
    for i in range(1,len(points)-1):
        triangle=(points[0],points[i],points[i+1])
        if signed_area(triangle)!=0:
            yield triangle


def pair_tiles(before, healthy, actual, parents, rows, locations, segments, unknown, scale, *,
               changed_polygon=None):
    """Same native source footprint, and the same healthy physical areas for both states."""
    same_native_domain(before,healthy)
    split=FourCornerSplit(before,healthy,changed_polygon,scale) if changed_polygon is not None else None
    verified=[]
    native_basis=tuple((1-u-v,u,v) for u,v in SIMPLEX)
    unknown_reason={}
    for row in rows:
        face=before.raw_face(row)
        source=before.loop_xyz(face.loops)
        known=row not in unknown and row in parents
        if not known:
            unknown_reason[row]="frozen_visibility_unverified" if row in unknown else "missing_ordinary_readback_lineage"
        children=parents.get(row) or [Child(-1,(-1,-1,-1),native_basis)]
        ref=healthy.matching_face(face)
        legitimate_other=split is not None and face.polygon==split.polygon
        require(ref is not None or legitimate_other,
                "No verified healthy reference area for the exact original scored parent")
        if legitimate_other:
            material_uv=tuple(tuple(Q(float(x)) for x in uv) for uv in before.loop_uvs[list(face.loops)])
            choices=healthy.by_polygon[face.polygon]
        else:
            target=healthy.loop_xyz(face.loops)
        for child in children:
            parent_points=tuple(map(flat,child.bary))
            touches=crosses_input(parent_points,locations.get(row,()),segments.get(row,()))
            old=np.stack([evaluate(mark,source) for mark in child.bary])
            new=actual["world"][list(child.nodes)] if known else old.copy()
            if not legitimate_other:
                reference=np.stack([evaluate(mark,target) for mark in child.bary])
                result=area(reference,scale)
                verified.append(Tile(row,child.row,old,new,reference,result,known,touches))
                continue
            child_uv=tuple(point_uv(mark,material_uv) for mark in child.bary)
            received=Q(0)
            expected=abs(signed_area(child_uv))
            for tri in choices:
                ref_uv=tuple(tuple(Q(float(x)) for x in uv) for uv in healthy.loop_uvs[list(tri.loops)])
                region=intersect(child_uv,ref_uv)
                for piece in _triangulate(region):
                    factor=abs(signed_area(piece))
                    if not factor:
                        continue
                    received+=factor
                    existing=np.stack([evaluate(barycentric(loc,child_uv),old) for loc in piece])
                    changed=np.stack([evaluate(barycentric(loc,child_uv),new) for loc in piece])
                    reference=np.stack([evaluate(barycentric(loc,ref_uv),healthy.loop_xyz(tri.loops)) for loc in piece])
                    verified.append(Tile(row,child.row,existing,changed,reference,area(reference,scale),known,touches))
            require(received==expected and expected>0,"Exact UV common overlay did not cover this actual child")
    require(all(tile.area_mm2>0 and np.isfinite(tile.area_mm2) for tile in verified),
            "Reference-area measure contains a degenerate subtriangle")
    return verified,unknown_reason,split.receipt() if split else None


def strict_parent_exclusion(source, rows, mark_faces, guide_faces):
    touched=set(mark_faces)|set(guide_faces)
    excluded_corners={v for row in touched for v in source.triangles[row]}
    return set(row for row in rows if row in touched or excluded_corners.intersection(source.triangles[row]))
