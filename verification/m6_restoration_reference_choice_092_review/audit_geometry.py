"""Recompute fixed-domain shape quality directly from saved Blender scenes and public registration."""
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
import hashlib
import json
import subprocess
import numpy as np

HERE=Path(__file__).resolve().parent
R=Path("D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
VIS=Path("D:/HumanEye/runs/M6-PLANNING-RESTORATION-REFERENCE-CHOICE-092/neutral")
BLENDER=Path("D:/Tools/blender5.2/blender.exe")
J=lambda p:json.loads(Path(p).read_bytes())
H=lambda x:hashlib.sha256(x).hexdigest()
DS=J(HERE.parent/"m6_restoration_reference_choice_092/CASEBOOK.json")["lee_public_inputs"]
FROZEN=J(R/"scoring/INDEPENDENT_DOMAIN.json")


def picture_metrics(p,q):
    def pixels(path):
        with Image.open(path) as im:
            im.load()
            return np.asarray(im.convert("RGB"),dtype=np.int16)
    a,b=pixels(p),pixels(q)
    assert a.shape==b.shape==(1440,1440,3)
    diff=np.abs(a-b).max(axis=2)
    return dict(max_channel=int(diff.max()),changed=int(np.count_nonzero(diff)),
                at_least_4=int((diff>=4).sum()),before_RGB=H(a.astype("u1").tobytes()),
                after_RGB=H(b.astype("u1").tobytes()))


def lee_score(s, uvgrid, domain, shifts):
    f = s["LeeB"]["faces"]
    target = s["reference"]["xyz"]
    original = s["damaged"]["xyz"]
    repaired = s["LeeB"]["xyz"]
    for tag in ("LeeA","LeeB","reference","light","damaged"):
        assert np.array_equal(s[tag]["faces"],f)
    for tag in ("LeeA","LeeB"):
        assert np.array_equal(s[tag]["off"],original)
        assert np.array_equal(s[tag]["xyz"],repaired)
        assert np.array_equal(s[tag]["off_normals"],s["damaged"]["normals"])
    assert np.array_equal(s["LeeA"]["normals"],s["LeeB"]["normals"])
    assert np.array_equal(s["light"]["xyz"],target) and np.array_equal(s["light"]["normals"],s["reference"]["normals"])
    scale=.06
    # The study uses the positive world-Z axis; check that the geometric change is axial here.
    assert np.array_equal(original[:,:2],repaired[:,:2]) and np.array_equal(original[:,:2],target[:,:2])
    d0,d1 = (mat[:,2]/scale-target[:,2]/scale for mat in (original,repaired))
    moved = (original!=repaired).any(axis=1)
    mm = np.linalg.norm(original-repaired, axis=1)*1000
    curface=domain["center"]["triangle"]
    domainids=uvgrid["source_ids"][uvgrid["valid"]&uvgrid["target"]]
    allids=np.unique(domainids)
    assert H(allids.astype("<i8").tobytes())==domain["native_domain_face_list_i8_sha256"]
    assert len(allids)==68 and curface in allids
    permit = J(R/"engineering_inputs/LEE_READY.json")["public_permit"]
    licensed = np.isin(np.arange(len(original)),permit["licensed"])
    normal = abs(d0)<=.00035
    def area(x):
        return np.linalg.norm(np.cross(x[:,1]-x[:,0],x[:,2]-x[:,0]),axis=1)/2
    def measure(ids):
        tris=f[ids]
        ar=area(target[tris]/scale)
        touched=moved[tris].any(axis=1)
        # Three-edge-midpoint quadrature is exact for the square of a linear residual over one triangle.
        def moments(vals):
            c=vals[tris]
            mids=(c+np.roll(c,1,axis=1))/2
            return ar * (mids**2).mean(axis=1)
        ss0,ss1=map(moments,(d0,d1))
        r0,r1=(np.sqrt(v.sum()/ar.sum()) for v in (ss0,ss1))
        assert np.array_equal(ss0[~touched],ss1[~touched])
        return dict(faces=len(ids),before_RMS_U=float(r0),after_RMS_U=float(r1),gain_U=float(r0-r1),
                    touched_faces=int(touched.sum()),unchanged_faces=int((~touched).sum()),
                    untouched_fraction_of_remaining_squared_error=float(ss1[~touched].sum()/ss1.sum()),
                    after_area_U2=float(ar.sum()),affected_area_U2=float(ar[touched].sum()),
                    ideal_lower_bound_if_untouched_faces_fixed_U=float(np.sqrt(ss1[~touched].sum()/ar.sum())),
                    peak_remaining_inward_U=float(max(0,-d1[tris].min())),peak_outward_U=float(max(0,d1[tris].max())))
    strict,allfaces=measure(allids[allids!=curface]),measure(allids)
    coeff=np.asarray(domain["center"]["barycentric"])
    c0,c1=(-float(coeff @ d[f[curface]]) for d in (d0,d1))
    assert moved.sum()==6 and not (moved & (~licensed|normal)).any()
    assert 0<strict["gain_U"]<.00070 and 0<allfaces["gain_U"]<.00070
    assert abs(strict["gain_U"]-.000629038)<5.e-8
    # Count each original edge once; report the change of its unsigned normal angle.
    faces0=original[f]; faces1=repaired[f]
    def normals(pts):
        n=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
        return n/np.linalg.norm(n,axis=1)[:,None]
    n0,n1=map(normals,(faces0,faces1))
    active=moved[f].any(1)
    edges={}
    for i,vs in enumerate(f):
        for a,b in zip(vs,np.roll(vs,1)):
            edges.setdefault(tuple(sorted((int(a),int(b)))),[]).append(i)
    pairs=np.asarray([v for v in edges.values() if len(v)==2 and active[v].any()])
    def angle(n):
        a,b=n[pairs[:,0]],n[pairs[:,1]]
        return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),(a*b).sum(1)))
    fold=angle(n1)-angle(n0)
    lines={}
    pos=0
    for name,row in domain["lines"].items():
        idx=row["indices"];step=np.diff(uvgrid["uv"][idx,row["axis_uv"]])
        baseline_ids=uvgrid["source_ids"][idx]
        summary=[];profile=[]
        for shift in shifts:
            mats=[s[t]["samples"][pos:pos+len(idx)] for t in ("damaged","LeeB","reference")]
            pos+=len(idx)
            ids=np.stack([z[:,1] for z in mats])
            good=(ids[0]>=0)&(ids==ids[0]).all(axis=0)
            if not any(shift):
                good &= ids[0]==baseline_ids
                axis=row["axis_uv"]
                s0=domain["center"]["uv"][axis]
                for n,index in enumerate(idx):
                    profile.append({"station_offset_U":float(uvgrid["uv"][index,axis]-s0),
                                    "before_inward_U":float((mats[2][n,0]-mats[0][n,0])/scale) if good[n] else None,
                                    "after_inward_U":float((mats[2][n,0]-mats[1][n,0])/scale) if good[n] else None})
            diffs=np.diff(np.stack([m[:,0] for m in mats])/scale,axis=1)/step
            ok=good[1:]&good[:-1]
            assert ok.any()
            v0,v1=np.sqrt(np.mean((diffs[:2,ok]-diffs[2,ok])**2,axis=1))
            summary.append(dict(shift=list(shift),n=int(good.sum()),before=float(v0),after=float(v1),gain=float(v0-v1)))
        lines[name]=dict(variants=summary,nominal_station_profile=profile,minimum_gain=min(a["gain"] for a in summary),
                         maximum_gain=max(a["gain"] for a in summary),repeat_bound=2*.00035/.0125)
        assert 0 < lines[name]["minimum_gain"] <= lines[name]["maximum_gain"] < .056
    return dict(vertices=len(original),triangles=len(f),licensed=int(licensed.sum()),changed=int(moved.sum()),
        known_normal_moved=int((moved&normal).sum()),outside_moved=int((moved&~licensed).sum()),
        same_actual_AB_coordinates_off_and_normals=True,total_mm=float(mm.sum()),peak_mm=float(mm.max()),
        same_relight_geometry_and_normals=True,before_center_U=c0,after_center_U=c1,center_improvement_U=c0-c1,
        frozen_strict=strict,including_center=allfaces,adjacent_edge_pairs=len(pairs),
        maximum_new_dihedral_deg=float(fold.max()),new_over_8_deg=int((fold>8).sum()),lines=lines)


