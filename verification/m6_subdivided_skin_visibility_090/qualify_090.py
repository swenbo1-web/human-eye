"""Planning qualification on existing private inputs. Does not install a plug-in or write a draft."""
import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import numpy as np

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parent/"m6_local_surface_correspondence_089_review"))
import audit_089 as prior


def independent_rays(source, report, config):
    world, faces, slots=prior.native(source)
    v=report["native_vertex"]
    point=world[v]
    allowed=set(np.flatnonzero((faces==v).any(axis=1)).tolist())
    assert all(slots[row] in source["skin_material_slots"] for row in allowed)
    cameras=config["observation"]["cameras"]
    ray=prior.p.Surf.first.__globals__["RAY"]
    samples={}
    for role,raw_cam in cameras.items():
        assert source["views"][role]["crop"] is None and raw_cam["full_resolution"]==source["views"][role]["full_resolution"]
        cam={**raw_cam,"crop":None}
        s=prior.p.Surf(world,faces,cam)
        px=prior.p.project(point,cam)[0]
        rows=np.flatnonzero((s.low<=px+1e-8).all(axis=1)&(s.high>=px-1e-8).all(axis=1))
        xyz=world[faces[rows]].reshape(-1,3)
        tri=np.arange(len(xyz)).reshape(-1,3)
        normals=[np.cross(t[1]-t[0],t[2]-t[0]) for t in world[faces[list(allowed)]]]
        min_normal=min(float(x@s.camera_direction/np.linalg.norm(x)) for x in normals)
        clean=ray(xyz,tri,cam,px)
        assert clean and set(rows[i] for _,i,_ in clean)==allowed and min_normal>.15
        # The same spatial triangle could belong to a second, disconnected surface in the same mesh and material.
        # The duplicate has distinct source indices even though the coordinates and first depth coincide.
        duplicate=xyz[tri[clean[0][1]]]
        joined=np.vstack((xyz,duplicate))
        many=ray(joined,np.arange(len(joined)).reshape(-1,3),cam,px)
        assert any(i==len(rows) for _,i,_ in many) and any(i<len(rows) for _,i,_ in many)
        samples[role]=dict(unique_legal_incident_triangles_at_first_depth=len(allowed),all_actual_first_hits_incident=True,
                           minimum_incident_facing_cosine=min_normal,foreign_coincident_first_triangles_added=1,
                           combined_first_depth_triangles=len(many))
    return samples


def geometry_prospect():
    # Apply a previously measured field to homologous current vertices only for an offline magnitude check.
    leaf=prior.R/"engineering/r02/B_retessellated"
    c,f=prior.readxyz(leaf,"BEFORE")
    real,_=prior.readxyz(leaf,"PREVIEW")
    old_leaf=prior.p.R88/"engineering/b03/B_artec"
    old,of=prior.readxyz(old_leaf,"BEFORE")
    ot,tf=prior.readxyz(old_leaf,"PREVIEW")
    assert np.array_equal(f,of) and np.array_equal(f,tf)
    d=ot-old
    null=(real==c).all(axis=1)
    assert np.flatnonzero(null & (d!=0).any(axis=1)).tolist()==[36316]
    h,hf,_=prior.native(prior.J(prior.p.GALLERY)["cases"]["artec"]["sources"]["historical"])
    assert np.array_equal(hf,f)
    out={}
    for label,offset in (("actual_089",real-c),("recorded_088_field_on_089_geometry",d),
                         ("same_field_but_old_missing_corner_fixed",np.where(null[:,None],0.,d))):
        score=prior.G.score_engineering(c,h*1000,c+offset,f,np.array([0.,0.,1.]))
        fold=prior.G.fold_changes(c,c+offset,f)
        out[label]=dict(checked_faces=score["unmarked_faces"],changed=score["moved"],rms_before_mm=score["before"]["rms_mm"],
                        rms_after_mm=score["after"]["rms_mm"],total_mm=score["total_mm"],max_fold_added_deg=fold["max_increase_deg"],
                        edges_over_eight_deg=fold["increased_by_over_8_deg"])
    return out


def main(check):
    head=prior.B
    assert prior.git("rev-parse",prior.IMPL+"^").decode().strip()==head
    folder=prior.R/"engineering/r02/B_retessellated"
    sources=prior.J(prior.verify(prior.PAIRS["retessellated"]["gallery"]))["cases"]["artec"]["sources"]
    ordered=[sources[k] for k in ("current","historical")]
    cfg=prior.J(folder/"ARMED_EFFECTIVE.json")["local_refine"]["expression_repair"]
    card=prior.J(prior.R/"product_089_ready/PRODUCT.json")["product"]
    assert card["commit"]==head
    specs=card["identity"]["source_files"]
    archive=prior.git("archive","--format=zip",head,"--",*[s["path"] for s in specs])
    for s in ordered:
        prior.verify(s["source"])
        prior.verify(s["native"])
    with tempfile.TemporaryDirectory(prefix="m6-plan090-") as tmp:
        t=Path(tmp)
        with ZipFile(BytesIO(archive)) as zipf:
            for s in specs:
                b=zipf.read(s["path"])
                assert prior.sha(b)==s["sha256"]
                path=(t/"product"/s["path"]).resolve()
                assert path.is_relative_to((t/"product").resolve())
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(b)
        job={"fixed_source":str(t/"product"),"config":cfg,"sources":ordered,"diagnostic_corner":36316,"output":str(t/"out.json")}
        (t/"job.json").write_text(json.dumps(job),encoding="utf-8")
        env=dict(os.environ,BLENDER_USER_CONFIG=str(t/"user"),TEMP=str(t),TMP=str(t),PYTHONDONTWRITEBYTECODE="1")
        run=subprocess.run(["D:/Tools/blender5.2/blender.exe","--background","--factory-startup","--disable-autoexec",
                            "--python-exit-code","1","--python",str(HERE/"native_probe.py"),"--",str(t/"job.json")],
                           cwd=t,env=env,timeout=100,capture_output=True)
        if run.returncode:
            raise RuntimeError((run.stdout+run.stderr)[-2900:].decode("utf-8","replace"))
        native=prior.J(t/"out.json")
    for s in ordered:
        prior.verify(s["source"])
    data={"reviewed_implementation":prior.IMPL,"ordinary_baseline_product":head,
          "sources":{k:{"blend":s["source"],"native":s["native"]} for k,s in sources.items()},
          "blender_read_only_and_disposable_foreground":native,
          "independent_first_layer_and_exact_coincident_control":{
              k:independent_rays(s,native["actual_surfaces"][k],cfg) for k,s in sources.items()},
          "archived_fields_on_same_geometry":geometry_prospect(),
          "scope":"Planning only. Current and donor endpoint visibility, interior witnesses and offline field comparisons. No new candidate trial, save, model, or production call."}
    raw=(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")
    f=HERE/"CASEBOOK.json"
    if check:
        assert f.read_bytes()==raw
    else:
        f.write_bytes(raw)
    print("090 planning qualification",prior.sha(raw))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--check",action="store_true")
    main(ap.parse_args().check)
