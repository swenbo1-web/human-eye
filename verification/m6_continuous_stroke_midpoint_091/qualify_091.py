"""Freeze public inputs and check a single extra fold evaluation against real 090 saved meshes."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile

import numpy as np

from select_holdout import HERE, previous, pick

R=previous.R
J=previous.J
G=previous.geom
BASE=previous.B


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def main(check):
    source_path=HERE/"HOLDOUT.json"
    assert digest(source_path)=="56aaeb3b55383d124565c98c2835a2f87366bbf520e6c566d67fd0ac1ae89eed"
    assert J(source_path)==pick()
    hold=J(source_path)
    old=J(HERE.parent/"m6_subdivided_skin_vertex_visibility_090_review/RESULT.json")
    assert old["custody"]["source_commit"]==previous.IMPL
    gallery=J(R/"fixture/dev/GALLERY.json")["cases"]["artec"]["sources"]
    holdout={role:{"pin":row["asset"],"triangle":row["native_triangle"],"vertices":row["native_vertices"],
                  "barycentric":row["barycentric"],"world_m":row["world_m"],
                  "views":{v:gallery[role]["views"][v]["world_camera"] for v in ("front","oblique")}}
             for role,row in hold["endpoints"].items()}
    d=previous.app.direct_calls(R/"consumer/formal_001/s01")
    chosen=next(row["body"]["selection"] for row in d if row["op"]=="prepare_reference_trial")
    assert chosen["target"]["triangle"]==73362 and chosen["reference"]["triangle"]==200228 and chosen["strength"]=="moderate"
    arms={}
    spectra={}
    for role,tag in (("known_model","holdout_model"),("fallback_control","holdout_engineering")):
        n=old["native"]["new_cold_files"][tag]
        f=Path(n["opened_blend"])
        if tag=="holdout_model":
            field=R/"scoring/formal_native_090/NATIVE.npz"
            preview=next(row["body"] for row in d if row["op"]=="preview")
        else:
            lane=R/"engineering/s01/B_holdout"
            field=lane/"ACTUAL_NATIVE_PAIR.npz"
            _,preview,_=previous.Wires(lane).get("ORDINARY_MEDIUM_PREVIEW")
        attempts=preview["surface_estimate"]["continuous_stroke"]["attempts"]
        assert attempts[-1]["status"]=="pass" and attempts[-2]["status"]=="fail" and attempts[-2]["new_fold_edges"]>0
        lo,hi=attempts[-1]["scale"],attempts[-2]["scale"]
        mid=(lo+hi)/2
        arms[role]={"pin":{"path":str(f),"sha256":n["sha256"],"bytes":f.stat().st_size},"arrays":str(field),
                    "stored_scale":lo,"scales":[lo,mid,hi],"midpoint":mid}
        spectra[role]={str(a["scale"]):a["max_increase_deg"] for a in attempts}
    healthy,orig_faces,_=previous.prev.native(J(previous.prev.p.GALLERY)["cases"]["artec"]["sources"]["historical"])
    healthy*=1000.
    axis=np.array([0.,0.,1.])
    with tempfile.TemporaryDirectory(prefix="m6-091-preflight-") as td:
        tmp=Path(td); pkg=tmp/"baseline"; pkg.mkdir()
        (pkg/"__init__.py").write_bytes(b"")
        source_hashes={}
        for name in ("local_refine_continuous.py","local_refine_expression_fit.py"):
            data=previous.prev.git("show",BASE+":human_eye_plugin/"+name)
            source_hashes[name]=hashlib.sha256(data).hexdigest()
            (pkg/name).write_bytes(data)
        job=tmp/"job.json"; out=tmp/"out.json"
        job.write_text(json.dumps({"out":str(out),"source_parent":str(tmp),"known_drafts":arms,"holdout":holdout}),encoding="utf-8")
        cmd=[str(previous.BLENDER),"-b","--factory-startup","--disable-autoexec","-t","1",
             "--python-exit-code","21","-P",str(HERE/"native_preflight.py"),"--",str(job)]
        p=subprocess.run(cmd,cwd=tmp,capture_output=True,timeout=90)
        assert p.returncode==0,(p.stdout+p.stderr)[-2600:]
        native=J(out)
        scores={}
        for role,info in arms.items():
            before,t,f=previous.npz(info["arrays"],"zero_mm","world_mm","faces")
            assert np.array_equal(f,orig_faces)
            mid=np.load(tmp/(role+"-mid.npy"),allow_pickle=False)
            sc=G.score_engineering(before,healthy,mid,f,axis)
            g=G.fold_changes(before,mid,f)
            rows=native["reconstructed_fields"][role]
            assert len(rows)==3 and rows[0]["accepted_by_existing_fold_test"] and not rows[2]["accepted_by_existing_fold_test"]
            assert max(abs(rows[i]["max_added_fold_deg"]-spectra[role][str(rows[i]["scale"])]) for i in (0,2))<.003
            assert abs(g["max_increase_deg"]-rows[1]["max_added_fold_deg"])<1e-6
            assert g["increased_by_over_8_deg"]==rows[1]["edges_over_8_deg"] and not (mid-before)[:,:2].any()
            scores[role]={"stored_input":info["pin"],"old_accepted":info["stored_scale"],"midpoint":info["midpoint"],
                          "midpoint_area_rms_gain_mm":sc["before"]["rms_mm"]-sc["after"]["rms_mm"],
                          "midpoint_independent_geometry":g,"native_motion_sites":sc["moved"],"known_normal_moved":sc["normal_moves"],
                          "outside_moved":sc["outside_moves"],"three_native_rounded_fold_tests":rows}
        assert scores["known_model"]["three_native_rounded_fold_tests"][1]["accepted_by_existing_fold_test"]
        assert scores["known_model"]["midpoint_area_rms_gain_mm"]>.021
    initial={}
    root=Path("D:/HumanEye/runs/M6-PLUGIN-CONTINUOUS-SURFACE-STROKE-074/ordinary_geometry/live_004/smile")
    for role in ("continuous_total","continuous_peak"):
        source=root/role/"ACTUAL_TRIAL.json"
        rec=J(source)
        attempts=rec["value"]["surface_estimate"]["continuous_stroke"]["attempts"]
        assert not rec["is_error"] and len(attempts)==1 and attempts[0]["scale"]==1 and attempts[0]["status"]=="pass"
        initial[role]={"archived_ordinary_receipt":source.as_posix(),"sha256":digest(source),"old_first_scale":1.,
                       "old_max_added_fold_deg":attempts[0]["max_increase_deg"]}
    result={"baseline_product":BASE,"fixed_implementation":previous.IMPL,"source_hashes":source_hashes,
            "holdout_lock_commit":"d013aa8485c7761c48bf6799fad32b32870cdd8a","holdout_sha256":digest(source_path),
            "holdout_native_two_view_checks":native["frozen_holdout_rays"],"opened_blender_version":native["read_only_blender"],
            "known_model_origin":{"current":chosen["target"],"historical":chosen["reference"]},
            "known_pair_numerical_preflight":scores,"separate_source_full_strength_controls_074":initial,
            "scope":"Read-only on stored native keys. Midpoint coordinates are reconstructions in Blender local float32, not output of an authorized new trial. No 091 candidate or private score for the frozen second point; no preview, save, extra model, or formal result."}
    raw=(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n").encode("utf-8")
    dest=HERE/"CASEBOOK.json"
    if check: assert dest.read_bytes()==raw
    else: dest.write_bytes(raw)
    print("PASS",digest(dest))
    for k,s in scores.items():
        print(k,"midpoint",s["midpoint"],"max angle",s["midpoint_independent_geometry"]["max_increase_deg"],
              "offline gain",s["midpoint_area_rms_gain_mm"],"fold accepts",s["three_native_rounded_fold_tests"][1]["accepted_by_existing_fold_test"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    main(parser.parse_args().check)
