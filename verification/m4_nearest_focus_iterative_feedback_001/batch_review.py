"""Reconstruct each camera's remaining address set and strict foreground halfspaces in observation order."""
from collections import Counter
from fractions import Fraction as F
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from independent_inputs import full_mask
from numerical_boundaries import fixed_grid, rounded_first
from feedback_proof import convex_clip, same_polygon, mesh_points, coplanar_and_linked, polygon_area, z_of, signed
from foreground_feedback import project, patch_rows
from hit_face_study import clip, address_set

def poly(raw):return [tuple(map(F,p)) for p in raw]
def height(tri,p,component):
    a,b,c=tri
    return (a[component]*signed(b,c,p)+b[component]*signed(c,a,p)+c[component]*signed(a,b,p))/signed(a,b,c)

def validate_face(record,pose,support,target_tri,block_tri):
    outcome=record["state"]
    overlap=convex_clip(convex_clip(support,[v[:2] for v in target_tri]),[v[:2] for v in block_tri])
    if "overlap_xy_px_exact" not in record:
        assert outcome!="strictly_foreground" and not record.get("excluded_spans")
        return set(),False
    same_polygon(overlap,poly(record["overlap_xy_px_exact"]))
    gap=lambda xy:z_of(target_tri,xy)-z_of(block_tri,xy)
    radius=max(abs(q[3]) for q in block_tri+target_tri)
    w=pose["size_px"][0]
    margin=radius*max(F(w*w)/abs(signed(*target_tri)),F(w*w)/abs(signed(*block_tri)),1)/2**36
    guard=F(1,2**32);gaps=list(map(gap,overlap));low,high=min(gaps),max(gaps)
    assert F(record["depth_guard_m_exact"])==margin>0 and F(record["clip_guard_ndc_exact"])==guard
    assert low==F(record["min_depth_gap_m_exact"]) and high==F(record["max_depth_gap_m_exact"])
    if outcome!="strictly_foreground":
        assert not record.get("excluded_spans")
        return set(),False
    front=overlap
    for field in (lambda q:gap(q)-margin,lambda q:z_of(block_tri,q)-margin,
                  lambda q:height(block_tri,q,2)+1-guard,lambda q:1-guard-height(block_tri,q,2)):
        front=clip(front,field)
    same_polygon(front,poly(record["excluded_xy_px_exact"]))
    zclip=[height(block_tri,p,2) for p in front]
    assert min(map(gap,front))==F(record["excluded_min_depth_gap_m_exact"])>=margin
    assert min(z_of(block_tri,p) for p in front)==F(record["excluded_min_source_depth_m_exact"])>=margin
    assert [min(zclip),max(zclip)]==list(map(F,record["excluded_clip_z_bounds_exact"])) and -1+guard<=min(zclip)<=max(zclip)<=1-guard
    return address_set(patch_rows(pose,[front])),low<=0<high

