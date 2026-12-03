"""Independent material points and continuous guide checks on actual readbacks."""
from __future__ import annotations

from fractions import Fraction as Q

import numpy as np

from material061 import barycentric, evaluate, flat, polygon_cycle, require, signed_triangle
from lineage061 import exact_address


def _affine_address(address, child):
    return barycentric(address,tuple(map(flat,child.bary)))


def _point_at(address, children, vertices, scale):
    hits=[]
    for child in children:
        weights=_affine_address(address,child)
        if min(weights)>=0:
            hits.append((child.row,evaluate(weights,vertices[list(child.nodes)])))
    require(bool(hits),"No actual child covers this declared original material point")
    value=hits[0][1]
    require(all(np.linalg.norm((node-value)*scale)<=1e-8 for _,node in hits),
            "Adjacent child surfaces disagree at the same marked material point")
    return value,[number for number,_ in hits]


def measure_mark(mark, parents, original, zero, current, scale, outward):
    row=mark["triangle"]
    position=exact_address(mark["barycentric"])
    reference=evaluate(position,original.loop_xyz(original.raw_face(row).loops))
    before, off=_point_at(flat(position),parents[row],zero["world"],scale)
    after, on=_point_at(flat(position),parents[row],current["world"],scale)
    direction=np.asarray(outward,dtype=np.float64)
    require(direction.shape==(3,) and abs(float(direction@direction)-1.)<=1e-9,
            "Declared independent outward axis is not a unit vector")
    delta=(after-before)*scale
    off_error=(before-reference)*scale
    projected=float(delta@direction)
    magnitude=float(np.linalg.norm(delta))
    expected=mark.get("requested_outward_mm")
    return {"native_mark":mark,"before_children":off,"active_children":on,
            "actual_outward_detail_mm":projected,"observed_detail_motion_mm":magnitude,
            "zero_drift_mm":float(np.linalg.norm(off_error)),
            "remaining_to_public_mark_mm":(float(expected)-projected if expected is not None else None)}


def clip_to_child(p,q,child):
    triangle=tuple(map(flat,child.bary))
    lower,upper=Q(0),Q(1)
    for a,b in polygon_cycle(triangle):
        s,t=signed_triangle(a,b,p),signed_triangle(a,b,q)
        if s<0 and t<0:
            return None
        if s<0:
            lower=max(lower,s/(s-t))
        elif t<0:
            upper=min(upper,s/(s-t))
    return (lower,upper) if lower<=upper else None


def _interval_position(p,q,ratio):
    return tuple(x+ratio*(y-x) for x,y in zip(p,q,strict=True))


def project_guide(segments, parents, original, zero, current, scale):
    evidence=[]
    for segment in segments:
        row=segment["native_triangle"]
        if row not in parents or segment.get("status","measured")!="measured":
            evidence.append({"segment":segment,"status":"unknown_original_material_support"})
            continue
        # Public independent registration pins rational barycentric endpoints.
        start,end=(flat(tuple(Q(value) for value in segment[key]))
                   for key in ("start_barycentric","end_barycentric"))
        require(start!=end,"A frozen guide segment has zero material length")
        child_interval=[]
        for child in parents[row]:
            part=clip_to_child(start,end,child)
            if part is not None and part[0]!=part[1]:
                child_interval.append((part,child.row))
        checked=[]
        cover=Q(0)
        maximum=0.
        zero_error=0.
        for (lo,hi),child in sorted(child_interval):
            require(lo<=cover,"Actual subdivision leaves a gap in the frozen guide trace")
            points=[]
            for place in (lo,hi):
                target=_interval_position(start,end,place)
                off,ofaces=_point_at(target,parents[row],zero["world"],scale)
                on,afaces=_point_at(target,parents[row],current["world"],scale)
                x,y=target
                original_point=evaluate((1-x-y,x,y),original.loop_xyz(original.raw_face(row).loops))
                displacement=float(np.linalg.norm((on-off)*scale))
                drift=float(np.linalg.norm((off-original_point)*scale))
                maximum=max(maximum,displacement)
                zero_error=max(zero_error,drift)
                points.append({"t":str(place),"zero_native_children":ofaces,"active_native_children":afaces,
                               "detail_motion_mm":displacement,"zero_geometry_error_mm":drift})
            checked.append({"child":child,"endpoint_witnesses":points})
            cover=max(cover,hi)
        require(cover==1,"The actual native triangles did not cover the complete real surface trace")
        evidence.append({"segment":segment,"status":"measured","continuous_maximum_motion_mm":maximum,
                         "zero_geometry_error_mm":zero_error,"native_child_spans":checked})
    values=[segment["continuous_maximum_motion_mm"] for segment in evidence if segment["status"]=="measured"]
    return {"all_source_segments_checked":len(values)==len(segments),
            "continuous_maximum_motion_mm":max(values,default=None),"original_sourced_segments":evidence,
            "proof": "Piecewise affine segment coverage and exact source locations. The world-space displacement norm reaches a maximum at one of the material piece endpoints."}
