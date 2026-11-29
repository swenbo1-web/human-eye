"""Verify each foreground certificate against independently projected geometry and every excluded pixel."""
from collections import Counter
from fractions import Fraction as F
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blind_foreground import OLD
from foreground_feedback import project,patch_rows
from hit_face_study import address_set,clip
from probe_review import signed

def polygon_area(poly):
    return sum((a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,poly[1:]+poly[:1])),F(0))/2

def convex_clip(subject,limiter):
    if len(subject)<3 or len(limiter)<3:return []
    sign=1 if polygon_area(limiter)>0 else -1
    for a,b in zip(limiter,limiter[1:]+limiter[:1]):
        subject=clip(subject,lambda p:sign*signed(a,b,p))
    return subject

def z_of(tri,p):
    a,b,c=tri;det=signed(a,b,c)
    return (a[3]*signed(b,c,p)+b[3]*signed(c,a,p)+c[3]*signed(a,b,p))/det

def inside_or_on(poly,p):
    sign=1 if polygon_area(poly)>0 else -1
    return all(sign*signed(a,b,p)>=0 for a,b in zip(poly,poly[1:]+poly[:1]))

def same_polygon(left,right):
    assert abs(polygon_area(left))==abs(polygon_area(right))>0
    assert all(inside_or_on(left,p) for p in right) and all(inside_or_on(right,p) for p in left)

def mesh_points(mesh,row):
    return [tuple(map(F,mesh["vertices"][i])) for i in mesh["faces"][row]]

def coplanar_and_linked(mesh,seed,parent,row):
    common=set(mesh["faces"][parent])&set(mesh["faces"][row])
    assert len(common)==2
    incident=[i for i,tri in enumerate(mesh["faces"]) if common<=set(tri)]
    assert sorted(incident)==sorted((row,parent))
    a,b,c=map(lambda p:np.asarray(p,dtype=object),mesh_points(mesh,seed))
    ab=b-a;ac=c-a
    cross=(ab[1]*ac[2]-ab[2]*ac[1],ab[2]*ac[0]-ab[0]*ac[2],ab[0]*ac[1]-ab[1]*ac[0])
    assert any(cross)
    for p in mesh_points(mesh,row):assert sum(n*(x-o) for n,x,o in zip(cross,p,a))==0

def check_work(local,work,product,cap):
    fg=local.get("foreground_feedback")
    if fg is None:
        assert work.get("focus_foreground_feedback_samples",0)==0
        return
    binding=fg["binding"];public=product["binding"]
    assert binding["capture_state"]==public["capture_state"]==cap["capture_state"]
    assert binding["scene_revision"]==public["scene_revision"]==cap["revision"]
    assert binding["display_identity"]==public["display_identity"]
    assert binding["ordered_geometry_sha256"]==product["facts"]["focus"]["region_ref"]["ordered_geometry_sha256"]
    known={f["host_binding_sha256"] for f in product["constructed_frames"]+product["frames"]}
    assert binding["binding_sha256"] in known
    assert fg["initial_samples"]+fg["feedback_samples"]+fg["ordinary_remainder_samples"]==local["samples_checked"]<=64
    assert all(fg[k]>=0 for k in ("initial_samples","feedback_samples","ordinary_remainder_samples"))
    assert work["focus_foreground_feedback_samples"]==fg["feedback_samples"]
    assert work["focus_foreground_feedback_faces"]==fg["faces_checked"] and work["focus_foreground_feedback_span_checks"]==fg["span_checks"]
    total=0;faces=0;initial=0;certs=0
    for name,trial in local["candidates"].items():
        cand=fg["candidates"].get(name)
        if trial["eligible_pixel_centres"]>=16:initial+=min(16,len(trial['samples']))
        if not cand:continue
        owners={v["object_index"] for v in cand["seed_samples"]}
        assert len(owners)<=fg["owner_limit"]
        faces+=sum(len(cap["meshes"][o]["faces"]) for o in owners)
        certs+=sum(v["state"]=="strictly_foreground" for v in cand["sources"])
        if cand["feedback_sample_range"] is not None:
            low,high=cand["feedback_sample_range"]
            assert 0<=low<=high<=len(trial["samples"])
            total+=high-low
    assert total==fg["feedback_samples"] and initial==fg["initial_samples"]
    assert faces==fg["faces_checked"]<=fg["face_limit"] and certs==fg["certified_faces"]
    assert (fg["owner_limit"],fg["face_limit"],fg["scanline_limit"],fg["span_check_limit"])==(4,128,8192,8192)
    assert 0<=fg["span_checks"]<=fg["span_check_limit"] and 0<=fg["scanlines_checked"]<=fg["scanline_limit"]

