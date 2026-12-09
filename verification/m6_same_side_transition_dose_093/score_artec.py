"""Cold Artec compatibility control for 093. Defaults to the real saved 092 control."""
from argparse import ArgumentParser
import os
from pathlib import Path
import json
import subprocess
import tempfile
import time

import numpy as np
from freeze import HERE, RUN, checked, digest, J as load_json


def run(path=None):
    base=load_json(HERE/"BASELINE.json")
    ds=RUN/"scoring/INDEPENDENT_DOMAIN.json"
    assert digest(ds)==base["verified_092_inputs"]["scoring/INDEPENDENT_DOMAIN.json"]
    domain=load_json(ds)["artec"]
    gallery=Path("D:/HumanEye/runs/M6-PLUGIN-MODEL-GUIDED-REFERENCE-077/gallery/GALLERY.json")
    assert digest(gallery)=="4723f399d8e144b2b636a3a10c3589939fddc288c7b5d240f5b152d8af69df4b"
    mate=load_json(gallery)["cases"]["artec"]["sources"]
    r91=Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-STROKE-MIDPOINT-091")
    i91=r91/"RAW_INVENTORY.json"
    assert digest(i91)=="c2e5ce9a00a6557398e473254ecb6d8c48f0bcb03ae9a6ad27d9204779e0f32d"
    item,=[r for r in load_json(i91)["files"] if r["relative"].replace(chr(92),"/")=="fixture/main/GALLERY.json"]
    held=load_json(checked(item))["cases"]["artec"]["sources"]["current"]
    assert held["source"]["sha256"]==domain["material_pair"]["current"]["source"]["sha256"]
    prior=path is None
    if prior:
        path,=(RUN/"engineering/calibration_003/B_main/delivery").glob("*.blend")
        inv=RUN/"RAW_INVENTORY.json";assert digest(inv)==base["prior_inventory_sha256"]
        entry,=[r for r in load_json(inv)["files"] if r["relative"].replace(chr(92),"/")==path.relative_to(RUN).as_posix()]
        checked(entry)
    saved=digest(path)
    native=HERE.parent/"m6_restoration_reference_choice_092_review/native_read.py"
    with tempfile.TemporaryDirectory(prefix="m6-093-artec-") as tmp:
        work=Path(tmp);(work/"job.json").write_text("{}",encoding="utf-8")
        start=time.monotonic()
        args=[os.environ.get("M6_REVIEW_BLENDER","D:/Tools/blender5.2/blender.exe"),"-b","--factory-startup","--disable-autoexec",
              str(path),"--python-exit-code","13","-P",str(native),"--",str(work),"Artecprior"]
        with subprocess.Popen(args, stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as p:
            try: out,_=p.communicate(timeout=120)
            except subprocess.TimeoutExpired:
                p.kill();p.communicate();raise
            assert p.returncode==0,out.decode(errors="replace")[-1000:]
        secs=round(time.monotonic()-start,4)
        assert digest(path)==saved
        with np.load(work/"Artecprior.npz",allow_pickle=False) as z:
            c,o,f=z["xyz"],z["off"],z["faces"]
            keys=z["key_names"].tolist()
        with np.load(checked(mate["historical"]["native"]),allow_pickle=False) as z:
            h=z["world"].astype(float);assert np.array_equal(f,z["triangles"])
        with np.load(checked(held["native"]),allow_pickle=False) as z:
            assert np.array_equal(f,z["triangles"]) and np.array_equal(o,z["world"])
        with np.load(checked(domain["native_arrays_prior"]),allow_pickle=False) as z:
            same=np.array_equal(c*1000,z["world_mm"]) and np.array_equal(o*1000,z["zero_mm"]) and np.array_equal(f,z["faces"])
        assert len(c)==150002 and len(f)==300000
        regions=dict(all=domain["frozen_face_ids"],**domain["components"])
        assert set(regions["near"]).isdisjoint(regions["far"]) and set(regions["all"])==set(regions["near"])|set(regions["far"])
        def measure(ids):
            tri=f[ids];vh=h[tri]
            area=np.linalg.norm(np.cross(vh[:,1]-vh[:,0],vh[:,2]-vh[:,0]),axis=1)/2
            def rms(v):
                r=(v[:,2]-h[:,2])[tri]*1000
                return float(np.sqrt(np.average((r.sum(axis=1)**2+(r*r).sum(axis=1))/12.,weights=area)))
            return dict(faces=len(tri),before=rms(o),after=rms(c),gain_mm=rms(o)-rms(c),any_motion=bool(np.any(c[tri]!=o[tri])))
        parts={k:measure(v) for k,v in regions.items()}
        motion=np.linalg.norm(c-o,axis=1)*1000
        if prior:
            assert same and int(np.count_nonzero(motion))==64
            assert abs(parts["all"]["gain_mm"]-base["artec_control"]["gain_mm"])<1e-9
            assert not parts["far"]["any_motion"]
        return dict(phase="control_rehearsal_on_092" if prior else "independent_candidate_readback",
                    pid=p.pid,seconds=secs,exit=p.returncode,path=str(path),sha256=saved,keys=keys,moved=int(np.count_nonzero(motion)),
                    total_mm=float(motion.sum()),peak_mm=float(motion.max()),exact_prior_coordinates_and_topology=same,
                    original_areas_and_axial_rms=parts)


if __name__=="__main__":
    parser=ArgumentParser();parser.add_argument("--draft",type=Path)
    print(json.dumps(run(parser.parse_args().draft),ensure_ascii=False,allow_nan=False,indent=2))
