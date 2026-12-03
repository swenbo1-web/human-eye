"""Independently check full fixed orthographic triangle interiors in the real Yunhex fixture."""
import argparse
from time import perf_counter_ns

import numpy as np

from yunhex069 import RAW, VIEWS, load, pin, put, read


def cross2(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def closure_intersection(poly, clipping):
    """Clip projected triangle by the three affine halfspaces of another triangle."""
    if cross2(clipping[1]-clipping[0],clipping[2]-clipping[0])<0:
        clipping=clipping[::-1]
    for a,b in zip(clipping,np.roll(clipping,-1,axis=0),strict=True):
        if not len(poly):
            break
        q=np.roll(poly,-1,axis=0)
        start,end=cross2(b-a,poly-a),cross2(b-a,q-a)
        src=[]
        for i,t in enumerate(start):
            if t>=0.:
                src.append(poly[i])
            if (t>=0.) != (end[i]>=0.):
                src.append(poly[i]+(q[i]-poly[i])*t/(t-end[i]))
        poly=np.asarray(src,dtype=float).reshape(-1,2)
    return poly


def get_cover(native, optics, skin_faces):
    faces=native["triangles"]
    world=native["world"]
    projection=np.array(optics["world_matrix"])[:3,:3]
    points=world@projection
    samples=points[faces]
    area=.5*cross2(samples[:,1,:2]-samples[:,0,:2],samples[:,2,:2]-samples[:,0,:2])
    lo=samples[:,:,:2].min(axis=1)
    hi=samples[:,:,:2].max(axis=1)
    clipped_interior=0
    border_ties=0
    nearest=None
    obstructions=[]
    non_resolved=[]
    tests=0
    for face in skin_faces:
        local=samples[face]
        assert abs(area[face])>=1e-12
        in_box=np.flatnonzero(np.all(lo<=hi[face],axis=1) & np.all(hi>=lo[face],axis=1))
        tests+=len(in_box)-1
        coeff=np.linalg.solve(np.pad(local[:,:2],((0,0),(0,1)),constant_values=1.),local[:,2])
        for contender in in_box:
            if contender==face or abs(area[contender])<1e-16:
                continue
            target=samples[contender]
            overlap=closure_intersection(local[:,:2],target[:,:2])
            if not len(overlap):
                continue
            comp=np.linalg.solve(np.pad(target[:,:2],((0,0),(0,1)),constant_values=1.),target[:,2])
            delta=np.pad(overlap,((0,0),(0,1)),constant_values=1.)@(coeff-comp)
            width_area=.5*abs(cross2(overlap,np.roll(overlap,-1,axis=0)).sum())
            if width_area<=1e-14:
                shared=np.intersect1d(faces[face],faces[contender])
                if len(shared) and np.min(delta)>=-2e-6:
                    border_ties+=1
                elif np.min(delta)<=2e-6:
                    non_resolved.append({"face":int(face),"other":int(contender),"min_gap_m":float(delta.min()),
                                         "area_m2":float(width_area),"shared_vertices":shared.tolist()})
                continue
            clipped_interior+=1
            minimum=float(delta.min())
            nearest=minimum if nearest is None else min(minimum,nearest)
            if minimum<=2e-6:
                obstructions.append({"face":int(face),"other":int(contender),"min_gap_m":minimum,
                                     "area_m2":float(width_area),"other_polygon":int(native["polygon_ids"][contender])})
    return {"corresponding_closed_triangles":len(skin_faces),"projected_box_tests":tests,
            "positive_area_pairs":clipped_interior,"max_tolerance_m":2e-6,
            "minimum_positive_area_gap_m":nearest,"accepted_native_shared_border_pairs":border_ties,
            "positive_area_near_or_blocked":obstructions,"unproven_nonshared_border":non_resolved}


def run(root):
    started=perf_counter_ns()
    src=root/"readback_private/normal_only"
    cap=read(src/"RESULT.json")
    native=load(src/"NATIVE.npz")
    custody=read(root/"VISIBILITY_AND_CUSTODY.json")
    polys=custody["scope_polygons"]
    target=np.flatnonzero(np.isin(native["polygon_ids"],polys))
    reports={role:get_cover(native,cap["views"][role],target) for role in VIEWS}
    put(root/"INDEPENDENT_ORTHOGRAPHIC_SUPPORT.json",{"scope_polygons":polys,"input":pin(src/"NATIVE.npz"),
        "native_scene_objects":sorted(cap["states"]["scene_lighting"])+["Subject","Camera 01","Camera 02"],
        "method_limit":"CPU double two-camera clipping with fixed margins. Tiny tie and positive overlap are preserved separately.",
        "readings":reports,"wall_ns":perf_counter_ns()-started})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    run(RAW/cli.parse_args().generation)