def verify_feedback(stage,local,entry,pose,cap,target_key,target_triangle,support,maximum,visible,rows):
    fg=local.get("foreground_feedback")
    if fg is None or pose["name"] not in fg["candidates"]:return {"used":False}
    d=fg["candidates"][pose["name"]]
    meshlist=cap["meshes"];disp={p["host_id"]:p["visible_get"] for p in cap["display_snapshot"]["objects"]}
    patch=[tuple(map(F,q)) for q in entry["projected_support_xy_px_exact"]]
    trgt=project(pose,target_triangle)
    w,h=pose["size_px"]
    grid={((2*r+1)*h//16,(2*c+1)*w//16) for r in range(8) for c in range(8)}
    eligible=address_set(patch_rows(pose,[patch]))-grid
    assert len(eligible)==entry["eligible_pixel_centres"]
    initial={(r,c) for r,c,*_ in rows[:min(16,len(rows))]}
    untested=eligible-initial
    raw_seeds={};seen={};accounted=set();counts=Counter();edges=0;mins=[];margins=[];rejected=[]
    for seed in d["seed_samples"]:
        o,f=seed["object_index"],seed["source_triangle_index"];i=seed["sample_index"]
        assert type(i) is int and 0<=i<min(16,len(rows))
        assert rows[i]==(seed["row"],seed["column"],o,f,seed["depth_m"],False)
        assert disp[meshlist[o]["object_id"]] and 0<=f<len(meshlist[o]["faces"])
        assert (o,f) not in raw_seeds
        raw_seeds[o,f]=i
    for evidence in d["sources"]:
        o,f,s=evidence["object_index"],evidence["source_triangle_index"],evidence["seed_source_triangle_index"]
        m=meshlist[o];key=o,f;via=evidence["via_source_triangle_index"]
        assert (o,s) in raw_seeds and key!=target_key and key not in seen
        if via is None:assert s==f
        else:
            assert (o,via) in seen and seen[o,via]==s
            coplanar_and_linked(m,s,via,f);edges+=1
        seen[key]=s;state=evidence["state"];counts[state]+=1
        if state not in ("depth_not_strict","strictly_foreground"):
            assert not evidence.get("excluded_spans")
            continue
        block=project(pose,mesh_points(m,f))
        assert all(-1<p[2]<1 and p[3]>0 for p in [*block,*trgt])
        overlap=convex_clip(convex_clip(patch,[v[:2] for v in trgt]),[v[:2] for v in block])
        logged=[tuple(map(F,q)) for q in evidence["overlap_xy_px_exact"]]
        same_polygon(overlap,logged)
        gaps=[z_of(trgt,v)-z_of(block,v) for v in overlap]
        low,high=min(gaps),max(gaps);margin=F(evidence["depth_guard_m_exact"])
        scale=max(F(w*w)/abs(signed(*trgt)),F(w*w)/abs(signed(*block)),1)
        assert margin==max(v[3] for v in [*block,*trgt])*scale/2**36
        assert low==F(evidence["min_depth_gap_m_exact"]) and high==F(evidence["max_depth_gap_m_exact"])
        if state=="depth_not_strict":
            assert low<=margin and not evidence.get("excluded_spans")
            rejected.append((float(low),float(high)))
            continue
        assert low>margin>0
        mins.append(float(low));margins.append(float(margin))
        # Reconstruct, from the independent polygon, every discrete subtraction this source may claim.
        expected=(address_set(patch_rows(pose,[overlap])) & untested)-accounted
        received=set()
        for r,a,b in evidence["excluded_spans"]:
            assert all(type(i) is int for i in (r,a,b)) and a<=b
            span={(r,c) for c in range(a,b+1)}
            assert not received&span
            received|=span
        assert received==expected,"excluded spans changed"
        assert not any(visible[rc] for rc in received),"visible pixel excluded"
        assert all(maximum[rc] for rc in received)
        accounted|=received
    assert len(accounted)==d["excluded_centres"]
    sample_range=d["feedback_sample_range"];follow=0
    if d["surviving_centres"] is not None:
        remainder=untested-accounted
        assert len(remainder)==d["surviving_centres"]
        if sample_range is not None:
            lo,hi=sample_range
            assert lo==len(initial) and all((r,c) in remainder for r,c,*_ in rows[lo:hi])
            follow=hi-lo
    return dict(used=True,state=d["state"],observed_sources=len(raw_seeds),visited_sources=len(seen),coplanar_links=edges,
                source_decisions=dict(counts),excluded_pixels=len(accounted),surviving=d["surviving_centres"],
                visible_pixels_excluded=0,actual_feedback_samples=follow,minimum_proven_gap_m=min(mins,default=None),
                tightest_guard_m=min(margins,default=None),unproved_gaps_m=rejected)
