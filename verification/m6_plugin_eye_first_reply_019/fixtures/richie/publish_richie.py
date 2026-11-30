"""Publish digest-identical copies from the qualified Richie suite and seal light detail."""

from hashlib import sha256
import shutil
from pathlib import Path
from uuid import uuid4

import numpy as np
from PIL import Image, ImageDraw

from build_richie import RAW, pin, read, json_save, png_save

PRIVATE = RAW / "private"
TRUTH = PRIVATE / "TRUTH_002.json"
ANCHOR = PRIVATE / "APPROVED_ANCHOR_001.json"
GENERATIONS = ("reference","geometry","normals","light","normal","mixed","masked")
CAUSE = {"geometry":"geometry","normals":"normal_only","light":"light_only",
         "normal":"normal","mixed":"mixed","masked":"occlusion"}


def native_copy(root, file_name, src):
    root.mkdir(exist_ok=True, parents=True)
    dest=root/file_name
    assert not dest.exists()
    assert pin(src["path"])==src
    with Path(src["path"]).open("rb") as input_, dest.open("xb") as output:
        shutil.copyfileobj(input_,output)
    evidence=pin(dest)
    assert evidence["sha256"]==src["sha256"] and evidence["bytes"]==src["bytes"]
    return evidence


def reference_images(folder, facts):
    front=facts["views"]["front"]
    with Image.open(front["png"]["path"]) as accepted:
        rgb=np.asarray(accepted.convert("RGB")).copy()
    output=png_save(folder/"reference.png",Image.fromarray(rgb))
    with Image.open(output["path"]) as check:
        assert np.array_equal(np.asarray(check),rgb)
    marked=Image.fromarray(rgb)
    painter=ImageDraw.Draw(marked)
    x,y=front["center"]
    painter.rounded_rectangle((x-36,y-32,x+36,y+32),radius=6,outline=(249,170,42),width=2)
    return output,png_save(folder/"guide.png",marked)


def main():
    frozen=read(TRUTH)
    assert frozen["status"]=="pass"
    assert pin(frozen["source"]["path"])==frozen["source"]
    approved_anchor=read(ANCHOR)
    assert approved_anchor["reference"]==frozen["output_geometry"]["reference"]
    archive={role:read(frozen["processes"][role]["readback"]["path"])["result"] for role in GENERATIONS}
    assert approved_anchor["reference_camera"]==archive["reference"]["views"]["front"]["camera"]
    root=RAW/"public_002"
    root.mkdir(exist_ok=False)
    asset_pins={role:native_copy(root/frozen["roles"][role],"current.blend" if role!="reference" else "reference.blend",
                                frozen["output_geometry"][role]) for role in GENERATIONS}
    slots=[]
    for r in ("reference","masked"):
        folder=root/(frozen["roles"]["reference"] if r=="reference" else uuid4().hex[:10])
        artref=asset_pins[r] if r=="reference" else native_copy(folder,"reference.blend",frozen["output_geometry"][r])
        raw_ref=archive[r]
        normal_png,guide=reference_images(folder,raw_ref)
        for role in (("geometry","normals","light","normal","mixed") if r=="reference" else ("masked",)):
            current=asset_pins[role]
            f=raw_ref["views"]["front"]
            out=dict(id=frozen["roles"][role],current=current,current_blend=current,reference=artref,
                     reference_blend=artref,subject_name=archive[role]["subject"],reference_subject_name=raw_ref["subject"],
                     camera=f["camera"],views={k:v["camera"] for k,v in raw_ref["views"].items()},pixels=f["pixels"],
                     region=dict(label="marked under-eye patch",pixels=f["pixels"]),
                     guide=guide,reference_image=normal_png)
            if role!="masked":
                out["principal_anchor"]=approved_anchor["anchor"]
            slots.append(out)
    common=dict(renderer="BLENDER_EEVEE",registration="fixed same-pose camera on visible under-eye patch",
                public_anchor_reference_only=True)
    p=json_save(root/"PUBLIC.json",dict(status="ready",family_id="richie",
                                    slots=sorted(slots,key=lambda x:x["id"]),common_settings=common))
    l=frozen["lighting_followup_truth"]
    prompt="请对照使用参照照明的裁图，指出登记框中部略偏下那小片上颊的明暗和当前照明有何差别，并说明你依据的那张现场图。"
    light_detail=dict(question_fragment=prompt,accepted_observation="参照照明下登记框中部略偏下的上颊比当前照明相同位置更暗，出现在观察图右侧那只眼睛的下外侧；皮肤形状和法线一致。",
        pixel_bbox_full_xyxy=l["window"],
        check_measurement=dict(luma_approved_minus_current=l["delta_luma"],approved_light_RGB=l["approved_rgb_mean"],
                               current_light_RGB=l["current_rgb_mean"],source_identity="light-only current and full reference native meshes are exact in positions and both normal streams",
                               native_images=l["native_shots"],private_crops=l["private_pair_png"]))
    t=json_save(PRIVATE/"QUALIFIED.json",dict(status="pass",truth=pin(TRUTH),fixture_family="richie",
        slot_truth={frozen["roles"][role]:CAUSE[role] for role in CAUSE},light_detail=light_detail,
        public=p, approved_anchor=pin(ANCHOR),original=pin(frozen["source"]["path"]),
        physical_wall_ns=frozen["controller_wall_ns"],preceding_failed=pin(PRIVATE/"TRUTH.json"),
        recovery=frozen["recovery"],model_requests=0))
    print(p,t)


if __name__=="__main__":
    main()
