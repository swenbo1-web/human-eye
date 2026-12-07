"""Read a truly model-kept file in fresh Blender and score its actual coordinates."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import numpy as np

from rays090 import ROOT, VERIFY, MATE_MM, RaySet, assert_that, checked, pin, read, save
from score_holdout089 import MaterialOracle
from trial090 import artec_data, boundary_angles, independent_vertex_visibility, integrated_fields


BLENDER=Path("D:/Tools/blender5.2/blender.exe")
SNAPSHOT=VERIFY/"m6_plugin_model_guided_reference_077"/"consumer/snapshot077.py"


def selected_point(audit,motion,oracle,original,current,faces,licensed,damaged,axis):
    probes=[row["reply"] for row in audit["ordinary_attempted_preview_protocol"] if row["operation"]=="prepare_reference_trial" and
            row["reply"].get("status")=="prepared" and row["reply"]["scope_ref"]==motion["scope_ref"]]
    if len(probes)!=1:
        return {"status":"no_unique_actual_chosen_same_material_preparation"}
    prepared=probes[0]
    actual={}
    for side,alias in (("current","target"),("historical","reference")):
        endpoint=prepared["selection"][alias]
        source=oracle.gallery[side]
        tri=endpoint["triangle"]
        see=source["views"][endpoint["view_role"]]
        weights=np.asarray(endpoint["barycentric"])
        geometry=RaySet.from_native(checked(source["native"]),source["units_m"])
        vector=weights@geometry.corners[tri]
        ray_proofs={view:geometry.verify(vector,[tri],source["skin_material_slots"],source["views"][view])
                    for view in ("front","oblique")}
        identity=(endpoint["source_sha256"]==source["source"]["sha256"] and endpoint["pose_frame"]==source["frame"] and
                  endpoint["image_ref"]==see["image_ref"] and np.linalg.norm(np.asarray(endpoint["world"])-vector)*1000<=MATE_MM and
                  all(v["status"]=="verified_first_linked_surface" for v in ray_proofs.values()))
        actual[side]={"source":source["source"],"address":endpoint,"independent_two_views":ray_proofs,
                      "expected_material_point_world_m":vector.tolist(),"native_first_endpoint_identity_pass":identity,
                      "original_parent":int(oracle.parent[tri]) if side=="historical" else tri}
    seen=actual["current"]["address"]
    target,old=actual["current"]["original_parent"],actual["historical"]["original_parent"]
    wt=np.asarray(seen["barycentric"])
    base=wt@(oracle.world["current"][faces[target]]*1000)
    safe_same_mate=wt@original[faces[target]]
    end=wt@current[faces[target]]
    gap0, gap1=base-safe_same_mate,end-safe_same_mate
    mate=np.asarray(actual["historical"]["expected_material_point_world_m"])*1000
    historical_error=float(np.linalg.norm(mate-safe_same_mate))
    return {"two_ordinary_native_endpoints":actual,"same_original_material_proven":target==old and historical_error<=MATE_MM and
            all(v["native_first_endpoint_identity_pass"] for v in actual.values()),"independent_current_parent":target,
            "original_selected_face_all_licensed":bool(licensed[faces[target]].all()),
            "selected_parent_damaged_corners":int(damaged[faces[target]].sum()),"independent_historical_mate_error_mm":historical_error,
            "explicit_model_strength":prepared["selection"]["strength"],
            "selected_point_signed_axial_offset_before_mm":float(gap0@axis),"selected_point_signed_axial_offset_after_mm":float(gap1@axis),
            "selected_point_tangential_residual_mm":float(np.linalg.norm(gap1-(gap1@axis)*axis)),
            "actual_local_selected_material_motion_mm":float(np.linalg.norm(end-base))}


def evaluate(audit_path,out):
    audit=read(audit_path)["slots"]["holdout"]
    candidates={row["actual_file"]["path"]:row for row in audit["actual_save_or_revert"] if row["actual_file"]}
    if not candidates:
        save(out,{"status":"no_model_kept_blender_file","ordinary_audit":pin(audit_path),
                  "actual_preview_statuses":[row["reply"].get("status") for row in audit["ordinary_attempted_preview_protocol"] if row["operation"]=="preview"]})
        return
    assert_that(len(candidates)==1,"More than one physically retained selection was issued")
    accepted,=candidates.values()
    chosen=checked(accepted["actual_file"])
    assert_that(chosen.is_relative_to(ROOT/"consumer/formal_001") and chosen.suffix==".blend","Model save not from the isolated actual trial")
    matching=[row["reply"] for row in audit["ordinary_attempted_preview_protocol"] if row["operation"]=="preview" and
              row["reply"].get("preview_ref")==accepted["selected_actual_preview_ref"] and row["reply"]["status"]=="previewed"]
    motion,=matching
    report=out.parent/"formal_native_090"
    report.mkdir()
    job=report/"JOB.json"
    save(job,{"source":accepted["actual_file"],"object":"Registered surface","layer":motion["layer"]})
    command=[str(BLENDER),"--background","--factory-startup","--disable-autoexec",str(chosen),
             "--python-exit-code","7","--python",str(SNAPSHOT),"--",str(job)]
    start=perf_counter_ns()
    with TemporaryDirectory(prefix="actual_090_model_cold_",dir=report) as temp:
        private=Path(temp).resolve(strict=True)
        assert_that(private.is_relative_to(report),"Cold read profile escaped the isolated result")
        env={**os.environ,**dict.fromkeys(("TEMP","TMP","BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS","BLENDER_USER_DATAFILES"),str(private))}
        with (report/"BLENDER.log").open("xb") as stream:
            child=subprocess.Popen(command,stdout=stream,stderr=subprocess.STDOUT,env=env,cwd=private,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                child.wait(90)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(10)
    save(report/"PROCESS.json",{"pid":child.pid,"exit_code":child.returncode,"owned_handle_waited":child.returncode is not None,
                                "wall_ns":perf_counter_ns()-start,"command":command})
    assert_that(child.returncode==0 and accepted["actual_file"]==pin(chosen),"Saved formal file cold validation failed")
    native=read(report/"REOPENED.json")
    local=report/"NATIVE.npz"
    assert_that(native["pid"]==child.pid and native["native_sha256"]==pin(local)["sha256"] and native["restored_equal"] is True,
                "Re-opened formal file does not permit exact shape key disable and restore")
    with np.load(local,allow_pickle=False) as joined:
        mesh,base,faces=joined["world_mm"],joined["zero_mm"],joined["faces"]
    oracle=MaterialOracle()
    old,settings,_,canonical,topology,licensed,damaged,hard,grain=artec_data()
    assert_that(np.array_equal(faces,topology) and np.array_equal(base,oracle.world["current"]*1000),
                "Actual selected file changed native topology or zero-strength input")
    delta=mesh-base
    moved=np.any(delta!=0.,axis=1)
    direction=np.asarray(settings["direction"])
    tolerance=old["metric"]["repeat_mm"]
    before,after=integrated_fields(base,mesh,canonical,faces,grain,direction,tolerance)
    protected={name:int(np.count_nonzero(mask&moved)) for name,mask in hard.items()}
    protected.update(unlicensed=int(np.count_nonzero(~licensed&moved)),normal=int(np.count_nonzero(~damaged&licensed&moved)))
    preview_key=accepted["selected_actual_preview_ref"]
    stage=[row for row in audit["actual_decision_tools"] if row["status"]=="reviewed" and
           row["actual_reply"].get("preview_ref")==preview_key and row["model_initiated"]]
    contacts=[row["actual_reply"]["checks"].get("contact_and_face_orientation") for row in stage]
    shape=independent_vertex_visibility(oracle,canonical,moved,faces,base)
    folds=boundary_angles(base,mesh,faces,moved,old["metric"]["fold_increase_max_deg"])
    chosen_place=selected_point(audit,motion,oracle,canonical,mesh,faces,licensed,damaged,direction)
    save(out,{"status":"actual_model_retained_file_cold_reopened","actual_saved_blender":pin(chosen),"actual_preview":preview_key,
              "edit_layer":motion["layer"],"actual_same_mate_origin_and_rollback":pin(report/"REOPENED.json"),
              "owned_actual_factory_process":pin(report/"PROCESS.json"),"native_arrays":pin(local),"model_selected_actual_same_material":chosen_place,
              "model_direction_independent_score":{"immutable_unmarked_face_count":int(grain.sum()),"before":before,"after":after,
                  "native_axial_gain_mm":before["axial_rms_mm"]-after["axial_rms_mm"],
                  "true_moved_vertices":int(moved.sum()),"protected_moves":protected,"ordinary_actual_contact":contacts,
                  "independent_two_endpoint_visibility":shape,"folds":folds}})


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--audit",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    v=cli.parse_args()
    evaluate(v.audit,v.out)
    print(json.dumps(pin(v.out)))