def run():
    domain=FROZEN["lee"]
    grid=np.load(DS["damaged"]["arrays"]["path"],allow_pickle=False)
    shifts=domain["nominal_registration_perturbations_U"]
    uv=np.concatenate([grid["uv"][line["indices"]]+shift for line in domain["lines"].values() for shift in shifts])
    root=lambda ver:R/"engineering"/ver/"same_side"
    def saved(path):
        p,=path.glob("delivery/*.blend")
        return p
    inp={"LeeB":saved(root("b_native")),"LeeA":saved(root("a_native")),
         "reference":DS["archived_shape"]["scene"]["path"],"damaged":DS["damaged"]["scene"]["path"],
         "light":DS["other_light"]["scene"]["path"],"ArtecA":saved(R/"engineering/calibration_002/A_main"),
         "ArtecB":saved(R/"engineering/calibration_003/B_main"),"Artecprior":FROZEN["artec"]["real_saved_prior"]["path"]}
    roles=lambda ver:J(root(ver)/"SAME_DRAFT_NEUTRAL_ORIGINALS.json")["value"]
    ordinary=roles("b_native");a=roles("a_native")
    imgs={x["role"]:x for x in ordinary["images"]}
    assert imgs["closeup_preview"]["camera"]==imgs["closeup_before"]["camera"]
    orig={row["role"]:row for row in ordinary["reviewed_draft"]["pictures"]}
    origA={row["role"]:row for row in a["reviewed_draft"]["pictures"]}
    for key in orig:
        assert H(Path(orig[key]["path"]).read_bytes())==H(Path(origA[key]["path"]).read_bytes())==orig[key]["sha256"]
    with TemporaryDirectory(prefix="m6_092_review_") as tmp:
        t=Path(tmp); job=dict(registration=J(DS["damaged"]["registration"]["path"]),uv=uv.tolist(),
                               closeup=imgs["closeup_before"]["camera"])
        (t/"job.json").write_text(json.dumps(job),encoding="utf-8")
        proofs={}
        for tag,file in inp.items():
            file=Path(file)
            raw=H(file.read_bytes())
            cmd=[str(BLENDER),"-b","--factory-startup","--disable-autoexec",str(file),"--python-exit-code","13","-P",str(HERE/"native_read.py"),"--",str(t),tag]
            proc=subprocess.run(cmd,capture_output=True,timeout=180)
            if proc.returncode:
                raise RuntimeError(f"{tag} {proc.returncode} "+(proc.stdout+proc.stderr).decode("utf-8","replace")[-2600:])
            assert H(file.read_bytes())==raw
            proofs[tag]={"path":file.as_posix(),"sha256":raw,"cold_read":True}
        mats={}
        for tag in inp:
            with np.load(t/(tag+".npz"),allow_pickle=False) as f: mats[tag]={k:f[k] for k in f.files}
        lee=lee_score(mats,grid,domain,shifts)
        # Independent fresh equality to the already area-integrated 091 model output (including off state).
        for k in ("xyz","off","faces","normals","key_names"):
            assert np.array_equal(mats["ArtecA"][k],mats["ArtecB"][k]) and np.array_equal(mats["ArtecA"][k],mats["Artecprior"][k])
        vert=mats["ArtecB"]["xyz"];off=mats["ArtecB"]["off"]; faces=mats["ArtecB"]["faces"]
        active=(vert!=off).any(1)
        assert active.sum()==64 and not active[faces[FROZEN["artec"]["components"]["far"]]].any()
        optics={v:picture_metrics(orig[v+"_before"]["path"],orig[v+"_preview"]["path"]) for v in ("closeup","portrait")}
        optics["independent_neutral"]=picture_metrics(t/"before.png",t/"after.png")
        VIS.mkdir(exist_ok=True,parents=True)
        # Persist just the two user-viewable images. No experiment .blend or source is modified.
        for n in ("before.png","after.png"):
            p=VIS/n
            if p.exists():
                assert picture_metrics(p,t/n)["max_channel"]==0
            else:
                p.write_bytes((t/n).read_bytes())
            optics["independent_neutral"][n]=p.as_posix()
        geo=J(HERE.parent/"m6_continuous_stroke_midpoint_091_review/RESULT.json")["native"]["model"]
        return dict(cold_sources=proofs,lee=lee,optics=optics,
                    artec={"all_three_cold_arrays_equal":True,"changed":int(active.sum()),
                           "gain_mm_carried_from_exact_091_geometry":geo["gain_mm"],"far_changes":0})
