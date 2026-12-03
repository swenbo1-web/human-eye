"""Freeze a bilateral broad lower-leg examination from v7's native anatomical rig."""

import json
from hashlib import file_digest
from pathlib import Path

import numpy as np


ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/sock")
SHA="def1376b316ca6ea9ba397e5c3100511a44a77653fb9c6b644233e2974f636c8"


def pin(path):
    with path.open("rb") as read:
        return {"path":str(path.resolve()),"sha256":file_digest(read,"sha256").hexdigest(),"bytes":path.stat().st_size}


def main():
    inventory=ROOT/"intake_001/NATIVE.json"
    measured=ROOT/"pose_intake_001/NATIVE.json"
    record=json.loads(inventory.read_bytes())
    poses=json.loads(measured.read_bytes())
    native=Path(record["source_file"])
    must=record["source_sha256"]==poses["source_sha256"]==pin(native)["sha256"]==SHA
    if not must or record["units_m"]!=1. or record["frame_original"]!=[1,0.]:
        raise ValueError("Unexpected v7 asset, unit or standing pose")
    rig,=(row for row in record["armatures"] if row["name"]=="JUMP_Richie")
    subject,=(row for row in record["objects"] if row["name"]=="SKM_Richie.001")
    bones={row["name"]:row for row in rig["bones"]}
    bounds=[]
    for side in ("l","r"):
        hip,knee,ankle=(np.asarray(bones[f"{bone}_{side}"]["rest_head_world"]) for bone in ("thigh","calf","foot"))
        length=np.linalg.norm(ankle-knee)
        bounds.append({"character_side":side,"above_knee":(knee+.25*(hip-knee)).tolist(),
                       "above_ankle":(ankle+.06*(knee-ankle)).tolist(),"radius_m":float(.31*length),
                       "knee_joint_rest_world":knee.tolist(),"ankle_joint_rest_world":ankle.tolist(),
                       "joint_ancestry":[f"thigh_{side}",f"calf_{side}",f"foot_{side}"]})
    selected=max(poses["selected_knee_angles"],key=lambda row:(sum(row["knee_bend_radians_from_straight"].values()),-row["frame"]))
    standing,= (row for row in poses["selected_knee_angles"] if row["frame"]==1)
    public={"source_sha256":SHA,"object_name":subject["name"],"scene":record["scene"],"units_m":record["units_m"],
            "rest_matrix_world":subject["matrix_world"],"bounds":bounds,"pose_frames":[1,selected["frame"]],
            "standing":standing,"max_joint_flexion":selected,"armature":rig["name"],"action":rig["action"],
            "radius_basis":"31% of native per-leg knee-to-ankle length. Both sides use identical proportions.",
            "scope_rule":"Rest-space capsules from one quarter thigh above knee to six percent calf above ankle. Require either endpoint in a capsule for a ranked boundary; keep component out-of-range status.",
            "support_rule":"A true repair would require one simple loop with its entire incident fan on the confirmed repair layer and compatible UV/weights and both-pose contact. Native and geometric seams remain fixed.",
            "discovery_frozen_rules":{"merge_exact_positions_only":True,"seam_pose_residual_max_mm":.002,
                "min_named_shell_neighbor_dot":.3,"natural_opening_min_winding_degrees":300.,
                "natural_opening_axis_by_leg":True,"natural_opening_max_transverse_spread_ratio":.35,
                "local_loop_max_relative_to_calf":.35,"ranking":"Complete local closed contour first, shorter spread relative to leg then larger estimated physical opening; report all branching and truncated components as unknown.",
                "contact_gate":"Do not infer absence of duplicate sheets, known material ownership or no penetration from an open-boundary count."},
            "inputs_read":[pin(inventory),pin(measured)],"no_face_point_ids_or_later_state_in_settings":True}
    out=ROOT/"FROZEN_PUBLIC_001.json"
    with out.open("x",encoding="utf8") as stream:
        json.dump(public,stream,indent=2,ensure_ascii=False,allow_nan=False)


if __name__=="__main__":
    main()
