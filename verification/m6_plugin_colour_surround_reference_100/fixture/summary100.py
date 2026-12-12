"""Summarize only completed 100 independent render, signed arithmetic and scoped decision checks."""
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
import ast
import sys

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from compare100 import REPO,FIXTURE
from freeze100 import save,pin,exact,read,ROOT


def examine_versions():
    proof=[]
    for replay in sorted(FIXTURE.glob("B_ARITHMETIC_REPLAY_*.json")):
        audit=read(replay)
        source=audit["product"]
        code=check_output(["git","show",source["product_commit"]+":"+source["source_path"]],cwd=REPO)
        assert sha256(code).hexdigest()==source["loaded_unmodified_sha256"]
        text=code.decode("utf8")
        section,=[node for node in ast.parse(text).body if getattr(node,"name",None)=="compare_arrays"]
        actual=ast.get_source_segment(text,section).encode()
        assert audit["regions_matched"]==36 and len(audit["single_rgb_controls"])==6
        proof.append({"calculation":pin(replay),"loaded_module":source,"classifier_sha256":sha256(actual).hexdigest(),
                      "cpu_and_io_wall_s":audit["wall_s"],"regions_checked":36,"individual_rgb_controls":6})
    assert len({r["classifier_sha256"] for r in proof})==1
    return proof


def examine_cold():
    results=[]
    for path in sorted(FIXTURE.glob("native_*_*/COLD_CHECK.json")):
        row=read(path)
        keeper=read(exact(row["actual_ordinary_result"]))
        product=read(exact(keeper["product"]))["product"]["commit"]
        native=read(exact(row["cold_geometry_and_pixel_proof"]))
        physical=native["physical_restoration"]
        assert not physical["proven_boundary_violation_count"]
        slots=physical["per_slot_actual_delivery"]
        assert all(native["source_native"]["exact_registered_native"]["native_rows"][k]==sha for k,sha in native["actual_native"]["native_rows"].items()
                   if k!="materials")
        exposure=row["camera_readback"]
        center=exposure["front"]["cold_recomputed_deviations"]["whole"]["readback"]
        exterior=exposure["front"]["cold_recomputed_deviations"]["outside_box"]["readback"]
        second=exposure["oblique"]["cold_recomputed_deviations"]["whole"]["readback"]
        verified=0
        for camera in exposure.values():
            for photograph in list(camera["actual_prediction"].values())+list(camera["actual_trial"].values()):
                exact(photograph)
                verified+=1
        renders=sum(len(role) for role in native["original_photographs"].values())
        assert renders==14
        if row["shared"]:
            assert all(not p["actual_same_lighting_photographic_comparison"]["changed"]
                       for p in row["shared"]["original_photo_comparison"].values())
        results.append({"independent_cold":pin(path),"actual_ordinary":row["actual_ordinary_result"],
            "source":pin(exact(row["active_or_saved_file"])),"case":row["case"],"product":product,"role":row["ordinary_role"],
            "ordinary_photos_matched":verified,"native_renders":renders,"native_material_slots":len(slots),
            "repaired":row["native_changed"],"kept":row["unchanged"],"out_of_scope_albedo":0,
            "assignments":len(slots[0]["actual_native_assignments"]),"protected":physical["protected_native_face_count"],
            "front":center,"front_exterior":exterior,"oblique":second,"other_object":row["shared"],
            "diagnostic_direct_and_albedo_outside":row["zero_bounce_and_base_only_outside"],
            "native_reopen_render_s":row["native_reopen_and_render_wall_s"],
            "postprocess_s":row["independent_image_score_wall_s"]})
    return results


def strict_checks():
    strict=[]
    for path in sorted(FIXTURE.glob("B_STRICT_s*.json")):
        row=read(path)
        facts=row["measured_from_real_files"]["front"]["regions"]["outside_box"]["independent"]
        assert row["strict_no_trial_no_model_no_save"] and row["ordinary_unchanged"]
        strict.append({"proof":pin(path),"source":pin(exact(row["ordinary_denied"])),"approved_to_edit":False,
                       "signed_unmodified_light_comparison":facts,"score_wall_s":row["independent_wall_s"]})
    for slot in ("b_u_004","b_u_005"):
        root=ROOT/"engineering"/slot/"texture"
        actual={key:read(root/(key+".json"))["value"] for key in
                ("STRICT_WITHOUT_REPREDICTION","OMITTED_AFTER_UPGRADE","FALSE_AFTER_UPGRADE")}
        outcome={key:v["colour_edit_authorized"] for key,v in actual.items()}
        assert all(x==(slot=="b_u_004") for x in outcome.values())
        assert read(root/"NATIVE_BEFORE.json")["response"]==read(root/"AFTER_UPGRADE.json")["response"]
        strict.append({"proof":pin(root/"RESULT.json"),"upgrade_offered_by_actual_response":outcome,
                       "actual_native_unchanged":True})
    return strict


def main(destination):
    data={"scope":"Each physical source is its own ordinary branch and version. QA clones came from the active draft and are not user files.",
          "versions":examine_versions(),"native_reopens":examine_cold(),"strict_at_selection":strict_checks()}
    data["independent_render_count"]=sum(r["native_renders"] for r in data["native_reopens"])
    data["independent_readback_seconds"]=sum(r["native_reopen_render_s"] for r in data["native_reopens"])
    save(destination,data)
    print(pin(destination),data["independent_render_count"],data["independent_readback_seconds"])
    for row in data["native_reopens"]:
        print(Path(row["independent_cold"]["path"]).parent.name,row["repaired"],row["kept"],
              row["front"]["remaining_off_reference"],row["oblique"]["remaining_off_reference"],
              row["front_exterior"]["changed_pixels"],row["oblique"]["mixed_channels"],row["native_reopen_render_s"])


if __name__=="__main__":
    main(FIXTURE/sys.argv[1])
