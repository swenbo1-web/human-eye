"""Freeze anatomical and numeric choices before reading evaluated v7 fold positions."""
from hashlib import file_digest
import json
from pathlib import Path


ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/fold")
V7=Path("D:/Projects/fps/SourceArt/Animations/OrdinaryJump/Candidates/ShoulderMotion-v7")


def pin(path):
    with path.open("rb") as stream:
        return {"path":str(path),"bytes":path.stat().st_size,"sha256":file_digest(stream,"sha256").hexdigest()}


def main():
    inventory=ROOT/"inventory_001/INVENTORY.json"
    facts=json.loads(inventory.read_bytes())
    manifest=V7/"manifest.json"
    source=json.loads(manifest.read_bytes())
    rig=next(row for row in facts["scene_objects"] if row["name"]=="JUMP_Finch")
    mesh=next(row for row in facts["scene_objects"] if row["name"]=="SKM_Finch.001")
    assert facts["sha256"]==facts["sha256_after"]==source["blend_sha256"]
    settings={"rig_name":rig["name"],"action":rig["action"],"front_camera":"PREVIEW_ONLY_front",
              "ready_frame":source["stages"][0]["frame"],"declared_frames":[row["frame"] for row in source["stages"]],
              "bones":{"left":["thigh_l","calf_l","foot_l"],"right":["thigh_r","calf_r","foot_r"]}}
    frozen={"status":"frozen_before_native_deformation_sampling","source":pin(V7/"SmoothShoulderPreview.blend"),
            "v7_manifest":pin(manifest),"native_inventory":pin(inventory),"ordinary_case":{"kind":"fold","object_name":mesh["name"],"settings":settings},
            "pose_selector":"REST refers to native undistorted source vertex coordinates; current ready and flex are the stored action at its seven authored stage frames. Pick each side's largest measured knee flexion across those frames from thigh/calf centerlines, breaking ties by stage order before looking at surface distortion.",
            "region_selector":"Both knees. At each native calf head, take a rest sphere of radius .25 times the smaller adjacent bone length, intersected with the anatomical posterior half-space from the original front camera. Source mesh retains one neutral preview material; use same-object, same-original-face and manifold-edge visibility, and report skin-versus-garment semantics as unverified. No faces, vertices, archived crease, old edit or adapted source masks were input.",
            "sampling":{"min_rest_edge_mm":.75,"min_ready_to_flex_edge_ratio_change":.35,"min_dihedral_increase_deg":25.,
                        "maximum_screened_edges_each_side":120,"same_native_ray_origin_offset_m":1.,"views":"rear and +/-35-degree rear-oblique; require both incident original triangles each have own first-surface camera ray in both poses",
                        "ranking":"Descending max(abs(ln(flex/ready edge length))/ln(1.35), positive dihedral-angle rise/25 degrees); independently report hidden/degenerate/untested. Partition proven flags by shared original edge endpoints before choosing witnesses."},
            "attribution":{"native_LBS_max_error_mm":.01,"material_visibility_error_mm":.05,
               "transport":"Compare exact paired native vertex-group linear-blend skinning to Blender evaluated world mesh, then decompose each edge vector into a shared mean-weight transport of the native source edge and the contribution of different endpoint bone weights. The branch does not alter vertex groups or replace any pose.",
               "gradient_scale_threshold_rest_edge_fraction":.25,"critical_against_other_native_variation":"A sharp rest edge can be natural; numbers never authorize smoothing. Require both real pose-specific worsening and meaningful native differential-weight term for weight contribution, report persistent sharpness separately. No healthy mesh or anatomical ideal."}}
    with (ROOT/"FROZEN_PUBLIC_001.json").open("x",encoding="utf8") as out:
        json.dump(frozen,out,ensure_ascii=False,indent=2)


if __name__=="__main__":
    main()
