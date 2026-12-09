"""Independent shape and transition measurements. Contacts and delivery require separate evidence."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import numpy as np


HERE = Path(__file__).resolve().parent
RUN = Path("D:/HumanEye/runs/M6-PLUGIN-RESTORATION-REFERENCE-CHOICE-092")
BLENDER = Path(os.environ.get("M6_REVIEW_BLENDER","D:/Tools/blender5.2/blender.exe"))
J = lambda p: json.loads(Path(p).read_bytes())
H = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def line_values(tables, grid, domain):
    start=0
    out={}
    for label, line in domain["lines"].items():
        idx=line["indices"]
        dx=np.diff(grid["uv"][idx,line["axis_uv"]])
        assert np.all(dx>0)
        variants=[]
        for shift in domain["nominal_registration_perturbations_U"]:
            block=slice(start,start+len(idx)); start+=len(idx)
            sites=np.array([a[block,1] for a in tables])
            common=(sites[0]>=0) & (sites==sites[0]).all(axis=0)
            if not any(shift):
                common &= (sites[0]==grid["source_ids"][idx])
            valid=common[1:] & common[:-1]
            delta=None
            if np.all(valid):
                source,trial,hist=[a[block,0] for a in tables]
                err=lambda x: float(np.sqrt(np.mean((np.diff(x-hist)/domain["scene_units_per_U"]/dx)**2)))
                delta=err(source)-err(trial)
            variants.append(dict(offset_U=shift,known_stations=int(common.sum()),stations=len(idx),slope_gain=delta))
        gains=[v["slope_gain"] for v in variants]
        complete=all(x is not None for x in gains)
        out[label]=dict(variants=variants,all_complete=complete,min_slope_gain=min(gains) if complete else None,
                        max_slope_gain=max(gains) if complete else None)
    assert all(len(t)==start for t in tables)
    return out


def geometry(data, grid, domain, permit, base):
    cur,ref,draft=data["source"],data["history"],data["trial"]
    v,h,c=cur["xyz"],ref["xyz"],draft["xyz"]
    f=cur["faces"]
    assert np.array_equal(f,ref["faces"]) and np.array_equal(f,draft["faces"])
    for k in ("material_names","material_index","frame"):
        assert np.array_equal(cur[k],ref[k]) and np.array_equal(cur[k],draft[k]), k
    assert np.array_equal(v,draft["off"]) and np.array_equal(cur["normals"],draft["off_normals"])
    unit=domain["scene_units_per_U"]
    unchanged_xy=np.array_equal(v[:,:2],c[:,:2])
    assert np.array_equal(v[:,:2],h[:,:2])
    old=(v[:,2]-h[:,2])/unit
    new=(c[:,2]-h[:,2])/unit
    ids=np.asarray(domain["native_domain_face_ids"])
    assert np.array_equal(np.unique(grid["source_ids"][grid["valid"] & grid["target"]]),ids)
    center=domain["center"]
    tri=f[ids[ids!=center["triangle"]]]
    hp=h[tri]
    area=.5*np.linalg.norm(np.cross(hp[:,1]-hp[:,0],hp[:,2]-hp[:,0]),axis=1)
    def rms(res):
        x=res[tri]
        # Integral of the square of the barycentric-linear depth field.
        return float(np.sqrt(np.average(((x.sum(axis=1))**2+(x*x).sum(axis=1))/12.,weights=area)))
    total0,total1=rms(old),rms(new)
    cen=lambda r: float(np.asarray(center["barycentric"]) @ r[f[center["triangle"]]])
    motion=np.linalg.norm(c-v,axis=1)*1000.
    eligible=np.isin(np.arange(len(v)),permit["licensed"])
    normal=np.abs(old)<=domain["repeat_U"]
    face_normal=lambda q: np.cross(q[f[:,1]]-q[f[:,0]],q[f[:,2]]-q[f[:,0]])
    n0,n1=face_normal(v),face_normal(c)
    size0,size1=np.linalg.norm(n0,axis=1),np.linalg.norm(n1,axis=1)
    active=(motion[f]!=0).any(axis=1)
    edge=np.sort(np.concatenate((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]])),axis=1)
    owners=np.tile(np.arange(len(f)),3)
    _,group,count=np.unique(edge,axis=0,return_inverse=True,return_counts=True)
    order=np.argsort(group,kind="stable")
    start=np.cumsum(count)-count
    pos=start[count==2]; left,right=owners[order[pos]],owners[order[pos+1]]
    relevant=active[left]|active[right]; left,right=left[relevant],right[relevant]
    def dihedral(n):
        a,b=n[left],n[right]
        return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),np.einsum("ij,ij->i",a,b)))
    change=dihedral(n1)-dihedral(n0)
    outside=int(np.count_nonzero(motion[~eligible]))
    normal_moved=int(np.count_nonzero(motion[normal & eligible]))
    fixed_corners=(motion[f.reshape(-1)]==0)
    changed_corner=np.any(cur["normals"]!=draft["normals"],axis=1)
    lines=line_values([a["samples"] for a in (cur,draft,ref)],grid,domain)
    pg=lines["line_p"]["min_slope_gain"]
    olddose=base["lee_cold_baseline"]
    bound=base["evaluation"]["parallel_slope_gain_strict"]
    olds=olddose["peak_scene_mm"]
    checks=dict(shape_domain=total0-total1>domain["strict_gain_U"],center=abs(cen(new))<abs(cen(old)),
                transition=pg is not None and pg>bound,
                other_directions=all(lines[k]["all_complete"] and lines[k]["min_slope_gain"]>=-bound for k in ("line_h","line_v")),
                outside_fixed=outside==0,normal_fixed=normal_moved==0,axis_and_direction=unchanged_xy and bool(np.all(c[:,2]>=v[:,2])),
                no_new_overlimit_folds=not bool(np.any(change>8.0)),no_face_flips=not bool(np.any((n0[active]*n1[active]).sum(axis=1)<=0.)),
                no_current_degenerate_faces=bool(np.all((size0[active]>0.) & (size1[active]>0.))),
                matched_total=abs(float(motion.sum())-olddose["total_scene_mm"])<=olddose["same_total_roundoff_mm"],
                peak_in_declared_ceiling=float(motion.max())<=permit["peak_mm"]+olddose["same_peak_roundoff_mm"])
    return dict(unmarked_faces=len(tri),before_RMS_U=total0,after_RMS_U=total1,area_gain_U=total0-total1,
                before_signed_center_U=cen(old),after_signed_center_U=cen(new),lines=lines,fold_max_deg=float(np.max(change)) if len(change) else 0.,
                fixed_corners_with_changed_normals=int(np.count_nonzero(fixed_corners & changed_corner)),
                vertices=len(v),triangles=len(f),moving=int(np.count_nonzero(motion)),
                normal_in_permit=int(np.count_nonzero(eligible & normal)),normal_moved=normal_moved,outside_moved=outside,
                total_scene_mm=float(motion.sum()),peak_scene_mm=float(motion.max()),
                matched_old_peak=bool(abs(float(motion.max())-olds)<=olddose["same_peak_roundoff_mm"]),checks=checks,
                passed_measured_subset=all(checks.values()),key_names=draft["key_names"].tolist(),key_values=draft["key_values"].tolist())


def run(draft_path=None):
    base=J(HERE/"BASELINE.json")
    def locked(rel):
        p=RUN/rel; assert H(p)==base["verified_092_inputs"][rel],rel
        return J(p)
    dom=locked("scoring/INDEPENDENT_DOMAIN.json")["lee"]
    permit=locked("engineering_inputs/LEE_READY.json")["public_permit"]
    rehearsal=draft_path is None
    sources=dict(source=Path(dom["source"]["scene"]["path"]),history=Path(dom["known_history"]["scene"]["path"]))
    sources["trial"]=Path(draft_path) if draft_path else Path(locked("scoring/LEE_ACTUAL_ARMS_092.json")["B"]["media"]["actual_file"]["path"])
    assert sources["trial"].suffix.lower()==".blend"
    if rehearsal: assert H(sources["trial"])==base["lee_cold_baseline"]["saved_file_sha256"]
    for k,role in (("source","source"),("history","known_history")):
        assert H(sources[k])==dom[role]["scene"]["sha256"]
    spec=dom["source"]
    for k in ("arrays","registration"): assert H(spec[k]["path"])==spec[k]["sha256"]
    with np.load(spec["arrays"]["path"],allow_pickle=False) as g:
        grid={k:g[k] for k in ("uv","valid","target","source_ids")}
    points=np.concatenate([grid["uv"][x["indices"]]+shift for x in dom["lines"].values() for shift in dom["nominal_registration_perturbations_U"]])
    guard={}
    with tempfile.TemporaryDirectory(prefix="m6-093-cold-read-") as scratch:
        t=Path(scratch)
        helpers=HERE.parent/"m6_restoration_reference_choice_092_review/native_read.py"
        job=dict(reader_092=str(helpers),points=points.tolist(),registration=J(spec["registration"]["path"]))
        (t/"job.json").write_text(json.dumps(job),encoding="utf-8")
        data={}
        for tag,src in sources.items():
            sig=H(src); start=time.monotonic()
            args=[str(BLENDER),"-b","--factory-startup","--disable-autoexec",str(src),"--python-exit-code","13",
                  "-P",str(HERE/"native_read.py"),"--",str(t),tag]
            with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
                try: out,_=proc.communicate(timeout=120)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.communicate();raise
                if proc.returncode: raise RuntimeError(out.decode(errors="replace")[-1500:])
            assert H(src)==sig
            guard[tag]=dict(path=str(src),sha256=sig,PID=proc.pid,seconds=round(time.monotonic()-start,4),exit=proc.returncode)
            with np.load(t/(tag+".npz"),allow_pickle=False) as z:
                data[tag]={k:z[k] for k in z.files}
        geom=geometry(data,grid,dom,permit,base)
        if rehearsal:
            assert geom["moving"]==6 and geom["matched_old_peak"] and geom["checks"]["matched_total"]
            assert abs(geom["area_gain_U"]-.0006290381217238326)<1e-12
            assert not geom["checks"]["shape_domain"] and not geom["checks"]["transition"]
            assert abs(geom["fold_max_deg"]-6.9398816)<1e-5
            assert all(geom["lines"][k]["all_complete"] for k in dom["lines"])
            # Counterfactual checks of the scorer, never supplied to a solver.
            fault=[data[k]["samples"].copy() for k in ("source","trial","history")]
            fault[1][-3]=[float("nan"),-1]
            assert not line_values(fault,grid,dom)["line_p"]["all_complete"]
            table=data["source"]["samples"]
            assert line_values([table,table,data["history"]["samples"]],grid,dom)["line_p"]["min_slope_gain"]==0.
    return dict(phase="control_rehearsal_on_092" if rehearsal else "independent_candidate_readback",
                scope="Lee only. Session authorization, contact, images and delivery need separate audits.",cold_reads=guard,
                registered_observations_per_state=len(points),shape=geom,
                rehearsal_controls=["old_trial_rejected_on_area_and_transition","missing_site_unknown","self_difference_zero"] if rehearsal else [])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--draft",type=Path,help="newly saved candidate for independent scoring")
    args=parser.parse_args()
    print(json.dumps(run(args.draft),ensure_ascii=False,allow_nan=False,indent=2))
