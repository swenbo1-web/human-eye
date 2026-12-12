"""Bind the two proven prior deliveries and reconstruct each decoded atlas from its cold readback."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
OLDER=HERE.parents[1]/"m6_plugin_dense_skin_colour_102/fixture"
sys.path.insert(0,str(OLDER))
from oracle102 import cold,app,pin,read,save,exact,rgb,ROOT as ARTEC,PREV as LEE

ROOT=ARTEC.with_name("M6-PLUGIN-COLOUR-FILE-DELIVERY-103")
FIX=ROOT/"fixture"
PUBLIC=ROOT/"engineering/inputs/PUBLIC.json"
ARCHIVE={
    "artec":(ARTEC,"S01_001","1357e946",4096,
             "68cc22a498819526620ef80161cc736e9e1b969bd4c934df9827fab9320853e3"),
    "lee":(LEE,"M_explicit_001","3b853ceb",1024,
           "489261861e1affc90ae5799201bffd751d4c53e5e068db68d1d86a8f0d1dbde5")}


def atlas_sha(array):
    return sha256(np.ascontiguousarray(array)).hexdigest()


def decode(scope,material,size):
    start=perf_counter()
    current=rgb(exact(scope["colour_source"]["current"]["image"])).copy()
    reference=rgb(exact(scope["colour_source"]["reference"]["image"]))
    assert current.shape==reference.shape==(size,size,3) and current.dtype==reference.dtype==np.uint8
    out={"input_rgb":atlas_sha(current),"reference_rgb":atlas_sha(reference)}
    slot,=material["per_slot_actual_delivery"]
    actual={(x,size-1-y) for x,y in slot["actual_atlas_texels"]}
    assert actual=={(x,size-1-y) for x,y in material["actually_restored_every_authorized_owner"]}
    kept={(x,size-1-y) for x,y in [row["uv_xy_bottom"] for row in material["remaining_texels_with_native_owners"]]}
    assert not kept&actual
    changed={tuple(map(int,k)) for k in np.argwhere(np.any(current!=reference,axis=2))[:,::-1]}
    assert len(changed)==material["primary_texture_changed_pixels"] and changed==actual|kept
    records=[]
    for x,y in sorted(changed):
        records.append({"xy":[x,y],"input":current[y,x].tolist(),"reference":reference[y,x].tolist(),
                        "physical_action":"repaired" if (x,y) in actual else "unchanged"})
        if (x,y) in actual:
            current[y,x]=reference[y,x]
    out.update(verified_edited_rgb=atlas_sha(current),physical_changes=len(actual),actual_kept=sorted(kept),
               assigned_faces=slot["actual_native_assignments"],packed_edit_sha=slot["packed_edit_sha"],
               full_colour_actions=records,elapsed_s=perf_counter()-start)
    return out


def previous(character):
    root,label,slot,size,sha=ARCHIVE[character]
    folder=root/"fixture"/label
    report=read(folder/"COLD_CHECK.json")
    native=read(exact(report["cold_geometry_and_pixel_proof"]))
    job=read(exact(native["readback_job"]))
    saved=job["active_or_saved_file"]
    assert exact(saved).is_relative_to(root/"consumer/m001"/slot/"delivery")
    assert saved==report["active_or_saved_file"]==native["actual_readback_source"] and saved["sha256"]==sha
    assert native["on_off_on_pixels_exact"] and native["camera_and_studio_identity"] and native["off_returns_actual_source"]
    return folder,job,native


def confirm():
    FIX.mkdir(parents=True,exist_ok=True)
    t=perf_counter()
    rows={}
    for character,(_,_,slot,size,_) in ARCHIVE.items():
        folder,job,native=previous(character)
        scope=job["scope"]
        atlas=decode(scope,native["physical_restoration"],size)
        studio={key:{role:pin(exact(image["file"])) for role,image in photos.items()}
                for key,photos in native["original_photographs"].items()}
        assert all(scope["views"][view]["file"]["sha256"]!=studio["off"][view]["sha256"] for view in studio["off"])
        assert all(np.array_equal(rgb(exact(scope["views"][view]["file"])),rgb(exact(studio["off"][view])))
                   for view in studio["off"])
        rows[character]=dict(archive=pin(folder/"COLD_CHECK.json"),evidence=pin(folder/"OUTPUT/NATIVE.json"),
                             real_file=job["active_or_saved_file"],source=pin(exact(scope["blend"])),box=job["box"],
                             slot=slot,atlas=atlas,size=size,prior_reopened_photographs=studio)
        print(character,slot,size,atlas["physical_changes"],atlas["actual_kept"],atlas["verified_edited_rgb"])
    save(FIX/"ORIGIN_001.json",dict(items=rows,source="closed 101/102 deliverables only, no old file writes",
                                    elapsed_s=perf_counter()-t))


if __name__=="__main__":
    confirm()
