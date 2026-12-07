"""Independently read sealed 091 native files, transport, pixels and cleanup receipts."""
from collections import Counter
from io import BytesIO
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from time import perf_counter_ns
from zipfile import ZipFile

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"m6_subdivided_skin_vertex_visibility_090_review"))
import audit_090 as old

R=Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091")
A=old.B
B="aaa07d3dc734b15d62c7b54e36535ebbd838224f"
IMPL="d237926b72c04a693481db915d474cd683f268a5"
DIR="verification/m6_plugin_continuous_stroke_midpoint_091"
LOCK=HERE.parent/"m6_continuous_stroke_midpoint_091/HOLDOUT.json"
MANIFEST="c2e5ce9a00a6557398e473254ecb6d8c48f0bcb03ae9a6ad27d9204779e0f32d"
J,V,W,prev,geom,app=old.J,old.V,old.Wires,old.prev,old.geom,old.app
sha=lambda b:hashlib.sha256(b).hexdigest()


def custody():
    assert prev.git("rev-parse",IMPL+"^").decode().strip()==B
    assert prev.git("diff","--name-only",A,B,"--","human_eye_plugin").decode().splitlines()==["human_eye_plugin/local_refine_continuous.py"]
    assert sha(LOCK.read_bytes())=="56aaeb3b55383d124565c98c2835a2f87366bbf520e6c566d67fd0ac1ae89eed"
    sig=json.loads(prev.git("show",IMPL+":"+DIR+"/EVIDENCE.json"))
    for row in sig["source_files"]:
        assert sha(prev.git("show",IMPL+":"+DIR+"/"+row["relative"]))==row["sha256"]
    for row in sig["primary_evidence"].values():
        V(row)
    manifest=V(sig["inventory"])
    assert sha(manifest.read_bytes())==MANIFEST
    data=J(manifest)
    listed=set()
    for e in data["files"]:
        f=(R/e["relative"]).resolve()
        assert f.is_relative_to(R.resolve()) and V(e).resolve()==f and f not in listed
        listed.add(f)
    actual={p.resolve() for p in R.rglob("*") if p.is_file() and p!=manifest}
    assert listed<=actual and actual-listed<={(R/"coordination/COMPLETION_CALLBACK.json").resolve()}
    assert len(listed)==data["entries"]==2109 and sum(p.stat().st_size for p in listed)==data["file_bytes"]==1240322636
    receipt=J(R/"cleanup_091_receipts/CLEANUP_RESULT.json")
    removed={}
    for l in (R/"cleanup_091_receipts/ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        row=json.loads(l)
        e=row["file"]
        f=(R/e["relative"]).resolve()
        assert f.is_relative_to(R.resolve()) and f not in listed and not f.exists() and f not in removed
        if row["basis"]=="byte_identical_to_retained_source":
            assert e["sha256"]==row["recovery"]["sha256"] and V(row["recovery"]).is_file()
        removed[f]=e["bytes"]
    c=receipt["counts"]
    assert len(removed)==c["removed_files"]==c["before"]["files"]-c["after"]["files"]==607
    assert sum(removed.values())==c["removed_bytes"]==c["before"]["bytes"]-c["after"]["bytes"]==468923528
    def reopen(e):
        a=e["receipt"]
        p=V(a) if "path" in a else prev.pinfile(a,R/a["relative"])
        assert p.resolve()==Path(e["path"]).resolve()
        if p.suffix.lower()==".png":
            with Image.open(p) as im:
                im.load()
                assert list(im.size)==e.get("dimensions",list(im.size))
        return p.suffix.lower()
    kept=Counter(reopen(e) for e in receipt["reopened"])
    shared=Counter(reopen(e) for e in receipt["reopened_shared_read_only_links"])
    assert not receipt["final_process_check"]["processes"] and not receipt["final_process_check"]["listeners"]
    return dict(implementation=IMPL,candidate=B,baseline=A,files=len(listed),bytes=data["file_bytes"],manifest=MANIFEST,
                removed=len(removed),removed_logical_bytes=sum(removed.values()),retained_files=kept,retained_prior_links=shared)


def surface(original,healthy,trial,faces):
    licensed=J(geom.recheck.PREVIOUS/"artec_input/INPUT.json")["expression_repair"]["licensed"]
    marked=J(geom.recheck.PREVIOUS/"p/c02/continuous/CURRENT_BIND.json")["value"]["source_vertices"]
    patch=faces[np.isin(faces,licensed).all(1) & (original!=healthy).any(1)[faces].any(1) & ~np.isin(faces,marked).any(1)]
    moved=(trial!=original).any(1)
    touched=moved[patch].any(1)
    def vector(t):
        return np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    nh=vector(healthy[patch])
    areas=np.linalg.norm(nh,axis=1)/2.
    assert areas.min()>0 and len(patch)==524 and not (trial-original)[:,:2].any()
    def sq(d):
        return (d.sum(1)**2+(d**2).sum(1))/12.
    def stats(x):
        d=(x[:,2]-healthy[:,2])[patch]
        q=sq(d)
        n=vector(x[patch])
        assert np.all(np.linalg.norm(n,axis=1)>0)
        angle=np.degrees(np.arctan2(np.linalg.norm(np.cross(nh,n),axis=1),np.einsum("ij,ij->i",nh,n)))
        return dict(axial_rms_mm=float(np.sqrt(areas@q/areas.sum())),untouched_fraction_squared_axial_error=float(areas[~touched]@q[~touched]/(areas@q)),
                    max_inward_corner_mm=float(-np.min(d)),healthy_normal_angular_rms_deg=float(np.sqrt(areas@(angle**2)/areas.sum())),
                    healthy_normal_worst_deg=float(angle.max()))
    delta=(original-healthy)[patch]
    q=sq(delta[:,:,2])
    tangent_rms=float(np.sqrt(areas@(sq(delta[:,:,0])+sq(delta[:,:,1]))/areas.sum()))
    return dict(unmarked_triangles=len(patch),touched_triangles=int(touched.sum()),untouched_triangles=int((~touched).sum()),
                domain_area_mm2=float(areas.sum()),touched_area_mm2=float(areas[touched].sum()),
                min_axial_rms_if_untouched_triangles_stay_fixed_mm=float(np.sqrt(areas[~touched]@q[~touched]/areas.sum())),
                tangent_rms_before_and_after_mm=tangent_rms,before=stats(original),after=stats(trial))


def read_view(root,model=False):
    if model:
        call=next(c for c in app.direct_calls(root) if c["op"]=="view_preview" and not c["wire"]["isError"])
        b,rx=call["body"],call["wire"]
    else:
        _,b,rx=W(root).get("SAME_DRAFT_NEUTRAL_ORIGINALS")
    blocks,roles,links=app.pictures(rx,b)
    assert old.required<=links.keys()
    return b,roles,links


def rgbcomp(pa,pb):
    with Image.open(pa) as a,Image.open(pb) as b:
        diff=np.abs(np.asarray(a.convert("RGB"),dtype="int16")-np.asarray(b.convert("RGB"),dtype="int16")).max(2)
    return dict(peak_channel_DN=int(diff.max()),changed_pixels=int((diff>0).sum()),at_least_4_DN=int((diff>=4).sum()),pixels=diff.size)


def visibility_partition(o,h,y,f,sources,asset,td,name):
    """Separate the two connected parts of the *fixed score domain*. No additional edit permission."""
    lic=J(geom.recheck.PREVIOUS/"artec_input/INPUT.json")["expression_repair"]["licensed"]
    mark=J(geom.recheck.PREVIOUS/"p/c02/continuous/CURRENT_BIND.json")["value"]["source_vertices"]
    ri=np.flatnonzero(np.isin(f,lic).all(1)&(o!=h).any(1)[f].any(1)&~np.isin(f,mark).any(1))
    patch=f[ri]
    ids=np.unique(patch)
    graph={i:set() for i in ids}
    for row in patch:
        for i in row:
            graph[i].update(row)
    todo=set(ids)
    comps=[]
    while todo:
        c=set()
        stack=[min(todo)]
        while stack:
            i=stack.pop()
            if i not in c:
                c.add(i)
                stack.extend(graph[i]-c)
        todo-=c
        comps.append(np.array(sorted(c)))
    assert len(comps)==2 and len(ri)==524
    cams={s:sources["current"]["views"][s] for s in ["front","oblique"]}
    spec=td/(name+"rays.json")
    dest=td/(name+"rays.npz")
    spec.write_text(json.dumps(dict(file=str(asset),vertices=ids.tolist(),rows=ri.tolist(),cameras=cams,out=str(dest))),encoding="utf-8")
    proc=subprocess.run([str(old.BLENDER),"-b","--factory-startup","--disable-autoexec","-t","1","--python-exit-code","18",
                         "-P",str(HERE/"native_rays.py"),"--",str(spec)],cwd=td,capture_output=True,timeout=180)
    assert proc.returncode==0,(proc.stdout+proc.stderr)[-2000:]
    rays={}
    with np.load(dest,allow_pickle=False) as n:
        for st,x in [("before",o),("after",y)]:
            assert np.allclose(n[st+"points"]*1000.,np.vstack((x[ids],x[patch].mean(1))),rtol=0,atol=1.e-11)
            rays[st]={role:n[st+role] for role in cams}
    signed={}
    areas=np.linalg.norm(np.cross(h[patch[:,1]]-h[patch[:,0]],h[patch[:,2]]-h[patch[:,0]]),axis=1)*.5
    for st,x in [("before",o),("after",y)]:
        d=(x[:,2]-h[:,2])[patch]
        signed[st]=areas*((d.sum(1)**2)+(d**2).sum(1))/12.
    moved=(o!=y).any(1)
    still=(~moved[ids]) & (h[ids,2]-o[ids,2]>.021)
    both={}
    occluded={}
    for st in rays:
        qualified,blocked=[],[]
        for role,hit in rays[st].items():
            obj,face,depth=hit.T
            k=face.astype(int)
            matches=np.r_[(f[k[:len(ids)]]==ids[:,None]).any(1),k[len(ids):]==ri]
            qualified.append((obj==1)&matches&(np.abs(depth)<=.008))
            blocked.append((depth>.008)&~matches)
        both[st]=np.logical_and.reduce(qualified)
        occluded[st]=np.logical_and.reduce(blocked)
    out={}
    for i,verts in enumerate(sorted(comps,key=lambda v:-o[v,2].mean())):
        vi=np.flatnonzero(np.isin(ids,verts))
        fi=np.flatnonzero(np.isin(patch[:,0],verts))
        assert np.isin(patch[fi],verts).all()
        points=np.r_[vi,fi+len(ids)]
        stationary=vi[still[vi]]
        defects=h[ids[stationary],2]-o[ids[stationary],2]
        rec=dict(triangles=len(fi),vertices=len(vi),moved_vertices_in_score=int(moved[ids[vi]].sum()),
                 untouched_vertices_deficit_over_021_mm=int(still[vi].sum()),area_mm2=float(areas[fi].sum()),
                 stationary_above_021_initial_deficit_min_max_mm=[float(defects.min()),float(defects.max())] if len(defects) else [],
                 min_and_max_z_before_mm=[float(o[verts,2].min()),float(o[verts,2].max())])
        for st in rays:
            state=o if st=="before" else y
            deficit=h[verts,2]-state[verts,2]
            peak=int(verts[np.argmax(deficit)])
            rec[st]=dict(own_axis_rms_mm=float(np.sqrt(signed[st][fi].sum()/areas[fi].sum())),
                fraction_full_squared_error=float(signed[st][fi].sum()/signed[st].sum()),
                worst_vertex=peak,worst_vertex_affected=bool(moved[peak]),worst_axial_deficit_mm=float(deficit.max()),
                vertices_same_face_in_both_views=int(both[st][vi].sum()),
                centroids_same_face_in_both_views=int(both[st][len(ids)+fi].sum()),
                vertices_blocked_by_another_face_in_both_views=int(occluded[st][vi].sum()),
                centroids_blocked_by_another_face_in_both_views=int(occluded[st][len(ids)+fi].sum()),
                first_hit_depth_ahead_min_max_mm={role:[float(v[points,2].min()),float(v[points,2].max())] for role,v in rays[st].items()})
        out["near" if i==0 else "far"]=rec
    assert out["near"]["triangles"]==243 and out["far"]["triangles"]==281
    assert out["near"]["untouched_vertices_deficit_over_021_mm"]==16 and out["far"]["untouched_vertices_deficit_over_021_mm"]==84
    # Check the 100 unchanged high-residual points independently against the complete native mesh.
    vv=ids[still]
    inc={i:set() for i in vv}
    for row in np.flatnonzero(np.isin(f,vv).any(1)):
        for i in f[row]:
            if i in inc:
                inc[i].add(int(row))
    analytic={}
    world=o/1000.
    for role,cam in cams.items():
        a=old.first_owners(world,f,cam,[(world[i],inc[i]) for i in vv])
        native=rays["before"][role][:len(ids)][still]
        assert all((pt[2]>.008)==(depth>.008) for pt,(_,_,depth) in zip(a,native))
        analytic[role]=dict(own_surface=sum(q[0] for q in a),behind=sum(q[2]>.008 for q in a),
                            max_depth_difference_from_native_mm=max(abs(q[2]-n[2]) for q,n in zip(a,native)))
    return dict(components=out,unchanged_vertices_over_021_mm=len(vv),
                own_native_both_views=int(both["before"][:len(ids)][still].sum()),
                blocked_native_both_views=int(occluded["before"][:len(ids)][still].sum()),
                analytic_first_hits_before=analytic,
                ordinary_scene_rays=2*len(cams)*(len(ids)+len(ri)),
                limitation="This is a private read-only score diagnostic. Vertex and centroid rays do not prove continuous triangle coverage or a historical mate.")


def native():
    healthy,healthy_faces,_=prev.native(J(prev.p.GALLERY)["cases"]["artec"]["sources"]["historical"])
    healthy*=1000.
    modelroot=R/"consumer/formal_001/s01"
    results={}
    with tempfile.TemporaryDirectory(prefix="human-eye-091-read-") as td:
        for name,tag,face,ref_face in [("main","main",73362,200228),("second","second",73214,191453),("model","main",73242,None)]:
            model=name=="model"
            p=modelroot if model else R/("engineering/b01/B_"+name)
            assets=list((p/"delivery").glob("*.blend"))
            assert len(assets)==1
            ref=R/"scoring/formal_native_090/NATIVE.npz" if model else p/"ACTUAL_NATIVE_PAIR.npz"
            (o,y,f),rec=old.cold(assets[0],name,ref,Path(td))
            sources=J(R/("fixture/"+tag+"/GALLERY.json"))["cases"]["artec"]["sources"]
            xyz,ff,_=prev.native(sources["current"])
            hist,fh,_=prev.native(sources["historical"])
            axis=np.asarray(sources["current"]["views"]["front"]["world_camera"])[:3,2]
            assert np.array_equal(axis,[0,0,1]) and np.array_equal(f,healthy_faces) and np.array_equal(xyz*1000.,o) and np.array_equal(f,ff)
            view,roles,links=read_view(p,model)
            if model:
                calls={c["op"]:c for c in app.direct_calls(p) if not c["wire"]["isError"]}
                prep,preview,ret=[calls[k]["body"] for k in ("prepare_reference_trial","preview","decide_preview")]
                guard=geom.lock_checks(ret["review"])
            else:
                w=W(p)
                _,prep,_=w.get("GENUINE_MEDIUM_PREPARATION")
                capt,preview,_=w.get("ORDINARY_MEDIUM_PREVIEW")
                assert prep["next_actions"]["preview"]["arguments"]==capt["request"] and not prep["writes"]
                guard=geom.lock_checks(w.get("ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION")[1])
                ret=w.get("ACTUAL_RETAIN_AND_VERIFY")[1]
            assert ret["verified"] and ret["saved"] and ret["saved_file"]["sha256"]==rec["sha256"]
            assert ret["preview_ref"]==view["preview_ref"]==preview["preview_ref"] and preview["strength"]=="moderate"
            s=prep["selection"]["target"]
            h=prep["selection"]["reference"]
            assert s["triangle"]==face and (ref_face is None or h["triangle"]==ref_face)
            if name=="second":
                loc=J(LOCK)["endpoints"]
                assert s["pixel"]==[994.375,571.875] and np.allclose(h["pixel"],[989.2661486077162,571.8750186716915],rtol=0,atol=1e-10) and loc
            hw=np.array(h["barycentric"])@hist[fh[h["triangle"]]]*1000
            so,sy=[np.array(s["barycentric"])@z[f[face]] for z in (o,y)]
            assert np.linalg.norm(hw-np.array(h["world"])*1000)<.0001 and np.linalg.norm(so-np.array(s["world"])*1000)<.0001
            score=geom.score_engineering(o,healthy,y,f,axis)
            region=surface(o,healthy,y,f)
            assert abs(score["after"]["rms_mm"]-region["after"]["axial_rms_mm"])<1.e-12
            g=score["before"]["rms_mm"]-score["after"]["rms_mm"]
            assert g>.021 and score["moved"]==64 and region["untouched_triangles"]==379
            cs=preview["surface_estimate"]["continuous_stroke"]
            planned=cs["selected_scale"]
            assert planned==(.5 if model else .375) and cs["midpoint"]["used"]==(not model)
            folds=[]
            for t in cs["attempts"]:
                independent=geom.fold_changes(o,o+(y-o)*(t["scale"]/planned),f)
                assert abs(t["max_increase_deg"]-independent["max_increase_deg"])<.003
                assert independent["increased_by_over_8_deg"]==t["new_fold_edges"]
                folds.append(dict(scale=t["scale"],gain_deg=independent["max_increase_deg"],
                                  above_8_deg=independent["increased_by_over_8_deg"],extra_candidate=t["scale"]==cs["midpoint"]["scale"]))
            native_folds=geom.fold_changes(o,y,f)
            assert native_folds["increased_by_over_8_deg"]==0 and abs(native_folds["max_increase_deg"]-cs["actual_native_folds"]["max_increase_deg"])<.0001
            assert not np.any(y[:,:2]!=o[:,:2])
            partition=visibility_partition(o,healthy,y,f,sources,assets[0],Path(td),name)
            histnote=preview["surface_estimate"]["same_side_history"]
            extras={}
            if not model:
                if name=="main":
                    anchor=old.R/"consumer/formal_001/s01"
                    ao,ay,af=old.npz(old.R/"scoring/formal_native_090/NATIVE.npz","zero_mm","world_mm","faces")
                else:
                    anchor=R/"engineering/a02/A_second"
                    ao,af=prev.readxyz(anchor,"BEFORE")
                    ay,fa=prev.readxyz(anchor,"PREVIEW")
                    restored,fa2=prev.readxyz(anchor,"RESTORED")
                    assert np.array_equal(ao,restored) and np.array_equal(af,fa) and np.array_equal(af,fa2)
                assert np.array_equal(ao,o) and np.array_equal(af,f) and np.array_equal((o!=y).any(1),(o!=ay).any(1))
                linear=float(np.abs((y-o)-1.5*(ay-o)).max())
                assert linear<5.e-7
                ad=geom.score_engineering(o,healthy,ay,f,axis)
                ab=ad["after"]["rms_mm"]-score["after"]["rms_mm"]
                assert ad["before"]["rms_mm"]-ad["after"]["rms_mm"]<.021 and ab>0
                _,ar,al=read_view(anchor,name=="main")
                pics={k:rgbcomp(al[k],links[k]) for k in sorted(old.required)}
                assert all(ar[k]==roles[k] for k in ["portrait_before","closeup_before"])
                assert max(x["peak_channel_DN"] for x in pics.values())<=3
                extras=dict(baseline_origin="090 model on the same point" if name=="main" else "091 same-run A",
                            A_score=ad,A_surface=surface(o,healthy,ay,f),net_B_gain_over_A_mm=ab,
                            max_B_displacement_minus_1p5_A_mm=linear,decoded_A_B_same_camera=pics)
            own={k:rgbcomp(links[k+"_before"],links[k+"_preview"]) for k in ("closeup","portrait")}
            results[name]={**rec,"face":face,"history_face":h["triangle"],"two_native_positions_px":[s["pixel"],h["pixel"]],
                 "selected_point_axial_deficit_before_mm":float((hw-so)@axis),"selected_point_axial_deficit_after_mm":float((hw-sy)@axis),
                 "selected_point_outward_mm":float((sy-so)@axis),"ordinary_guards":guard,"score":score,"gain_mm":g,"margin_over_gate_mm":g-.021,
                 "domain":region,"fold_attempts":folds,"actual_native_folds":native_folds,"final_scale":planned,
                 "score_domain_visibility":partition,"same_actual_moved_vertex_ids_sha":sha(np.flatnonzero((y!=o).any(1)).astype("<i8").tobytes()),
                 "current_and_archived_eligible_sites":histnote["paired_visible_edit_sites"],"proven_outward_sites":histnote["proven_outward_sites"],
                 "additional_fold_measurement_ms":cs["attempts"][-1]["fold_wall_ns"]/1.e6,
                 "same_draft_originals":{k:links[k] for k in sorted(old.required)},"actual_before_after_rgb":own,**extras}
    return results


def controls():
    root=R/"engineering/b02"
    xyz=lambda case,st:prev.readxyz(root/("B_"+case),st)[0]
    clear=xyz("clear_control","PREVIEW")
    fallback=root/"B_fallback"
    _,tr,_=W(fallback).get("ORDINARY_MEDIUM_PREVIEW")
    cs=tr["surface_estimate"]["continuous_stroke"]
    hist=old.R/"engineering/s01/B_holdout"
    assert np.array_equal(prev.readxyz(fallback,"PREVIEW")[0],prev.readxyz(hist,"PREVIEW")[0])
    assert np.array_equal(prev.readxyz(fallback,"BEFORE")[0],prev.readxyz(fallback,"RESTORED")[0])
    assert cs["selected_scale"]==.5 and not cs["midpoint"]["used"]
    assert cs["attempts"][-1]["scale"]==.75 and cs["attempts"][-1]["max_increase_deg"]>8
    rev=W(fallback).get("ACTUAL_REVERT_AND_VERIFY")[1]["current_state"]
    assert rev["exact"] and rev["trial_attempts_used"]==1
    for case in ["current_behind","historical_shell_behind","historical_shell_front","historical_shell_tie","clear_control"]:
        before=xyz(case,"BEFORE")
        trial=xyz(case,"PREVIEW")
        assert np.array_equal(before,xyz(case,"RESTORED")) and np.any(trial!=before)
        assert W(root/("B_"+case)).get("ACTUAL_REVERT_AND_VERIFY")[1]["current_state"]["exact"]
        if case.endswith(("front","tie")):
            assert np.array_equal(before[36316],trial[36316]) and np.any(before[36316]!=clear[36316])
        else:
            assert np.array_equal(clear,trial)
    leaf=root/"B_current_front"
    _,rejected,_=W(leaf).get("ORDINARY_MEDIUM_PREVIEW")
    assert rejected["deformation_visibility"]["phase"]=="before_write"
    assert rejected["selected_draft_restored_exactly"] and not rejected["transiently_written"] and not rejected["wrote_shape_key"]
    assert all(np.array_equal(a,b) for a,b in zip(prev.readxyz(leaf,"BEFORE"),old.npz(leaf/"REFUSED_PREVIEW_RESTORED.npz","world_mm","faces")))
    unknown={}
    for case in ["wind","plane"]:
        leaf=R/("engineering/b03/B_"+case)
        w=W(leaf)
        _,b,_=w.get("ORDINARY_CHANGED")
        cov=b["target"]["coverage"]
        assert cov["attempted"]==cov["cross_version_unknown"]==81 and not cov["paired_same_material_location"]
        assert b["repair_direction"]["status"]=="unknown" and not b["writes"] and not b["geometry_edit_authorized"]
        assert J(leaf/"SOURCE_BEFORE.json")["response"]["result"]==J(leaf/"SOURCE_AFTER.json")["response"]["result"]
        unknown[case]=cov
    guards={}
    w=W(R/"engineering/b03/B_clear_control")
    for name in ["REAL_MISMATCHED_SESSION_CANNOT_PREPARE","REAL_PROTECTED_POINT_CANNOT_PREPARE","ACTUAL_CHANGED_GEOMETRY_EXPIRES_ORIGINAL"]:
        c,b,_=w.get(name)
        assert not b.get("writes") and b.get("status") in {"error","rejected","unknown","unavailable"}
        guards[name]={"rpc":c["rpc_id"],"status":b["status"],"reason":b.get("reason",b.get("error_code"))}
    smile=R/"ordinary_geometry/strength_001/smile/continuous_total"
    q=J(smile/"FULL_STRENGTH_CHECK.json")
    assert V(q["prior_actual_npz"]).read_bytes()==V(q["actual_npz"]).read_bytes()
    orig=J(V(q["prior_actual_trial"]))["value"]["surface_estimate"]["continuous_stroke"]
    cur=J(V(q["actual_trial"]))["value"]["surface_estimate"]["continuous_stroke"]
    assert [a["scale"] for a in orig["attempts"]]==[1] and [a["scale"] for a in cur["attempts"]]==[1]
    assert cur["selected_scale"]==1 and "midpoint" not in cur
    restore=J(smile/"RESTORE_ORIGINAL.json")["value"]
    assert restore["base_evaluated_geometry_exact"] and restore["owned_key_removed"]
    appchecks={}
    for lane in J(R/"consumer/APP_FINAL.json")["lanes"]:
        p=V(lane["result"])
        calls=prev.p.old.app_operator_calls(p.parent)
        assert J(p)["count_actual_turns"]==0 and lane["owners_closed"]
        appchecks[lane["case"]]=len(calls)
    assert len(appchecks)==2 and sum(appchecks.values())==8
    return {"fallback_73260_090_exact":True,"rejected_midpoint_73260_deg":cs["attempts"][-1]["max_increase_deg"],
            "held_historical_shell_corner":36316,"current_foreground_outcome":rejected["reason"],
            "both_behind_controls_equal_clear":True,"fallback_reverted_and_used_attempts":rev["trial_attempts_used"],
            "never_writable_controls":unknown,"refused_requests":guards,"ordinary_smile_exact_074_full_first":True,"real_App_calls":appchecks}


def natural():
    leaf=R/"consumer/formal_001/s01"
    calls=app.direct_calls(leaf)
    frames=app.model_stream(leaf)
    t=J(leaf/"turn_1/TURN.json")
    text=(leaf/"turn_1/FINAL.txt").read_text(encoding="utf-8").strip()
    assert any(f["role"]=="assistant" and f["text"].strip()==text for f in frames)
    reached=[]
    for c in calls:
        assert c["turn"]==t["turn_id"]
        reached.append([f for f in frames if f["turn"]==t["turn_id"] and app.includes_wire_text(f,c["wire"]["content"][0]["text"])])
    assert len(calls)==8 and all(reached)
    assert len([c for c in calls if c["wire"]["isError"]])==2
    assert [c["op"] for c in calls[3:]]==["compare_reference","prepare_reference_trial","preview","view_preview","decide_preview"]
    selected=calls[4]["body"]["selection"]
    offer=calls[3]["body"]["next_actions"]["inspect_changed_target_material_point"]["compare_these_points_if_selected"]["arguments"]
    assert offer["target"]["pixel"]==selected["target"]["pixel"] and offer["reference"]["pixel"]==selected["reference"]["pixel"]
    roles,ids,linked=app.pictures(calls[6]["wire"],calls[6]["body"])
    image_frame=next(f for f in reached[6] if f["images"]==roles)
    assert calls[7]["args"]["decision"]=="retain" and calls[7]["body"]["verified"]
    links=app.original_links(text)
    assert set(linked.values())=={v for v in links if v.endswith(".png")} and len(linked)==5
    blend=[Path(v) for v in links if v.endswith(".blend")]
    assert len(blend)==1 and sha(blend[0].read_bytes())==calls[7]["body"]["saved_file"]["sha256"]
    sec=lambda ns:round((ns-t["posted_ns"])/1.e9,6)
    started=next(s["at_ns"] for s in t["starts"] if s["item"].get("arguments",{}).get("decision")=="retain")
    usage=[x["params"]["tokenUsage"]["total"] for x in (json.loads(line) for line in (leaf/"app_protocol/RX.jsonl").open(encoding="utf-8-sig"))
           if x.get("method")=="thread/tokenUsage/updated" and x["params"]["turnId"]==t["turn_id"]]
    assert usage[-1]==t["token_usage"][-1]["tokenUsage"]["total"]
    assert "0.818" in text and "0.551" in text and "没有新增折边" in text
    return dict(calls=[c["op"] for c in calls],first_two_rejected=True,scope="Model chose the box, then used the plugin's proposed material point.",
                selected_pixel=offer["target"]["pixel"],first_sufficient_evidence_s=sec(reached[3][0]["at_ns"]),
                all_draft_photos_s=sec(image_frame["at_ns"]),requested_retain_s=sec(started),verified_reply_s=sec(reached[7][0]["at_ns"]),
                final_s=sec(t["final_ns"]),exported_links=links,usage=usage[-1],
                correction="No new excessive fold. Native edges did change angle.")


def rerender():
    report=J(R/"scoring/cold_render/main/RERENDER_AUDIT.json")
    seen={}
    ordinary=read_view(R/"engineering/b01/B_main")[1]
    with tempfile.TemporaryDirectory(prefix="human-eye-091-rerender-") as t:
        tmp=Path(t)
        with ZipFile(BytesIO(prev.git("archive","--format=zip",B,"human_eye_plugin"))) as zipfile:
            assert all((tmp/p).resolve().is_relative_to(tmp.resolve()) for p in zipfile.namelist())
            zipfile.extractall(tmp)
        helper=tmp/"human_eye_plugin/local_refine_visual.py"
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
        env.update(PYTHONDONTWRITEBYTECODE="1",OMP_NUM_THREADS="1")
        for k in ["BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_EXTENSIONS","BLENDER_USER_DATAFILES"]:
            (tmp/k).mkdir()
            env[k]=str(tmp/k)
        for st,job in report["role_processes"].items():
            root=tmp/st
            root.mkdir()
            req=J(V(job["request"]))
            p=V(job["asset"])
            assert Path(req["snapshot_path"]).resolve()==p.resolve() and sha(helper.read_bytes())==J(V(job["actual_new_process"]))["helper"]["sha256"]
            req.update(source_gui_pid=os.getpid(),deadline_ns=perf_counter_ns()+60_000_000_000)
            spec=root/"RENDER_REQUEST.json"
            spec.write_text(json.dumps(req),encoding="utf-8")
            child=subprocess.run([str(old.BLENDER),"-b","--factory-startup","--disable-autoexec","-t","2",str(p),"--python-exit-code","21",
                                  "-P",str(helper),"--",str(spec)],cwd=root,env=env,capture_output=True,timeout=70)
            assert child.returncode==0,(child.stdout+child.stderr)[-2400:]
            for role,pic in job["actual_pictures"].items():
                data=(root/(pic["view"]+".png")).read_bytes()
                assert data==V(pic["ordinary_original"]).read_bytes() and sha(data)==ordinary[role]
                seen[role]=sha(data)
    assert set(seen)==old.required
    return seen


def main():
    out=dict(scope="Single Artec subject and pose. Frozen whole-domain score unchanged; separate read-only connected-component study.",
             custody=custody(),native=native(),ordinary=controls(),model=natural(),fresh_cold_renders=rerender())
    assert len({c["same_actual_moved_vertex_ids_sha"] for c in out["native"].values()})==1
    data=(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")
    dest=HERE/"RESULT.json"
    if sys.argv[1:]==["--check"]:
        assert dest.read_bytes()==data
    else:
        assert not sys.argv[1:]
        dest.write_bytes(data)
    print("PASS",sha(data),len(data))


if __name__=="__main__":
    main()
