"""Planning calibration only. Published summaries never supply production with a material map."""
import argparse
import ast
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parent/"m6_reference_shape_intent_088"))
import freeze_088 as cal

old=cal.prior
rec,verify,sha=old.record,old.verified,old.a.sha
project,Surf=cal.project,cal.Surface
GALLERY=old.G.recheck.GALLERY
W76=Path("D:/HumanEye/runs/M6-PLUGIN-SAME-SIDE-SURFACE-TRANSFER-076/wind")
R88=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-REFERENCE-SHAPE-INTENT-088")
BASE="569f81357e1c92fd18b3001d179c3bf8389e43af"
PREV="a84460b7a9553e936fc7517bac30c7306ed630d1"
MODEL="31652cca8b4c3f54c09a382277c71f8020e23d7e"
EPS=.021  # mm, historical Artec measured-change threshold; stricter endpoint tests are separate.


def grid(box,side):
    return [[x,y] for y in np.linspace(box["y1"],box["y2"],side) for x in np.linspace(box["x1"],box["x2"],side)]


def wind(gallery,request):
    surface={k:cal.ArchivedSurface(x) for k,x in gallery.items()}
    src=rec(W76/"construct_001/SOURCES.json");raw=rec(verify(src["historical_origin"]))
    pre=rec(HERE.parent/"m6_held_out_skin_target_075_review/WIND_PRETRANSPLANT.json")
    mpath=cal.geometry["CHECK"](Path(pre["v18_topology_map"]),pre["map_sha256"])
    kept=rec(mpath)["kept_original_faces"]; reverse={old_face:i for i,old_face in enumerate(kept)}
    with np.load(verify(src["native_current"])) as c,np.load(verify(src["native_archive"])) as h:
        starts,counts,cv,uv=c["loop_start"],c["loop_total"],c["loop_vertices"],c["uv_0"]
        assert np.array_equal(c["triangles"],surface["current"].tri) and np.array_equal(h["triangles"],surface["historical"].tri)
        # Return source provenance only. No material assignment is fabricated for the archive.
        def classify(source,pt):
            s=surface[source]; hit=s.hit("oblique",pt)
            if not hit: return "no_eligible_two_view_hit",None
            t,pos=hit; face=int(s.poly[t])
            if source=="current":
                if face>=len(kept):return "not_in_inherited_face_list",face
                of,cf=kept[face],face
            else:
                if face not in reverse:return "not_in_inherited_face_list",face
                of,cf=face,reverse[face]
            if of>=len(raw["polygons"]):return "absent_original_polygon",face
            slic=slice(starts[cf],starts[cf]+counts[cf])
            if list(cv[slic])!=raw["polygons"][of]:return "loop_identity_changed",face
            ouv=np.asarray([raw["uv"][j] for j in raw["polyloops"][of]],np.float32)
            if not np.array_equal(uv[slic],ouv):return "authored_uv_changed",face
            mate=surface["historical" if source=="current" else "current"]
            target=of if source=="current" else cf; inds=s.tri[t]; rows=np.flatnonzero(mate.poly==target)
            if not any(set(v)==set(inds) for v in mate.tri[rows]):return "retained_polygon_other_diagonal",face
            a,b,c0=s.xyz[inds]
            uvw=np.linalg.lstsq(np.column_stack((b-a,c0-a)),pos-a,rcond=None)[0]
            corresponding=np.array([1-uvw.sum(),*uvw])@mate.xyz[inds]
            other=mate.hit("oblique",project(corresponding,mate.views["oblique"].view)[0])
            if not other or int(mate.poly[other[0]])!=target or np.linalg.norm(other[1]-corresponding)*1000>.008:
                return "retained_but_other_endpoint_unverified",face
            return "same_authored_polygon_corners_and_uv_visible",face
        results={}
        for role,source in (("target","current"),("reference","historical")):
            box=request[role]["selection"]["box"];tags=[classify(source,pt) for pt in grid(box,9)]
            anchor=[(box["x1"]+box["x2"])/2,(box["y1"]+box["y2"])/2]
            results[source]={"box":box,"attempted":len(tags),"counts":dict(Counter(t[0] for t in tags)),
                             "anchor":dict(zip(("class","polygon"),classify(source,anchor)))}
        # Predefined neighbouring cheek region, reported separately even if every ray misses.
        cb=dict(x1=735,y1=885,x2=850,y2=960)
        results["current_cheek_control"]={"box":cb,"attempted":81,"counts":dict(Counter(classify("current",p)[0] for p in grid(cb,9)))}
        # A separate availability probe after the fixed neighbouring control. Never substitute it for either original box.
        ss=surface["current"];meta=ss.views["oblique"].view
        xy=project(ss.xyz[ss.tri].mean(axis=1),meta)[0]; middle=np.array([792.5,827.5])
        pool=np.flatnonzero((ss.poly<len(kept)) & np.isin(ss.slots,ss.allowed) &
                            (xy>=0).all(axis=1) & (xy<np.array(meta["full_resolution"])).all(axis=1))
        order=pool[np.lexsort((pool,np.sum((xy[pool]-middle)**2,axis=1)))]
        witness=None
        for rank,t in enumerate(order[:512],1):
            status,poly=classify("current",xy[t])
            if status=="same_authored_polygon_corners_and_uv_visible" and poly==ss.poly[t]:
                witness=dict(rank=rank,oblique_px=xy[t].tolist(),distance_from_current_box_center_px=float(np.linalg.norm(xy[t]-middle)),
                             current_triangle=int(t),current_polygon=poly,archive_polygon=kept[poly],scope="geometry provenance only")
                break
        retained=np.isin(ss.poly,np.asarray(list(src["same_current_directed_face_index"].values())))
        tri_counts={str(int(i)):int(np.count_nonzero(retained&(ss.slots==i))) for i in np.unique(ss.slots)}
        registered=np.isin(ss.slots,ss.allowed)
        assert registered.sum()==935 and not (retained&registered).any()
        return dict(regions=results,directed_polygons_with_equal_uv=src["current_uv_matches_on_shared_directed_faces"],
                    archive_face_material_ids=src["actual_native_archive_has_face_material_ids"],map_sha256=pre["map_sha256"],
                    current_inherited_triangles_by_slot=tri_counts,registered_current_skin_slots=ss.allowed,
                    registered_current_skin_triangles=int(registered.sum()),registered_current_skin_triangles_in_retained_faces=int((retained&registered).sum()),
                    search_separate_witness_candidates=len(pool),search_separate_inherited_witness=witness,material_or_write_grant=False)


