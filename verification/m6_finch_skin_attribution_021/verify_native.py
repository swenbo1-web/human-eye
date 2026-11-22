"""Independently bind the reopened native weight and pose identities."""
from collections import Counter
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_io import PRIVATE,CYCLE,artifact,arrays,checked,fresh,np,read

POSES=("neutral","arms_up","reach_forward")
CONDITIONS=("original","historical","smooth")


def audit():
    begin=time.perf_counter()
    executed=read(PRIVATE/"EXECUTED.json")
    plan=read(PRIVATE/"PLAN.json")
    source=read(checked(plan["archive_binding"]))
    for proof in source["archives"].values():
        checked(proof)
    original=arrays(checked(source["archives"]["binding_data"]))["weights"].astype(np.float32)
    archived_pose=arrays(checked(source["archives"]["shoulder_baseline"]))
    archived_pose_by_name=dict(zip(archived_pose["pose_names"].tolist(),archived_pose["poses"],strict=True))
    labels=arrays(checked(plan["regions"]))
    local=labels["allowed_weights"]
    component=labels["component_ids"]
    frozen=arrays(checked(plan["baseline_snapshot"]))
    results={}
    poses_by_condition={}
    camera_by_role={}
    for name in CONDITIONS:
        lane=executed["conditions"][name]
        stored=checked(lane["saved"])
        saved=read(checked(lane["write"]))
        evaluated=read(checked(lane["independent_evaluation"]))
        if evaluated["input_blend"]!=lane["saved"] or saved["output_blend"]!=lane["saved"]:
            raise ValueError("fresh_reopen_uses_different_saved_blend")
        common_expected=source["source_copy"] if name=="original" else executed["conditions"]["original"]["saved"]
        if saved["input_blend"]!=common_expected:
            raise ValueError("condition_does_not_start_from_shared_original_weight_pose")
        if not evaluated["no_save_performed"] or not all(evaluated["baseline_checks"].values()):
            raise ValueError("native_nonweight_identity_failed")
        if not saved["nonweight_unchanged"] or not evaluated["fresh_native_weights_exact_to_requested_float32"]:
            raise ValueError("raw_saved_native_weight_receipts_failed")
        after=arrays(checked(evaluated["snapshot"]))
        expected=arrays(checked({k:saved["target_weights"][k] for k in ("path","bytes","sha256")}))["weights"]
        actual=after["weights_float32"]
        changed=np.any(actual!=original,axis=1)
        inside=int((changed&local).sum())
        outside=int((changed&~local).sum())
        if (not np.array_equal(actual,expected.astype(np.float32))
                or not np.array_equal(after["source_ids"],frozen["source_ids"])
                or not np.array_equal(after["bone_rest"],frozen["bone_rest"])):
            raise ValueError("literal_reopened_native_values_disagree")
        if name=="smooth" and (outside or not inside):
            raise ValueError("plain_local_smooth_escaped_or_did_not_move")
        if name=="historical" and int(changed.sum())!=2444:
            raise ValueError("fixed_historical_support_differs")
        hits={pose["pose"]:pose for pose in evaluated["poses"]}
        if tuple(hits)!=POSES or sum(len(p["frames"]) for p in hits.values())!=6:
            raise ValueError("three_actual_poses_and_six_frames_required")
        for frame in evaluated["images"]:
            checked(frame["image"])
            stored_camera=camera_by_role.setdefault(frame["role"],frame["camera"])
            if stored_camera!=frame["camera"]:
                raise ValueError("fixed_render_camera_changed")
        for pose, row in hits.items():
            if row["specification"]!=plan["poses"][pose] or not row["archived_skin_matrices_within_1e_5"]:
                raise ValueError("archive_pose_matrices_or_named_rest_axis_recipe_differ")
        poses_by_condition[name]={pose:arrays(checked(row["arrays"])) for pose,row in hits.items()}
        results[name]=dict(
            saved=artifact(stored),changed_from_original=int(changed.sum()),within_frozen_local_support=inside,
            outside_frozen_local_support=outside,
            changed_by_source_component=dict(Counter(str(value) for value in component[changed])),
            native_quantization_max=saved["maximum_quantization_difference"],
            native_quantization_RMS=saved["quantization_RMS"],
            weight_statistics=evaluated["weight_statistics"],
            same_native_nonweight=evaluated["nonweight_sha256"],
            invalid_nonbone_records=int(len(after["invalid_group_influences"])),
            bone_group_order_equal=bool(np.array_equal(after["vertex_group_names"],frozen["vertex_group_names"])),
            positions={})
    for condition,data in poses_by_condition.items():
        for pose,row in data.items():
            orig=poses_by_condition["original"][pose]
            if any(not np.array_equal(row[key],orig[key]) for key in ("source_ids","poly_offsets","poly_vertices","edges",
                                                         "skin_matrices_armature","skin_matrices_mesh_local","names")):
                raise ValueError("pose_or_native_identity_changed_with_weights")
            shift=np.linalg.norm(row["vertices"]-orig["vertices"],axis=1)
            tri_difference=np.any(row["faces"]!=frozen["faces"],axis=1)
            tessellation_change=np.any(orig["faces"]!=row["faces"],axis=1)
            results[condition]["positions"][pose]=dict(max_native_cm=float(shift.max()),
                rms_native_cm=float(np.sqrt(np.mean(shift**2))),
                outside_support_max_native_cm=float(shift[~local].max()),
                nonzero_vertex_count=int(np.count_nonzero(shift)),
                evaluated_tessellation_rows_differ_from_rest=int(tri_difference.sum()),
                evaluated_tessellation_rows_differ_from_original_same_pose=int(tessellation_change.sum()),
                archive_matrices_exact=bool(np.array_equal(row["skin_matrices_armature"],
                    archived_pose_by_name[pose])))
    scale=np.linalg.norm(frozen["matrix_world"][:3,:3],axis=0)
    record=fresh(PRIVATE/"NATIVE_VERIFICATION.json",dict(cycle_id=CYCLE,passed=True,
        weight_support_count=int(local.sum()),native_rest_mesh_vertices=len(frozen["source_ids"]),
        native_loop_triangle_count=len(frozen["faces"]),native_original_edge_count=len(frozen["edges"]),
        bone_count=len(frozen["names"]),world_basis_scales=scale.tolist(),
        local_frame_unit_note="rigged mesh native centimetres. World rendering uses the saved object matrix.",
        result=results, source_unchanged=True,wall_s=time.perf_counter()-begin))
    print(read(record["path"])["weight_support_count"])


if __name__=="__main__":
    audit()
