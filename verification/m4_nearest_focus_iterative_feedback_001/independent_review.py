"""Independent measurements for pinned unhinted scenes, calibration-only cameras, and raw business errors."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from review_geometry import check_artifact, contrast, nearest, witness
from independent_inputs import SPECS, proposed_poses, source, read, write, full_mask
from numerical_boundaries import check_frame,check_rays
from probe_review import geometry

def error_receipt(loc,text,blocks):
    assert len(blocks)==1 and text["status"]=="error" and text["error"]=="Attention raster pixel work budget exceeded"
    assert not (loc/"PRODUCER.json").exists()
    materialized=[]
    store=loc/"state.json.active_observation"
    pairs=sorted(store.rglob("*.png"))
    assert {f.with_suffix(".npz") for f in pairs}==set(store.rglob("*.npz"))
    for image in pairs:
        arr=image.with_suffix(".npz")
        with Image.open(image) as png, np.load(arr,allow_pickle=False) as m:
            assert np.array_equal(np.asarray(png.convert("RGB")),m["color"][...,:3])
            materialized.append(dict(image_SHA=sha256(image.read_bytes()).hexdigest(),map_SHA=sha256(arr.read_bytes()).hexdigest(),
                                     size=list(png.size),map_fields=sorted(m.files)))
    return dict(status="error",error=text["error"],complete=False,emitted_images=0,materialized_frames=materialized,
                public_executed=text.get("executed"),materialized=len(pairs),clock=read(loc/"CLOCK.json"))

def calibrated(k,data,row):
    cap=data["capture"];old=HERE/"holdout_runs/CAL"/k
    dirs=proposed_poses(SPECS[k][0])
    cal=HERE/"calibration_reconciliation"/k if k=="t08" else old
    frame=read(cal/"FRAME.json")
    assert read(cal/"SAMPLE.json")["selected_surface_pixels"]==check_frame(cal,cap,frame,"Piece",row)["selected_pixels"]
    true=contrast(cap,"Piece",row,frame)
    pools=[int(full_mask(cap,v,"Piece",row)[0].sum()) for v in dirs]
    baseline=check_frame(cal,cap,frame,"Piece",row)
    if k!="t08":assert abs(pools[SPECS[k][1]]-true["selected"])<=baseline["ideal_mask_boundary_reconciled"]
    return dict(status="calibration",frame=true,predeclared_view_counts=pools,task_source_row=row,
                original_fixed_pixel_count=read(old/"SAMPLE.json")["selected_surface_pixels"])

def check(loc,cap,prod,body,image,target,ref,data,offset=(0,0,0),known=None,batches=False):
    focus=prod["facts"]["focus"]
    assert body["facts"]["focus"]==focus and body["status"]==prod["status"]
    current=witness(focus,cap,(target,ref),known or nearest(cap,target,ref))
    row=current["nearest_source_pair"][0]
    frame,=prod["frames"]
    assert image["type"]=="image" and base64.b64decode(image["data"],validate=True)==Path(frame["image_path"]).read_bytes()
    pix=focus["sample"].get("sampled_pixel")
    rc=(pix["row"],pix["column"]) if pix else None
    projected=[]
    warmed=prod["work"].get("result_cache_hit",False)
    if warmed:
        assert prod["work"]["raster_completed"]==0 and prod["constructed_frames"]
        check_frame(loc,cap,frame,target,row,rc)
    for f in ([] if warmed else prod["constructed_frames"]):
        b=check_frame(loc,cap,f,target,row,rc if f["frame_identity"]==frame["frame_identity"] else None)
        c=contrast(cap,target,row,f)
        assert b["selected_pixels"]==c["selected"]
        projected.append(dict(view=f["view_name"],selected=b["selected_pixels"],nz_depth_max_residual=b["maximum_target_depth_residual_m"],reconciled_edges=b["ideal_mask_boundary_reconciled"],
                              mask_sha=c["mask_sha256"]))
    final=contrast(cap,target,row,frame)
    assert focus["sample"]["selected_surface_pixels"]==final["selected"] and len(projected)==prod["work"]["raster_completed"]<=2
    assert (body["status"]=="complete")==(final["selected"]>=16)
    owner,tri,rims=geometry(data,cap,target,row,offset)
    rays=check_rays(prod,cap,target,row,tri,rims)
    output=dict(status=body["status"],complete=body["status"]=="complete",frames=projected,materialized=len(projected),emitted_images=1,
               sample_rc=rc,witness=current,source=row,optic=final,rays=rays,
               view_selection=prod["stages"].get("focus_view_direction_selection",{}).get("chosen_candidate"))
    if batches and rays["used"]:
        from batch_review import check_batches
        output["batches"]=check_batches(prod,cap,owner,row)
    return output

def main(arm):
    results={}
    for k in SPECS:
        data=source(k,HERE);cap=data["capture"];expected=nearest(cap,"Piece","Reference")
        if arm=="CAL":
            taskrow=expected[1][0][0]
            results[k]=calibrated(k,data,taskrow)
        else:
            loc=HERE/"holdout_runs"/arm/k
            tx=read(loc/"REQUEST.json");rx=read(loc/"RESPONSE.json")
            assert tx["params"]["name"]=="human_eye_scene_observe" and tx["params"]["arguments"]==data["arguments"] and tx["id"]==rx["id"]
            blocks=rx["result"]["content"];body=json.loads(blocks[0]["text"])
            if rx["result"].get("isError"):results[k]=error_receipt(loc,body,blocks)
            else:
                assert len(blocks)==2
                results[k]=check(loc,cap,read(loc/"PRODUCER.json"),body,blocks[1],"Piece","Reference",data,known=expected,batches=arm=="B")
                results[k]["clock"]=read(loc/"CLOCK.json")
    write(HERE/(arm+"_INDEPENDENT_CHECK.json"),results)
    print(arm,[(k,v.get("status"),v.get("optic",v.get("frame",{})).get("selected"),v.get("rays",{}).get("extra")) for k,v in results.items()])

if __name__=="__main__":main(sys.argv[1])