def check_batches(product,cap,target,row):
    st=product["stages"]["focus_view_direction_selection"]["rectangular_channel"]["localized_probe"]
    f=st.get("foreground_feedback")
    if f is None:
        assert st["samples_checked"]==0
        return dict(total=0,timeline=[],certified=0)
    assert [f[n] for n in ("batch_limit","owner_limit","face_limit","proof_limit","scanline_limit","span_check_limit")]==[8,4,128,192,8192,8192]
    b=f["binding"];public=product["binding"];work=product["work"]
    assert b["capture_state"]==public["capture_state"]==cap["capture_state"] and b["scene_revision"]==public["scene_revision"]==cap["revision"]
    assert b["display_identity"]==public["display_identity"] and b["ordered_geometry_sha256"]==product["facts"]["focus"]["region_ref"]["ordered_geometry_sha256"]
    assert b["binding_sha256"] in {fr["host_binding_sha256"] for fr in product["frames"]+product["constructed_frames"]}
    assert work["focus_foreground_feedback_faces"]==f["faces_checked"]<=128 and work["focus_foreground_feedback_samples"]==f["feedback_samples"]
    assert work["focus_foreground_feedback_span_checks"]==f["span_checks"]<=8192 and 0<=f["scanlines_checked"]<=8192
    state={};limits=Counter();global_count=face_count=0
    displayed={d["host_id"]:d["visible_get"] for d in cap["display_snapshot"]["objects"]}
    assert set(f["candidates"])=={n for n,c in st["candidates"].items() if c["eligible_pixel_centres"]>=16}
    for n,d in f["candidates"].items():
        v=st["candidates"][n];support=poly(v["projected_support_xy_px_exact"]);pose=v["pose"]
        allowed=address_set(patch_rows(pose,[support]))-fixed_grid(pose)
        assert len(allowed)==v["eligible_pixel_centres"]
        mesh=cap["meshes"][target];visible,_=full_mask(cap,pose,mesh["name"],row)
        searched=0
        for o,edge in d["adjacency"].items():
            count=len(cap["meshes"][int(o)]["faces"]);assert edge["mesh_face_count"]==count
            action=edge["state"];assert action in ("searched","face_limit","owner_limit");limits[action]+=1
            if action=="searched":searched+=1;face_count+=count
        assert searched<=4
        state[n]=dict(available=allowed,support=support,projection=project(pose,mesh_points(mesh,row)),vis=visible,
                      used=0,seeds=0,sources=0,hits=0,excluded=0,history=set(),source_links={})
    assert face_count==f["faces_checked"]
    totals=Counter();timeline=[];certified=partial=edges_checked=seed_total=0;partial_removed=0
    for j,event in enumerate(f["batches"]):
        name=event["candidate"];trace=f["candidates"][name];v=st["candidates"][name];now=state[name]
        assert event["batch_index"]==j
        start,stop=event["sample_range"]
        assert now["used"]==start and 0<stop-start<=8 and stop<=len(v["samples"])
        global_count+=stop-start
        assert event["total_samples"]==global_count<=64 and now["hits"]<16
        avail=now["available"];samples=v["samples"][start:stop]
        assert event["available_before"]==len(avail)
        for ray in samples:
            addr=ray["row"],ray["column"]
            assert addr in avail,"sample already excluded, tested or outside this camera"
            avail.remove(addr)
        assert event["available_after_samples"]==len(avail)
        current_hits=sum(r["target_hit"] for r in samples);now["hits"]+=current_hits
        assert event["hits_in_batch"]==current_hits and event["candidate_hits"]==now["hits"]
        seed_lo,seed_hi=event["seed_range"];source_lo,source_hi=event["source_range"]
        assert now["seeds"]==seed_lo<=seed_hi<=len(trace["seed_samples"]) and now["sources"]==source_lo<=source_hi<=len(trace["sources"])
        for s in trace["seed_samples"][seed_lo:seed_hi]:
            i=s["sample_index"];o=s["object_index"];t=s["source_triangle_index"]
            assert s["batch_index"]==j and 0<=i<stop and (o,t) not in now["history"]
            observed=v["samples"][i]
            assert (s["row"],s["column"],o,t,s["depth_m"])==(observed["row"],observed["column"],observed["owner_object_index"],observed["owner_source_triangle_index"],observed["depth_m"])
            assert not observed["target_hit"] and displayed[cap["meshes"][o]["object_id"]]
            now["history"].add((o,t));seed_total+=1
        removed=0
        for item in trace["sources"][source_lo:source_hi]:
            o,t,seed,via=item["object_index"],item["source_triangle_index"],item["seed_source_triangle_index"],item["via_source_triangle_index"]
            m=cap["meshes"][o];assert displayed[m["object_id"]] and 0<=t<len(m["faces"]) and (o,t)!=(target,row)
            assert item["batch_index"]==j and (o,seed) in now["history"] and (o,t) not in now["source_links"]
            if via is None:assert t==seed
            else:
                assert (o,via) in now["source_links"]
                coplanar_and_linked(m,seed,via,t);edges_checked+=1
            now["source_links"][o,t]=seed
            mask,cut_by_depth=validate_face(item,v["pose"],now["support"],now["projection"],project(v["pose"],mesh_points(m,t)))
            if item["state"]!="strictly_foreground":continue
            certified+=1;partial+=cut_by_depth
            claimed=set()
            for r,l,h in item["excluded_spans"]:
                assert type(r) is type(l) is type(h) is int and l<=h
                cells={(r,c) for c in range(l,h+1)};assert not claimed&cells
                claimed.update(cells)
            assert claimed==avail&mask,"claimed exclusion differs from certified halfspaces and camera history"
            suspicious=[pos for pos in claimed if now["vis"][pos]]
            assert all(k!=(target,row) for k,_ in rounded_first(cap,v["pose"],suspicious)),"target pixel removed"
            avail.difference_update(claimed);removed+=len(claimed)
            if cut_by_depth:partial_removed+=len(claimed)
        now.update(used=stop,seeds=seed_hi,sources=source_hi,excluded=now["excluded"]+removed)
        assert removed==event["excluded_centres"] and len(avail)==event["available_after_update"]
        assert event["phase"] in ("scout","feedback","ordinary_remainder") and event["probe_ns"]>=0 and event["prepare_ns"]>=0
        totals[event["phase"]]+=stop-start
        timeline.append(dict(view=name,phase=event["phase"],rays=stop-start,new_hits=current_hits,hits=now["hits"],removed=removed,
                             remaining=len(avail),update=event["update_state"]))
    for n,now in state.items():
        d=f["candidates"][n];v=st["candidates"][n]
        assert (now["used"],now["hits"],now["seeds"],now["sources"],now["excluded"])==(len(v["samples"]),v["hits"],len(d["seed_samples"]),len(d["sources"]),d["excluded_centres"])
        assert (d["surviving_centres"]==len(now["available"])) if now["used"] else d["surviving_centres"] is None
    assert global_count==st["samples_checked"]==work["focus_localized_probe_samples"]<=64
    assert all(totals[k]==f[k+"_samples"] for k in ("scout","feedback","ordinary_remainder"))
    assert certified==f["certified_faces"] and sum(s["sources"] for s in state.values())==f["proofs_checked"]<=192
    return dict(total=global_count,timeline=timeline,scout=totals["scout"],feedback=totals["feedback"],remainder=totals["ordinary_remainder"],
                certified=certified,actual_seeds=seed_total,adjacent_sources=edges_checked,proper_crossing_certificates=partial,
                crossing_excluded_centres=partial_removed,adjacency=dict(limits),feedback_ms=f["elapsed_ns"]/1.e6,
                depth_update_ms=f["prepare_ns"]/1.e6,ray_ms=f["probe_ns"]/1.e6)
