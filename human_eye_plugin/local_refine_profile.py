"""Read-only orthographic cross-sections with continuous native first-surface checks."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import sqrt
from time import perf_counter_ns

import numpy as np


_MAX_CLIPPED_TRIANGLES = 384


class _Unknown(ValueError):
    def __init__(self, reason, **details):
        super().__init__(reason)
        self.details = details


def _dot(a, b):
    return sum(i*j for i,j in zip(a,b,strict=True))


def _cross(a, b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def _cross_xy(a, b):
    return a[0]*b[1]-a[1]*b[0]


def _fraction_row(values):
    return tuple(Fraction(float(x)) for x in values)


@dataclass(frozen=True)
class _Span:
    left: Fraction
    right: Fraction
    base: Fraction
    slope: Fraction
    owner: str | None
    face: int
    vertices: tuple[int, ...]
    weights: tuple
    permitted: bool

    def depth(self, offset):
        return self.base+self.slope*offset

    def address(self, offset):
        return tuple(a+b*offset for a,b in self.weights)

    def material_point(self, offset):
        return dict((vertex,value) for vertex,value in zip(self.vertices,self.address(offset),strict=True) if value)


def _block(data, *, material=False):
    world = np.asarray(data["world"],dtype=np.float64)
    triangles = np.asarray(data["triangles"])
    if (world.ndim!=2 or world.shape[1]!=3 or triangles.ndim!=2 or triangles.shape[1]!=3
            or triangles.dtype.kind not in "iu" or np.any(triangles<0)
            or np.any(triangles>=len(world)) or not np.isfinite(world).all()):
        raise ValueError("unverified_native_scene_triangles")
    materials = np.asarray(data["material_slots"]) if material else None
    if material and (materials.shape!=(len(triangles),) or materials.dtype.kind not in "iu"):
        raise ValueError("unverified_subject_material_slots")
    return world,triangles,materials


def _dual(tangent, other, outward):
    basis = [_fraction_row(axis) for axis in (tangent,other,outward)]
    numerators = [_cross(basis[i],basis[j]) for i,j in ((1,2),(2,0),(0,1))]
    determinant = _dot(basis[0],numerators[0])
    if determinant==0:
        raise ValueError("registered_profile_basis_is_degenerate")
    return tuple(tuple(value/determinant for value in row) for row in numerators)


def _cross_at_zero(points):
    x = [a for a,b,_ in points if b==0]
    for i,j in ((0,1),(1,2),(2,0)):
        a,b,_=points[i]
        c,d,_=points[j]
        if b*d<0:
            x.append((a*d-c*b)/(d-b))
    return x


def _clip(projected, radius, owner, face, corners, permitted):
    xy = [(x,y) for x,y,_ in projected]
    det = _cross_xy((xy[1][0]-xy[0][0],xy[1][1]-xy[0][1]),(xy[2][0]-xy[0][0],xy[2][1]-xy[0][1]))
    if det==0:
        points=_cross_at_zero(projected)
        if not points:
            return None
        left,right=max(-radius,min(points)),min(radius,max(points))
        # A conservative upper bound for an edge-on layer. It can be ignored
        # only after proving that it stays behind the complete first surface.
        return (_Span(left,right,max(p[2] for p in projected),Fraction(0),owner,face,(),(),False)
                if left<=right else None)
    weights=tuple((_cross_xy(xy[i],xy[j])/det,(xy[i][1]-xy[j][1])/det) for i,j in ((1,2),(2,0),(0,1)))
    left,right=-radius,radius
    for a,b in weights:
        if b>0:
            left=max(left,-a/b)
        elif b<0:
            right=min(right,-a/b)
        elif a<0:
            return None
    if left>right:
        return None
    depth=[p[2] for p in projected]
    return _Span(left,right,_dot(depth,[a for a,b in weights]),_dot(depth,[b for a,b in weights]),
                 owner,face,tuple(map(int,corners)),weights,permitted)


def _spans(blocks, anchor, dual, radius, outward, allowed_faces):
    spans=[]
    float_basis=np.array(dual,dtype=np.float64)
    float_anchor=np.array(anchor,dtype=np.float64)
    float_radius=np.nextafter(float(radius),np.inf)
    bbox_count=0
    for owner,(world,triangles,_) in blocks:
        projected=(world-float_anchor)@float_basis.T
        # The filters reject only boxes separated by more than a conservative
        # bound for the float subtraction, products and additions. Every kept
        # native vertex is then projected from its exact represented value.
        scale=np.max(np.abs(world),initial=0)+np.max(np.abs(float_anchor),initial=0)+1
        pad=64*np.finfo(float).eps*scale*max(1.,float(np.abs(float_basis).sum()))
        tested=projected[triangles]
        keep=(tested[:,:,0].min(axis=1)<=float_radius+pad)&(tested[:,:,0].max(axis=1)>=-float_radius-pad)
        keep&=(tested[:,:,1].min(axis=1)<=pad)&(tested[:,:,1].max(axis=1)>=-pad)
        cache={}
        for i in np.flatnonzero(keep):
            bbox_count+=1
            ids=triangles[i]
            if owner is None and allowed_faces[i]:
                xyz=world[ids]
                n=np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0])
                permitted=bool(n@outward>(.25+2.e-9)*np.linalg.norm(n))
            else:
                permitted=False
            corners=[]
            for vertex in ids:
                if vertex not in cache:
                    delta=tuple(a-b for a,b in zip(_fraction_row(world[vertex]),anchor,strict=True))
                    cache[vertex]=tuple(_dot(delta,row) for row in dual)
                corners.append(cache[vertex])
            span=_clip(corners,radius,owner,int(i),ids,permitted)
            if span is not None:
                spans.append(span)
                if len(spans)>_MAX_CLIPPED_TRIANGLES:
                    raise _Unknown("section_candidate_work_limit",clipped_triangles=len(spans),bbox_candidates=bbox_count)
    return spans,bbox_count


def _shared_skin_edges(triangles, used):
    edges={}
    for i,(a,b,c) in enumerate(triangles.tolist()):
        for u,v in ((a,b),(b,c),(c,a)):
            key=(min(u,v),max(u,v))
            if key in used:
                edges.setdefault(key,[]).append((i,u,v))
    return {frozenset((a[0],b[0])) for touches in edges.values() if len(touches)==2
            for a,b in (touches,) if a[0]!=b[0] and a[1]==b[2] and a[2]==b[1] and a[1]!=a[2]}


def _same_locus_group(rows, x, shared):
    if not all(row.permitted for row in rows):
        return False
    point=rows[0].material_point(x)
    if any(row.material_point(x)!=point for row in rows[1:]):
        return False
    seen={rows[0].face}
    queue=[rows[0].face]
    pending={row.face for row in rows[1:]}
    for i in queue:
        connected={j for j in pending if frozenset((i,j)) in shared}
        queue.extend(connected)
        pending-=connected
    return not pending and bool(seen)


def _receipt(span, offset):
    return {"source_triangle":span.face,"source_vertices":list(span.vertices),
            "barycentric":[float(x) for x in span.address(offset)]}


def _raise_layer(span, left, right, scale, reason):
    raise _Unknown(reason, at_interval_mm=[float(left*scale),float(right*scale)],
                   foremost_owner=span.owner,source_triangle=span.face)


def _front(rows, x, shared, epsilon, scale):
    if not rows:
        raise _Unknown("first_layer_not_covered", at_mm=float(x*scale))
    height=max(row.depth(x) for row in rows)
    top=[row for row in rows if row.depth(x)==height]
    first=min(top,key=lambda row:(row.owner is not None,row.face))
    if any(row.owner is not None for row in top):
        _raise_layer(next(row for row in top if row.owner is not None),x,x,scale,"foreign_first_layer")
    if not all(row.permitted for row in top):
        _raise_layer(next(row for row in top if not row.permitted),x,x,scale,"unverified_or_protected_first_skin")
    if not _same_locus_group(top,x,shared):
        _raise_layer(first,x,x,scale,"multiple_first_native_surfaces")
    for other in rows:
        if other not in top and height-other.depth(x)<=epsilon:
            _raise_layer(other,x,x,scale,"first_layer_depth_ambiguous")
    return first,top,height


def _at(spans,x):
    return [span for span in spans if span.left<=x<=span.right]


def _section(blocks, allowed_faces, basis, anchor, radius, outward, scale, epsilon, registered):
    spans,bbox_count=_spans(blocks,anchor,basis,radius,outward,allowed_faces)
    face_candidates={span.face for span in spans if span.owner is None and span.permitted}
    faces=blocks[0][1][1]
    used=set()
    for a,b,c in faces[sorted(face_candidates)]:
        used.update((min(i,j),max(i,j)) for i,j in ((a,b),(b,c),(c,a)))
    shared=_shared_skin_edges(faces,used)
    stops=sorted({-radius,Fraction(0),radius,*[x for span in spans for x in (span.left,span.right)]})
    # Clip endpoints partition the domain into intervals with constant
    # membership. Every competing depth difference is affine on each interval.
    # Checking both ends against its interior winner certifies all t, not
    # just the center and the final two rays.
    events={x:_front(_at(spans,x),x,shared,epsilon,scale) for x in stops}
    strips=[]
    for left,right in zip(stops,stops[1:]):
        x=(left+right)/2
        active=_at(spans,x)
        first,seam,_=_front(active,x,shared,epsilon,scale)
        for endpoint in (left,right):
            boundary=events[endpoint][1]
            if first not in boundary or any(other not in boundary for other in seam):
                _raise_layer(first,left,right,scale,"different_first_layer_within_interval")
        for other in active:
            if other in seam:
                if any(first.depth(t)!=other.depth(t) or first.material_point(t)!=other.material_point(t)
                       for t in (left,right)):
                    _raise_layer(other,left,right,scale,"crossing_first_surfaces_inside_interval")
            elif any(first.depth(t)-other.depth(t)<=epsilon for t in (left,right)):
                _raise_layer(other,left,right,scale,"first_layer_depth_ambiguous_inside_interval")
        strips.append((left,right,first))
    center_faces=events[Fraction(0)][1]
    chosen=next((row for row in center_faces if row.face==registered),None)
    if chosen is None:
        raise _Unknown("central_first_hit_is_not_registered_source_face")
    h0=events[-radius][2]
    h1=events[radius][2]
    mid=events[Fraction(0)][2]
    profile=[(x,events[x][2]-(h0+(h1-h0)*(x+radius)/(2*radius))) for x in stops]
    low,height=min(profile,key=lambda pair:(pair[1],abs(pair[0]),pair[0]))
    path=[]
    for _,_,row in strips:
        if not path or path[-1]!=row.face:
            path.append(row.face)
    body={"status":"measured","center_sag_mm":float((h0/2+h1/2-mid)*scale),
          "lowest_relative_height_mm":float(height*scale),
          "lowest_offset_mm":float(low*scale),"lowest_source":_receipt(events[low][0],low),
          "chord_endpoint_depths_mm":[float(h0*scale),float(h1*scale)],
          "center_outward_depth_mm":float(mid*scale),
          "landmarks":[_receipt(events[-radius][0],-radius),_receipt(chosen,0),_receipt(events[radius][0],radius)],
          "profile_xy_mm":[[float(x*scale),float(h*scale)] for x,h in profile],
          "continuous_native_face_path":path,"bbox_candidates":bbox_count,"clipped_triangles":len(spans),
          "verified_full_intervals":len(strips)}
    return body,strips


def _drift(before, after, original, scale):
    cache={}
    max_squared=Fraction(0)
    end_at=Fraction(0)
    i=j=0
    while i<len(before) and j<len(after):
        low,high,a=before[i]
        start,stop,b=after[j]
        left,right=max(low,start),min(high,stop)
        if left<=right:
            for x in (left,right):
                course=a.material_point(x)
                change=b.material_point(x)
                keys=course.keys() | change.keys()
                for vertex in keys:
                    if vertex not in cache:
                        cache[vertex]=_fraction_row(original[vertex])
                delta=[sum((change.get(vertex,0)-course.get(vertex,0))*cache[vertex][dim] for vertex in keys)
                       for dim in range(3)]
                value=_dot(delta,delta)
                if value>max_squared:
                    max_squared,end_at=value,x
        if high<=stop:
            i+=1
        if stop<=high:
            j+=1
    return max_squared*scale**2,end_at*scale


def compare_profiles(before, after, *, registered_triangle, barycentric, allowed_vertices, protected_vertices,
                     outward_world, tangent_axes_world, radius_m, units_m, scene_identity_verified,
                     material_drift_limit_mm, depth_uncertainty_mm, comparison_uncertainty_mm):
    """Compare each frozen line against its own endpoint chord on the native first skin."""
    begun=perf_counter_ns()
    result={"status":"unknown","meaning":"Same-view local shape relative to each endpoint chord.",
            "reference_target_depth_mm":None,"writes":0,"requests_further_edit":False,"sections":{}}

    def complete(status,reason=None):
        return {**result,"status":status,"wall_ns":perf_counter_ns()-begun,**({"reason":reason} if reason else {})}

    if scene_identity_verified is not True:
        return complete("unknown","same_pose_native_scene_or_foreground_capture_unverified")
    try:
        axis_items=list(tangent_axes_world.items()) if isinstance(tangent_axes_world,dict) else list(
            zip(("horizontal","vertical"),tangent_axes_world,strict=True))
        if len(axis_items)!=2 or len({label for label,_ in axis_items})!=2:
            raise ValueError("frozen_tangent_axes_unverified")
        outward=np.asarray(outward_world,dtype=np.float64)
        basis=np.array([axis_items[0][1],axis_items[1][1],outward],dtype=np.float64)
        if basis.shape!=(3,3) or not np.allclose(basis@basis.T,np.eye(3),atol=2e-6,rtol=0):
            raise ValueError("frozen_tangent_axes_unverified")
        controls=[float(v) for v in (radius_m,units_m,material_drift_limit_mm,depth_uncertainty_mm,comparison_uncertainty_mm)]
        if (not all(np.isfinite(controls)) or min(controls)<0 or radius_m<=0 or units_m<=0
                or comparison_uncertainty_mm<4*depth_uncertainty_mm):
            raise ValueError("native_section_scale_or_bound_invalid")
        b0,b1=(_block(item["subject"],material=True) for item in (before,after))
        original,faces,materials=b0
        if (type(registered_triangle) is not int or not 0<=registered_triangle<len(faces)
                or not np.array_equal(b1[1],faces) or not np.array_equal(b1[2],materials)
                or b1[0].shape!=original.shape):
            raise ValueError("native_subject_triangle_or_material_mapping_changed")
        for name in ("polygons","triangle_loops"):
            a,b=before["subject"].get(name),after["subject"].get(name)
            if (a is not None or b is not None) and not np.array_equal(a,b):
                raise ValueError("native_subject_polygon_or_corner_mapping_changed")
        if any(type(name) is not str or not name for view in (before,after) for name in view["occluders"]):
            raise ValueError("unverified_native_scene_owner_identity")
        blocks0,blocks1=([(None,root),*[(name,_block(data)) for name,data in view["occluders"].items()]]
                         for root,view in ((b0,before),(b1,after)))
        allowed,protected=(np.asarray(v) for v in (allowed_vertices,protected_vertices))
        if (any(v.shape!=(len(original),) or v.dtype!=np.dtype(bool) for v in (allowed,protected))
                or (allowed&protected).any()):
            raise ValueError("registered_skin_or_protection_scope_unverified")
        allowed_faces=(allowed&~protected)[faces].all(axis=1)&(materials==materials[registered_triangle])
        weights=_fraction_row(barycentric)
        if len(weights)!=3 or min(weights)<0 or abs(float(sum(weights))-1)>1e-5:
            raise ValueError("unverified_registered_barycentric")
        weights=tuple(w/sum(weights) for w in weights)
        vertices=[_fraction_row(row) for row in original[faces[registered_triangle]]]
        anchor=tuple(_dot(values,weights) for values in zip(*vertices,strict=True))
        scale=Fraction(float(units_m))*1000
        radius=Fraction(float(radius_m))/Fraction(float(units_m))
        epsilon=Fraction(float(depth_uncertainty_mm))/scale
    except (ArithmeticError,IndexError,KeyError,TypeError,ValueError) as exc:
        return complete("unknown",str(exc))

    result.update(registered_triangle=registered_triangle,origin_world=[float(x) for x in anchor],
                  units_m=float(units_m),depth_uncertainty_mm=float(depth_uncertainty_mm),
                  per_draft_sag_uncertainty_mm=float(2*depth_uncertainty_mm),
                  comparison_uncertainty_mm=float(comparison_uncertainty_mm),
                  material_drift_limit_mm=float(material_drift_limit_mm))
    for axis,(label,direction) in enumerate(axis_items):
        dual=_dual(direction,axis_items[1-axis][1],outward)
        for divisor in (4,2):
            halfspan=radius/divisor
            evidence={"orientation":label,"full_width_mm":float(2*halfspan*scale),"half_span_mm":float(halfspan*scale),
                      "tangent_world":np.asarray(direction,dtype=float).tolist()}
            arrays=[]
            for key,blocks in (("before",blocks0),("after",blocks1)):
                try:
                    endpoint,strips=_section(blocks,allowed_faces,dual,anchor,halfspan,outward,scale,epsilon,registered_triangle)
                    arrays.append(strips)
                    evidence[key]=endpoint
                except _Unknown as exc:
                    details=dict(exc.details)
                    if str(exc)=="unverified_or_protected_first_skin":
                        source=details["source_triangle"]
                        points=faces[source]
                        details["protected_vertex_on_face"]=bool(protected[points].any())
                        details["leaves_registered_region"]=not bool(allowed[points].all())
                        details["changes_material_slot"]=bool(materials[source]!=materials[registered_triangle])
                    evidence[key]={"status":"unknown","reason":str(exc),**details}
            if len(arrays)!=2:
                evidence.update(status="unknown",reason="first_layer_or_continuity_unverified")
            else:
                squared,at=_drift(*arrays,original,scale)
                limits=Fraction(float(material_drift_limit_mm))
                evidence["material_point_drift"]={"max_mm":sqrt(float(squared)),"at_offset_mm":float(at),
                    "basis":"Actual sight-line barycentrics mapped into the selected original material surface."}
                if squared>limits**2:
                    evidence.update(status="unknown",reason="same_sightline_material_point_drift_exceeds_limit")
                else:
                    a,b=(evidence[m] for m in ("before","after"))
                    delta=a["center_sag_mm"]-b["center_sag_mm"]
                    before_low,after_low=(m["lowest_relative_height_mm"] for m in (a,b))
                    evidence.update(status="measured",center_sag_decrease_mm=delta,
                                    center_outward_motion_mm=b["center_outward_depth_mm"]-a["center_outward_depth_mm"],
                                    lowest_relative_height_increase_mm=after_low-before_low,
                                    shape_change=("within_error" if abs(delta)<=comparison_uncertainty_mm else
                                                  "shallower_at_center" if delta>0 else "deeper_at_center"))
            result["sections"][f"{label}_radius_div_{divisor}"]=evidence
    return complete("measured" if any(row["status"]=="measured" for row in result["sections"].values()) else "unknown")
