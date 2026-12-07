"""Planning-side check of sealed 090 data. All simulated displacements are arrays in memory."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
import os
from io import BytesIO
from time import perf_counter_ns
from zipfile import ZipFile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_local_surface_correspondence_089_review"))
import audit_089 as prev

R = Path("D:/HumanEye/runs/M6-PLUGIN-SUBDIVIDED-SKIN-VERTEX-VISIBILITY-090")
BLENDER = Path("D:/Tools/blender5.2/blender.exe")
IMPL = "110a9bb389f791da8a42cea369ed27647ef82457"
B = "45a3a8bd1fc725d0ea8596d63a901b40e913ba63"
DIRECTORY = "verification/m6_plugin_subdivided_skin_visibility_090"
J, V, Wires, geom, app = prev.J, prev.verify, prev.Wires, prev.G, prev.p.old.a
required = {"closeup_before", "closeup_preview", "portrait_before", "portrait_preview"}


def npz(path, *keys):
    with np.load(path, allow_pickle=False) as z:
        return tuple(z[k] for k in keys)


def cold(file, name, ref, tmp):
    before = hashlib.sha256(file.read_bytes()).hexdigest()
    dest = tmp / (name+".npz")
    job = tmp / (name+".json")
    job.write_text(json.dumps(dict(file=str(file), object="Registered surface", out=str(dest))), encoding="utf-8")
    cmd = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "-t", "1", "--python-exit-code", "17",
           "-P", str(HERE/"native_readback.py"), "--", str(job)]
    report = subprocess.run(cmd, cwd=tmp, capture_output=True, timeout=90)
    assert report.returncode == 0, (report.stdout+report.stderr)[-3000:]
    actual=npz(dest, "before", "trial", "faces")
    assert all(np.array_equal(a,b) for a,b in zip(actual, npz(ref,"zero_mm","world_mm","faces")))
    assert hashlib.sha256(file.read_bytes()).hexdigest()==before
    return actual, {"opened_blend":str(file.as_posix()), "sha256":before, "shape_key_1_0_1_exact":True,
                    "vertices":len(actual[0]), "triangles":len(actual[2])}


def engineering_view(leaf, cohort):
    wire=Wires(leaf)
    _,prep,_=wire.get("GENUINE_MEDIUM_PREPARATION")
    c,preview,_=wire.get("ORDINARY_MEDIUM_PREVIEW")
    _,review,_=wire.get("ACTUAL_CONTACT_ORIENTATION_AND_PROTECTION")
    _,view,rx=wire.get("SAME_DRAFT_NEUTRAL_ORIGINALS")
    _,ret,_=wire.get("ACTUAL_RETAIN_AND_VERIFY")
    assert prep["selection"]["target"]["triangle"]==73260 and not prep["writes"]
    assert prep["next_actions"]["preview"]["arguments"]==c["request"] and preview["strength"]=="moderate"
    assert preview["preview_ref"]==view["preview_ref"]==review["preview_ref"]==ret["preview_ref"]
    assert ret["saved"] and ret["verified"]
    blocks, hashes, links=app.pictures(rx,view)
    assert required<=hashes.keys() and required<=links.keys()
    independent=J(R/"scoring/cold_render"/cohort/"RERENDER_AUDIT.json")
    roles=set()
    for state in independent["role_processes"].values():
        for role,pic in state["actual_pictures"].items():
            orig=V(pic["ordinary_original"])
            assert pic["same_source_geometry_and_camera"] and pic["reopen_rerender_png"]["sha256"]==pic["ordinary_original"]["sha256"]
            assert pic["ordinary_original"]["sha256"]==hashes[role]
            roles.add(role)
    assert roles==required
    return preview,{"rpc_id_preview":c["rpc_id"],"same_draft_png_blocks":len(blocks),
                    "rechecked_cold_render_originals":sorted(roles),"ordinary_guard":geom.lock_checks(review)}


def native_scores():
    healthy,original_faces,_ = prev.native(J(prev.p.GALLERY)["cases"]["artec"]["sources"]["historical"])
    healthy*=1000.
    slots={"development":R/"engineering/s01/B_dev","holdout_engineering":R/"engineering/s01/B_holdout",
           "holdout_model":R/"consumer/formal_001/s01"}
    results,fields={},{}
    with tempfile.TemporaryDirectory(prefix="human-eye-090-review-") as temp:
        for name,leaf in slots.items():
            model=name=="holdout_model"
            assets=list((leaf/"delivery").glob("*.blend"))
            assert len(assets)==1
            ref=R/"scoring/formal_native_090/NATIVE.npz" if model else leaf/"ACTUAL_NATIVE_PAIR.npz"
            (original,trial,faces),receipt=cold(assets[0],name,ref,Path(temp))
            role="dev" if name=="development" else "holdout"
            src=J(R/"fixture"/role/"GALLERY.json")["cases"]["artec"]["sources"]["current"]
            xyz,source_faces,_=prev.native(src)
            axis=np.asarray(src["views"]["front"]["world_camera"])[:3,2]
            assert np.array_equal(axis,[0.,0.,1.])
            assert np.array_equal(faces,source_faces) and np.array_equal(faces,original_faces) and np.array_equal(original,xyz*1000.)
            if model:
                calls=app.direct_calls(leaf)
                by={c["op"]:c for c in calls}
                preview=by["preview"]["body"]
                decision=by["decide_preview"]["body"]
                assert preview["preview_ref"]==decision["preview_ref"] and decision["verified"] and decision["saved"]
                assert decision["saved_file"]["sha256"]==receipt["sha256"]
                extra={"ordinary_guard":geom.lock_checks(decision["review"])}
                target=by["prepare_reference_trial"]["body"]["selection"]["target"]
                assert target["triangle"]==73362 and preview["strength"]=="moderate"
                selection=by["prepare_reference_trial"]["body"]["selection"]
                weights=np.asarray(target["barycentric"])
                hist=selection["reference"]
                oldworld,oldfaces,_=prev.native(J(R/"fixture/holdout/GALLERY.json")["cases"]["artec"]["sources"]["historical"])
                historical=np.asarray(hist["barycentric"])@oldworld[oldfaces[hist["triangle"]]]*1000.
                local0=weights@original[faces[target["triangle"]]]
                local1=weights@trial[faces[target["triangle"]]]
                assert np.linalg.norm(historical-np.asarray(hist["world"])*1000)<.0001
                assert np.linalg.norm(local0-np.asarray(target["world"])*1000)<.0001
                extra["selected_same_material_point"]={"before_deficit_mm":float((historical-local0)@axis),
                    "after_deficit_mm":float((historical-local1)@axis),"actual_move_mm":float((local1-local0)@axis),
                    "tangent_separation_mm":float(np.linalg.norm((historical-local1)[:2]))}
            else:
                preview,extra=engineering_view(leaf,"development_001" if role=="dev" else "transfer_001")
            native_score=geom.score_engineering(original,healthy,trial,faces,axis)
            gain=native_score["before"]["rms_mm"]-native_score["after"]["rms_mm"]
            assert native_score["moved"]==64 and (gain>.021)==(not model)
            delta=trial-original
            assert not delta[:,:2].any()
            cs=preview["surface_estimate"]["continuous_stroke"]
            tries=cs["attempts"]
            scales=[]
            for a in tries:
                factor=a["scale"]/tries[-1]["scale"]
                angle=geom.fold_changes(original,original+delta*factor,faces)
                assert abs(angle["max_increase_deg"]-a["max_increase_deg"])<.003
                assert angle["increased_by_over_8_deg"]==a["new_fold_edges"]
                scales.append(dict(scale=a["scale"],max_increase_deg=angle["max_increase_deg"],
                                   excessive_edges=a["new_fold_edges"],edge=a["worst_edge"]))
            assert not scales[-1]["excessive_edges"] and abs(cs["planned_total_mm"]-native_score["total_mm"])<.00001
            results[name]={**receipt,**extra,"chosen_face":73362 if model else 73260,"strength":preview["strength"],
                           "score":native_score,"axial_rms_gain_mm":gain,"scale_tests":scales}
            fields[name]=(original,trial,faces)
    o,u,f=fields["holdout_engineering"]
    b,v,fm=fields["holdout_model"]
    assert np.array_equal(o,b) and np.array_equal(f,fm)
    og,g,fg=fields["development"]
    comparison={}
    for nm,lane,src,cand in [("development",prev.R/"engineering/r02/B_retessellated",og,g),
                            ("holdout",R/"engineering/a01/A_holdout",o,u)]:
        (base,fb),(a,fa),(restored,fr)=[prev.readxyz(lane,s) for s in ["BEFORE","PREVIEW","RESTORED"]]
        assert np.array_equal(fb,fa) and np.array_equal(fb,fr) and np.array_equal(fb,original_faces)
        assert np.array_equal(base,src) and np.array_equal(base,restored)
        out=geom.score_engineering(base,healthy,a,fa,axis)
        comparison[nm]={"A_axial_gain_mm":out["before"]["rms_mm"]-out["after"]["rms_mm"],
                        "A_moved":out["moved"],"B_and_A_exact_same_coordinates":bool(np.array_equal(cand,a))}
    assert comparison["holdout"]["B_and_A_exact_same_coordinates"] and not comparison["development"]["B_and_A_exact_same_coordinates"]
    assert np.array_equal((u!=o).any(1),(v!=o).any(1))
    subset=J(geom.recheck.PREVIOUS/"artec_input/INPUT.json")["expression_repair"]["licensed"]
    markers=J(geom.recheck.PREVIOUS/"p/c02/continuous/CURRENT_BIND.json")["value"]["source_vertices"]
    patch=f[np.any((o!=healthy).any(1)[f],axis=1)&np.isin(f,subset).all(axis=1)&~np.isin(f,markers).any(axis=1)]
    assert len(patch)==524
    areas=np.linalg.norm(np.cross(healthy[patch[:,1]]-healthy[patch[:,0]], healthy[patch[:,2]]-healthy[patch[:,0]]),axis=1)*.5
    tangent=(o-healthy)[:,:2][patch]
    tangent_rms=float(np.sqrt(np.average(((tangent**2).sum((1,2))+(tangent.sum(1)**2).sum(1))/12,weights=areas)))
    diag={}
    for label,d,base_scale,scales in [("model_point",v-o,.25,[.25,.375,.5]),("engineering_point",u-o,.5,[.25,.5])]:
        rec=[]
        for scale in scales:
            x=o+d*(scale/base_scale)
            scores=geom.score_engineering(o,healthy,x,f,axis)
            rec.append({"scale":scale,"actually_saved":scale==base_scale,"total_mm":scores["total_mm"],
                        "axial_gain_mm":scores["before"]["rms_mm"]-scores["after"]["rms_mm"],
                        **geom.fold_changes(o,x,f)})
        diag[label]=rec
    assert .021 < diag["model_point"][1]["axial_gain_mm"] and diag["model_point"][1]["max_increase_deg"]<8
    assert diag["model_point"][-1]["increased_by_over_8_deg"]==1
    return {"new_cold_files":results,"real_baseline_pairs":comparison,"shared_moved_points_holdout":int((v!=o).any(1).sum()),
            "holdout_tangential_rms_mm_unchanged":tangent_rms,
            "offline_same_field_and_matched_dose_checks":diag,
            "offline_limit":"Linear interpolation of native displacement arrays. No new preview, visibility or contact test, render, or file."}


def fresh_pictures():
    results={}
    with tempfile.TemporaryDirectory(prefix="human-eye-090-render-") as td:
        tmp=Path(td)
        with ZipFile(BytesIO(prev.git("archive","--format=zip",B,"human_eye_plugin"))) as archive:
            assert all((tmp/s).resolve().is_relative_to(tmp.resolve()) for s in archive.namelist())
            archive.extractall(tmp)
        helper=tmp/"human_eye_plugin/local_refine_visual.py"
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("BLENDER_","BLENDERMCP_","PYTHON"))}
        env.update(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1")
        for key in ["BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_EXTENSIONS","BLENDER_USER_DATAFILES"]:
            dest=tmp/key
            dest.mkdir()
            env[key]=str(dest)
        for cohort in ["development_001","transfer_001"]:
            report=J(R/"scoring/cold_render"/cohort/"RERENDER_AUDIT.json")
            matched={}
            for state,job in report["role_processes"].items():
                root=tmp/(cohort+state)
                root.mkdir()
                request=J(V(job["request"]))
                asset=V(job["asset"])
                assert Path(request["snapshot_path"]).resolve()==asset.resolve()
                assert hashlib.sha256(helper.read_bytes()).hexdigest()==J(V(job["actual_new_process"]))["helper"]["sha256"]
                request["source_gui_pid"]=os.getpid()
                request["deadline_ns"]=perf_counter_ns()+60_000_000_000
                spec=root/"RENDER_REQUEST.json"
                spec.write_text(json.dumps(request),encoding="utf-8")
                cmd=[str(BLENDER),"-b","--factory-startup","--disable-autoexec","-t","2",str(asset),
                     "--python-exit-code","21","-P",str(helper),"--",str(spec)]
                proc=subprocess.run(cmd,cwd=root,env=env,capture_output=True,timeout=70)
                assert proc.returncode==0,(proc.stdout+proc.stderr)[-2900:]
                for role,pic in job["actual_pictures"].items():
                    image=root/(pic["view"]+".png")
                    assert image.read_bytes()==V(pic["ordinary_original"]).read_bytes()
                    matched[role]=pic["ordinary_original"]["sha256"]
            assert set(matched)==required
            results[cohort]=matched
    return results


def first_owners(world, faces, cam, points):
    # Project every native triangle, including same-slot triangles on other objects.
    m=np.array(cam["world_camera"])
    camxyz=(world-m[:3,3]) @ m[:3,:3]
    tri=camxyz[faces]
    low,high=tri[:,:,:2].min(1),tri[:,:,:2].max(1)
    def cross(a,b):
        return a[:,0]*b[:,1]-a[:,1]*b[:,0]
    result=[]
    for pt,legal in points:
        q=(pt-m[:3,3]) @ m[:3,:3]
        rows=np.flatnonzero(((low-2e-12<=q[:2])&(q[:2]<=high+2e-12)).all(1))
        a,b,c=tri[rows].transpose(1,0,2)
        v,w,rel=b[:,:2]-a[:,:2],c[:,:2]-a[:,:2],q[:2]-a[:,:2]
        det=cross(v,w)
        with np.errstate(divide="ignore",invalid="ignore"):
            u=cross(rel,w)/det
            k=cross(v,rel)/det
        ok=(abs(det)>1e-18)&(u>=-2e-8)&(k>=-2e-8)&(u+k<=1+2e-8)
        z=(1-u[ok]-k[ok])*a[ok,2]+u[ok]*b[ok,2]+k[ok]*c[ok,2]
        assert len(z) and z.max()<0
        owner=set(rows[ok][z>=z.max()-.00015/1000].tolist())
        delta=float((z.max()-q[2])*1000)
        result.append((bool(owner and owner<=legal and abs(delta)<.008),sorted(owner),delta))
    return result


def seven_controls():
    specs=J(R/"scoring/PHYSICAL_AND_ORDINARY_CONTROLS_090.json")["physical_source_cases"]
    before,_=prev.readxyz(R/"engineering/s01/B_dev","BEFORE")
    clean,_=prev.readxyz(R/"engineering/s01/B_dev","PREVIEW")
    cases={}
    for case,meta in specs.items():
        obs=meta["observation"]
        raw=J(V(obs["raw"]))
        world,faces,objs=npz(V(obs["native"]),"world","triangles","object_index")
        regid,desc=next((int(k),v) for k,v in raw["native_object_name_by_id"].items() if v["name"]=="Registered surface")
        corner=meta["native_exact_vertex"]+desc["vertex_offset"]
        point=world[corner]
        assert np.array_equal(point,raw["exact_endpoint_world"])
        incident=set(np.where((faces==corner).any(1)&(objs==regid))[0].tolist())
        assert incident==set(meta["original_incident_triangles"])
        points=[(point,incident)]
        for row in sorted(incident):
            tri=world[faces[row]]
            if meta["source"]=="historical":
                points.append((.985*point+.015*tri.mean(0),{row}))
            else:
                for n in faces[row]:
                    if n!=corner:
                        points.append((.985*point+.015*(point+world[n]+tri.mean(0))/3,{row}))
        assert len(points)==11
        rays={key:first_owners(world,faces,cam,points) for key,cam in raw["fixed_cameras"].items()}
        assert all(row[0] for v in rays.values() for row in v[1:])
        for key,v in rays.items():
            assert v[0][0]==(obs["exact_by_role"][key]["status"]=="verified_first_linked_surface")
        leaf=R/"engineering/c01"/("B_"+case)
        w=Wires(leaf)
        _,prep,_=w.get("GENUINE_MEDIUM_PREPARATION")
        assert prep["moved_vertex_count"]==prep["writes"]==0
        if "scene_" in case:
            assert prep["reason"]=="historical_full_visible_scene_unverified" and prep["trial_attempts_remaining"]==1
            assert "preview" not in [v.get("params",{}).get("arguments",{}).get("op") for v in w.tx.values()]
            verdict="historical_scene_incomplete_before_trial"
        elif case=="current_front":
            _,trial,_=w.get("ORDINARY_MEDIUM_PREVIEW")
            assert trial["deformation_visibility"]["phase"]=="before_write" and not trial["transiently_written"] and not trial["wrote_shape_key"]
            assert trial["reason"]=="local_refine_deformation_visibility_occluded" and trial["selected_draft_restored_exactly"]
            one,two=[npz(leaf/n,"world_mm","faces") for n in ["ACTUAL_NATIVE_BEFORE.npz","REFUSED_PREVIEW_RESTORED.npz"]]
            assert all(np.array_equal(a,b) for a,b in zip(one,two))
            verdict="whole_stroke_refused_before_write"
        else:
            _,trial,_=w.get("ORDINARY_MEDIUM_PREVIEW")
            _,revert,_=w.get("ACTUAL_REVERT_AND_VERIFY")
            assert trial["status"]=="previewed" and revert["current_state"]["exact"]
            a,b,c=[prev.readxyz(leaf,n)[0] for n in ["BEFORE","PREVIEW","RESTORED"]]
            assert np.array_equal(a,c) and np.array_equal(a,before)
            if "behind" in case:
                assert np.array_equal(b,clean)
                verdict="clear_stroke_reproduced_then_reverted"
            else:
                assert np.array_equal(a[36316],b[36316]) and np.any(a!=b)
                verdict="specific_corner_fixed_other_points_moved_then_reverted"
        cases[case]={"ten_neighbors_visible_in_both_views":True,"native_exact_vertex":meta["native_exact_vertex"],
                     "exact_first_layer":{k:{"only_registered_incident_faces":a[0][0],"triangles":a[0][1],
                                             "depth_in_front_of_corner_mm":a[0][2]} for k,a in rays.items()},"ordinary_outcome":verdict}
    assert len(cases)==7
    return cases


def ordinary_regression():
    data=J(R/"scoring/INDEPENDENT_128_AND_SCOPE_GUARDS_090.json")
    new=R/"engineering/h01/B_holdout"
    base=next(prev.R.rglob("HOLDOUT_CHANGED_00.json")).parent
    b,a=Wires(new),Wires(base)
    groups=Counter()
    for group,rows in data["ordinary_legacy_128_native_regression"]["attempts_by_fixed_region"].items():
        for row in rows:
            tag=V(row["ordinary_receipt"]).stem
            _,fresh,_=b.get(tag)
            _,old,_=a.get(tag)
            for k in ["target","reference","transfer","decision","repair_direction","geometry_edit_authorized","proposed_outward_gap_mm","relative_target_minus_reference","tangent_separation_mm"]:
                if k in fresh or k in old:
                    assert fresh[k]==old[k],(tag,k)
            for side,slot in [("current","target"),("historical","reference")]:
                truth=row["own_endpoints"][side]
                reached=fresh["material_correspondence"][side]
                assert reached==old["material_correspondence"][side]
                assert reached["triangle"]==truth["independent_expected_triangle"]==truth["triangle"]
            assert fresh["writes"]==0
            groups[(group,bool(row["eligible_relative_change"]))]+=1
    app_counts={}
    for lane in J(R/"consumer/APP_FINAL.json")["lanes"]:
        slot=V(lane["result"]).parent
        ops=prev.p.old.app_operator_calls(slot)
        assert J(slot/"RESULT.json")["count_actual_turns"]==0
        app_counts[slot.name]=len(ops)
    assert sum(groups.values())==128 and sum(app_counts.values())==16 and len(app_counts)==4
    return {"same_raw_endpoints_and_relation_089_to_090":{str(k):v for k,v in sorted(groups.items())},"no_model_App_engineering_calls":app_counts}


def natural():
    result={}
    for name in ["s01","s02"]:
        leaf=R/"consumer/formal_001"/name
        calls=app.direct_calls(leaf)
        frames=app.model_stream(leaf)
        turn=J(leaf/"turn_1/TURN.json")
        text=(leaf/"turn_1/FINAL.txt").read_text(encoding="utf-8").strip()
        assert any(f["role"]=="assistant" and f["text"].strip()==text for f in frames)
        assert all(c["turn"]==turn["turn_id"] for c in calls)
        by={c["op"]:c for c in calls}
        def reached(c):
            wire=c["wire"]["content"][0]["text"]
            return [f for f in frames if f["turn"]==turn["turn_id"] and app.includes_wire_text(f,wire)]
        assert all(reached(c) for c in calls)
        seconds=lambda ns:round((ns-turn["posted_ns"])/1e9,6)
        links=app.original_links(text)
        if name=="s01":
            view=by["view_preview"]
            pngs,roles,opened=app.pictures(view["wire"],view["body"])
            ins=[f for f in reached(view) if f["images"]==pngs]
            assert len(ins)==1 and required<=roles.keys() and {opened[x] for x in required}<=set(links)
            assert len([f for f in links if f.endswith(".png")])==5 and len([f for f in links if f.endswith(".blend")])==1
            assert Path(next(f for f in links if f.endswith(".blend"))).resolve().is_relative_to((leaf/"delivery").resolve())
            assert hashlib.sha256(Path(links[-1]).read_bytes()).hexdigest()==by["decide_preview"]["body"]["saved_file"]["sha256"]
            first=calls[1]
            assert first["op"]=="compare_reference" and "inspect_changed_target_material_point" in first["body"]["next_actions"]
            issued=first["body"]["next_actions"]["inspect_changed_target_material_point"]
            next_args=issued["compare_these_points_if_selected"]["arguments"]
            chosen=by["prepare_reference_trial"]["body"]["selection"]
            assert next_args["target"]["pixel"]==chosen["target"]["pixel"] and next_args["reference"]["pixel"]==chosen["reference"]["pixel"]
            assert "0.132" in text and "0.743" in text
            extra={"same_draft_image_roles":sorted(roles),"earliest_evidence_s":seconds(reached(first)[0]["at_ns"]),
                   "all_same_draft_images_s":seconds(ins[0]["at_ns"]),"verified_receipt_s":seconds(reached(by["decide_preview"])[0]["at_ns"]),
                   "user_openable_png":5,"user_openable_blend":1,"location_from_tool_suggestion":True,
                   "limitation_of_wording":"Final said no new folds. Ordinary check certifies no added fold above its limit at this pose."}
        else:
            valid=[c for c in calls if c["body"]["status"]=="regional_reference_compared"]
            assert len(valid)==2 and not list((leaf/"delivery").glob("*.blend"))
            for c in valid:
                coverage=c["body"]["target"]["coverage"]
                assert coverage["attempted"]==coverage["cross_version_unknown"]==81 and not coverage["paired_same_material_location"]
                assert c["body"]["repair_direction"]["status"]=="unknown" and not c["body"]["writes"]
            assert not {"preview","decide_preview","commit"} & set(by)
            def readstate(tag):
                s=J(leaf/(tag+".json"))["response"]["result"]["result"]
                return json.loads(s.split("SIGNATURE=",1)[1])
            assert readstate("NATIVE_BEFORE_APP")==readstate("NATIVE_AFTER_APP")
            assert "0/81" in text and "不能据旧稿给出现稿明确的内推、外提或削平方向" in text
            extra={"same_material":0,"attempted_per_region":81,"no_direction_or_write":True,"earliest_evidence_s":seconds(reached(valid[0])[0]["at_ns"])}
        usage=[]
        for line in (leaf/"app_protocol/RX.jsonl").open(encoding="utf-8-sig"):
            e=json.loads(line)
            if e.get("method")=="thread/tokenUsage/updated" and e["params"]["turnId"]==turn["turn_id"]:
                usage.append(e["params"]["tokenUsage"]["total"])
        assert usage[-1]==turn["token_usage"][-1]["tokenUsage"]["total"]
        result[name]={"calls":[c["op"] for c in calls],"actual_product_errors":sum(bool(c["wire"]["isError"]) for c in calls),
                      "usage":usage[-1],"time_to_user_final_s":seconds(turn["final_ns"]),**extra}
    assert sum(len(x["calls"]) for x in result.values())==13
    return result


def custody():
    sig=json.loads(prev.git("show",IMPL+":"+DIRECTORY+"/EVIDENCE.json"))
    assert prev.git("rev-parse",IMPL+"^").decode().strip()==B
    for f in sig["source_files"]:
        assert hashlib.sha256(prev.git("show",IMPL+":"+DIRECTORY+"/"+f["relative"])).hexdigest()==f["sha256"]
    for entry in sig["primary_evidence"].values():
        V(entry)
    manifest=V(sig["inventory"])
    assert sig["inventory"]["sha256"]=="38490cc5aff159fc53e41afac056278d04153dced53af1bbc9d8bbc3b2592696"
    data=J(manifest)
    listed=set()
    for e in data["files"]:
        f=(R/e["relative"]).resolve()
        assert f.is_relative_to(R.resolve()) and Path(e["path"]).resolve()==f and f not in listed
        V(e)
        listed.add(f)
    terminal={f.resolve() for f in R.rglob("*") if f.is_file() and f!=manifest}
    assert listed<=terminal and terminal-listed<={(R/"coordination/COMPLETION_CALLBACK.json").resolve()}
    assert len(listed)==data["entries"]==2680 and sum(f.stat().st_size for f in listed)==data["file_bytes"]==1586416097
    cleanup=J(R/"cleanup_090_receipts/CLEANUP_RESULT.json")
    removed={}
    reasons=Counter()
    for line in (R/"cleanup_090_receipts/ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        row=json.loads(line)
        e=row["file"]
        f=(R/e["relative"]).resolve()
        assert f.is_relative_to(R.resolve()) and not f.exists() and f not in listed and f not in removed
        reasons[row["basis"]]+=1
        if row["basis"]=="byte_identical_to_retained_source":
            assert e["sha256"]==row["recovery"]["sha256"]
            V(row["recovery"])
        removed[f]=e["bytes"]
    c=cleanup["counts"]
    assert len(removed)==c["removed_files"]==c["before"]["files"]-c["after"]["files"]==1093
    assert sum(removed.values())==c["removed_bytes"]==c["before"]["bytes"]-c["after"]["bytes"]==577413194
    def open_entry(e):
        rc=e["receipt"]
        f=V(rc) if "path" in rc else prev.pinfile(rc,(R/rc["relative"]).resolve())
        assert f.resolve()==Path(e["path"]).resolve()
        if f.suffix.lower()==".png":
            with Image.open(f) as image:
                image.load()
                if "dimensions" in e:
                    assert list(image.size)==e["dimensions"]
        return f.suffix.lower()
    new=Counter(open_entry(e) for e in cleanup["reopened"])
    old=Counter(open_entry(e) for e in cleanup["reopened_shared_read_only_links"])
    assert not cleanup["final_process_check"]["processes"] and not cleanup["final_process_check"]["listeners"]
    return {"source_commit":IMPL,"tested_product":B,"manifest_sha256":sig["inventory"]["sha256"],
            "files":len(listed),"bytes":data["file_bytes"],"deleted_reconstructible_files":len(removed),
            "deleted_logical_bytes":sum(removed.values()),"deletion_reasons":dict(reasons),
            "retained_deliverables_and_links_rechecked":dict(new),"prior_read_only_links":dict(old),
            "owned_at_experiment_close":{"processes":0,"listeners":0}}


def main():
    out={"scope":"One Artec source and pose, two current/history variants and a distinct ambiguous plane. No natural A/B.",
         "custody":custody(),"ordinary_regression":ordinary_regression(),"native":native_scores(),
         "point_visibility_and_ordinary_outcomes":seven_controls(),"model":natural(),"planning_cold_rerender":fresh_pictures()}
    payload=(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")
    dest=HERE/"RESULT.json"
    if sys.argv[1:]==["--check"]:
        assert dest.read_bytes()==payload
    else:
        assert sys.argv[1:]==[]
        dest.write_bytes(payload)
    print("PASS",hashlib.sha256(payload).hexdigest(),len(payload))


if __name__=="__main__":
    main()