def anchors(xyz,tri,other,otri):
    """Small feasibility probe on a declared common scan. Distinct co-locations seed graph propagation.

    This need not handle true edge rewiring, tangent slide, occlusion or identity ambiguity on arbitrary assets.
    Truth IDs are not arguments, and none of the per-point matches is returned to the product.
    """
    def unique(x):
        data=np.array(x,dtype="<f8",order="C",copy=True);data[data==0]=0.
        v=data.view("V24").ravel();values,idx,counts=np.unique(v,return_index=True,return_counts=True)
        return values[counts==1],idx[counts==1]
    def adjacency(f,n):
        p=np.r_[f[:,0],f[:,1],f[:,2]];q=np.r_[f[:,1],f[:,2],f[:,0]]
        e=np.unique(np.r_[p,q].astype(np.int64)*n+np.r_[q,p])
        return SimpleNamespace(indptr=np.r_[0,np.cumsum(np.bincount(e//n,minlength=n))],indices=e%n)
    av,ai=unique(xyz); bv,bi=unique(other)
    _,ac,bc=np.intersect1d(av,bv,assume_unique=True,return_indices=True)
    mp=np.full(len(xyz),-1,dtype=int);mp[ai[ac]]=bi[bc]
    used=np.zeros(len(other),bool);used[mp[mp>=0]]=True
    adj=adjacency(tri,len(xyz)); oadj=adjacency(otri,len(other))
    def descriptors(i,oldside):
        g=oadj if oldside else adj; nn=g.indices[g.indptr[i]:g.indptr[i+1]]
        known=nn[used[nn]] if oldside else mp[nn][mp[nn]>=0]
        return tuple(sorted(known)) if len(known)>=3 else ()
    rounds=[]
    while np.any(mp<0):
        left=defaultdict(list);right=defaultdict(list)
        for i in np.flatnonzero(mp<0):left[descriptors(i,False)].append(i)
        for i in np.flatnonzero(~used):right[descriptors(i,True)].append(i)
        adds=[(v[0],right[k][0]) for k,v in left.items() if k and len(v)==1 and len(right[k])==1]
        if not adds:break
        for i,j in adds:mp[i]=j;used[j]=True
        rounds.append(len(adds))
    return mp,len(ac),rounds


def scans(sources,request,normal,temp):
    h0,c0=[np.load(verify(sources[k]["native"])) for k in ("historical","current")]
    with h0 as h,c0 as c:
        H,C,F=h["world"],c["world"],c["triangles"]
        assert np.array_equal(F,h["triangles"]) and len(H)==len(C)==150002
        views=sources["current"]["views"]; front=views["front"];mat=np.array(front["world_camera"])
        gap=C-H;measured=gap@mat[:3,2];assert np.max(np.linalg.norm(gap-measured[:,None]*mat[:3,2],axis=1))*1000<1e-6
        # Keep the original axial dent; add an independent in-plane component as an identification challenge.
        # This is stimulus preparation. Only the resulting current mesh goes to the blind matcher.
        T=np.asarray(C+(.5*np.abs(measured))[:,None]*mat[:3,0],np.float32).astype(float)
        pixels=project(H,front)[0][F].mean(axis=1)
        patch=(pixels[:,0]>=960)&(pixels[:,0]<=1045)&(pixels[:,1]>=515)&(pixels[:,1]<=610)
        _,depth=project(H[F].mean(axis=1),front)
        # Restrict splitting to the visible-side portion of the head near the original registered site.
        depth0=float(project(H[F[73260]].mean(axis=0),front)[1])
        patch &= abs(depth-depth0)<.010
        gallery=rec(GALLERY)["cases"]
        job={"temp":str(temp),"to_split":np.flatnonzero(patch).tolist(),"original_faces_sha256":sha(F.tobytes()),
             "sources":[{"role":k+"/"+t,"path":str(verify(v["source"])),"object":v["object_name"]} for k in ("artec","wind") for t,v in gallery[k]["sources"].items()]}
        file=temp/"inputs.json";file.write_text(json.dumps(job),encoding="utf-8")
        blender=old.G.recheck.BLENDER
        proc=subprocess.run([str(blender),"--background","--factory-startup","--disable-autoexec","--python-exit-code","1",
                             "--python",str(HERE/"native_probe.py"),"--",str(file)],capture_output=True,
                            text=True,encoding="utf-8",errors="replace",timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode!=0: raise RuntimeError(proc.stdout[-2000:]+proc.stderr[-600:])
        out,=[json.loads(v.split(" ",1)[1]) for v in proc.stdout.splitlines() if v.startswith("M6_089_PRIVATE_READ ")]
        for row in sources.values():verify(row["source"])
        cam=lambda xyz,f:{k:Surf(xyz,f,views[k]) for k in ("front","oblique")}
        ht,ct=cam(H,F),cam(T,F); d={}
        function_path="human_eye_plugin/local_refine_guided_region_native.py"
        source=old.git("show",f"{BASE}:{function_path}").decode("utf-8")
        body=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="_correspondence")
        mod={"np":np};exec(compile(ast.Module(body=[body],type_ignores=[]),function_path,"exec"),mod)
        scope=SimpleNamespace(faces=F,points=T,polygons=c["polygons"],loops=c["triangle_loops"])
        auth={"historical_blend_sha256":sources["historical"]["source"]["sha256"]}
        assert mod["_correspondence"](sources,auth,scope,c["material_slots"],
                (None,h["triangles"],H,h["polygons"],h["material_slots"],h["triangle_loops"])) is None
        for variant in ("reordered","retessellated"):
            with np.load(temp/(variant+".npz")) as z: xyz=z["xyz"].astype(float); face=z["tri"]
            mp,nseed,rounds=anchors(T,F,xyz,face);new_views=cam(xyz,face)
            provisional=mp>=0; err=np.linalg.norm(H[provisional]-xyz[mp[provisional]],axis=1)*1000
            old_reason=mod["_correspondence"](sources,auth,scope,c["material_slots"],
                               (None,face,xyz,np.arange(len(face)),np.zeros(len(face),int),np.arange(face.size).reshape(face.shape)))
            assert old_reason=="ordered_native_surface_differs_no_material_map"
            d[variant]=dict(seed_vertices=nseed,propagated_by_iteration=rounds,unmatched_vertices=int((mp<0).sum()),
                            wrong_provisional_vertices_over_021_mm=int((err>EPS).sum()),original_order_gate=old_reason,
                            region_results={})
            # For calibration only, verify mapped coordinates versus the separate original source data.
            for key,box in (("changed",request["target"]["selection"]["box"]),("normal",normal["target"]["selection"]["box"])):
                diff=[];err_full=[]; known=bad=good_changed=inside_children=0;endpoint_err=[]; split_parents=set()
                for pp in grid(box,9):
                    hit=ct["front"].first(pp)
                    if not hit:continue
                    row,w=hit; ids=F[row];now=w@T[ids]; expected=w@H[ids]
                    if not all((q:=camera.first(project(pos,camera.view)[0])) is not None and q[0]==row
                               for camera,pos in ((ct["oblique"],now),(ht["front"],expected),(ht["oblique"],expected))):continue
                    eq=ht["front"].first(pp)
                    if not eq:continue
                    samepixel=eq[1]@H[F[eq[0]]];deviation=float(np.linalg.norm(samepixel-expected)*1000);diff.append(deviation)
                    changed=np.linalg.norm(now-expected)*1000>EPS
                    if changed:good_changed+=1
                    if not (mp[ids]>=0).all(): continue
                    known+=1; proposal=w@xyz[mp[ids]];e=float(np.linalg.norm(proposal-expected)*1000);err_full.append(e)
                    if e>EPS:bad+=1
                    hits=[v.first(project(proposal,v.view)[0]) for v in new_views.values()]
                    if all(q is not None for q in hits) and hits[0][0]==hits[1][0]:
                        endpoint_err.append(max(float(np.linalg.norm(b@xyz[face[j]]-expected)*1000) for j,b in hits))
                        if not np.array_equal(np.sort(face[hits[0][0]]),np.sort(mp[ids])):
                            inside_children+=1;split_parents.add(int(row))
                d[variant]["region_results"][key]=dict(grid=81,four_view_homologous=len(diff),above_repeatability=good_changed,
                         provisional_corner_predictions=known,wrong_provisional_matches=bad,
                         max_corner_transfer_error_mm=max(err_full,default=None),
                         real_reindexed_mesh_two_view_endpoint_count=len(endpoint_err),max_endpoint_error_mm=max(endpoint_err,default=None),
                         different_target_subtriangle=inside_children,distinct_hit_subdivided_parents=len(split_parents),
                         same_front_pixel_wrong_over_021_mm=sum(v>EPS for v in diff),same_pixel_max_material_error_mm=max(diff,default=None))
        assert d["retessellated"]["region_results"]["changed"]["same_front_pixel_wrong_over_021_mm"]>20
        return dict(private_native_blender=out,registered_same_pose_change_mm=float(np.linalg.norm(gap,axis=1).max()*1000),
                    original_motion_vertices=int((np.linalg.norm(gap,axis=1)>0).sum()),added_tangent_peak_mm=float(np.max(abs(measured))*500),
                    public_front_boxes={"changed":request["target"]["selection"]["box"],"normal":normal["target"]["selection"]["box"]},
                    reorder_and_retessellation=d,product_calls=0,evaluated_blender_copies_saved=0)


def ambiguity_control():
    # A uniform unmarked plane admits two interior material motions with the same displayed surfaces and boundary.
    # Phi(u,v)=(u + a sin(pi*u) sin(pi*v),v) on [0,1]^2; derivative lower bound proves no fold.
    width_mm=4.;a=.08;shift=width_mm*a
    assert 1-np.pi*a>0 and shift>2*EPS
    return dict(boundary_motion_mm=0,identical_visible_plane=True,identity_or_interior_sheet_slide_at_center_mm=shift,
                jacobian_lower_bound=float(1-np.pi*a),pairwise_error_threshold_mm=EPS,
                valid_output_without_material_evidence="indeterminate correspondence")


def main(check):
    assert old.digest(GALLERY)=="4723f399d8e144b2b636a3a10c3589939fddc288c7b5d240f5b152d8af69df4b"
    r0=HERE.parent/"m6_reference_shape_intent_088_review/RESULT.json"
    assert old.digest(r0)=="f41ffc95627a4e206f93416b80b4141ed76af9761cd521b6d7fa30d799073dfc"
    g=rec(GALLERY)["cases"]; e=R88/"engineering"
    wind_row=old.G.ordinary(e/"b02/B_wind","TRUE_087_TOWARD_CHEEK")
    target,normal=(old.G.ordinary(e/"b03/B_artec",tag) for tag in ("TRUE_087_ARTEC_CHANGED","TRUE_087_ARTEC_UNCHANGED"))
    with TemporaryDirectory(prefix="m6-planning-089-") as tmp:
        results=scans(g["artec"]["sources"],target,normal,Path(tmp))
    assert not Path(tmp).exists()
    for data in g.values():
        for item in data["sources"].values(): verify(item["source"])
    data=dict(cycle="M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089",implementation_parent=PREV,
              accepted_geometry_baseline=BASE,nonadopted_088_explanation=MODEL,previous_review_sha256=old.digest(r0),
              gallery_sha256=old.digest(GALLERY),source_files={k:{n:z["source"] for n,z in v["sources"].items()} for k,v in g.items()},
              planning_source_probe=results,wind=wind(g["wind"]["sources"],wind_row),indistinguishable_plane=ambiguity_control(),
              status="planning_calibration_only",private_temp_removed=True,formal_model_calls=0)
    encoded=(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode()
    path=HERE/"CASEBOOK.json"
    if check:assert path.read_bytes()==encoded
    else:path.write_bytes(encoded)
    print("089",sha(encoded),results["reorder_and_retessellation"],data["wind"]["regions"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    main(parser.parse_args().check)
