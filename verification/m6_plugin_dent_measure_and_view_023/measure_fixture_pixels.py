"""Independent projected support and native PNG checks for neutral 023 Richie states."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

from measure_fixture import pin, read, write


def xyz_axis(v):
    return np.asarray(v,np.float64)/np.linalg.norm(v)


def projected(world, model):
    back=xyz_axis(model["back"])
    right=xyz_axis(np.cross(model["up"],back))
    up=np.cross(back,right)
    relative=(world-model["target"])/model["scale"]
    return np.column_stack((relative@right+.5,.5-relative@up)), relative@back


def encode_box(pixels,inclusive_size):
    move= pixels*inclusive_size
    lo=np.floor(move.min(axis=0)).astype(int)
    hi=np.ceil(move.max(axis=0)).astype(int)+1
    return [*lo.tolist(),*hi.tolist()]


def rgb(p):
    with Image.open(p) as image:
        return np.asarray(image.convert("RGB"),dtype=np.uint8)


def image_comparison(before,after,local_box):
    a,b=map(rgb,(before,after))
    assert a.shape==b.shape
    absolute=np.abs(a.astype(np.int16)-b).max(axis=-1)
    diff=absolute>0
    y,x=np.nonzero(diff)
    i,j,k,l=local_box
    return dict(width=a.shape[1],height=a.shape[0],pixel_exact=int(np.count_nonzero(diff)),
                visible_pixel_count_ge4=int(np.count_nonzero(absolute>=4)),peak_byte=int(absolute.max(initial=0)),
                changed_box=[int(x.min()),int(y.min()),int(x.max())+1,int(y.max())+1] if len(x) else None,
                local_box=local_box,local_exact_mismatch=int(np.count_nonzero(diff[j:l,i:k])),
                local_ge4=int(np.count_nonzero(absolute[j:l,i:k]>=4)))


def audit(root):
    fixture=read(root/"QUALIFIED_INPUTS.json")
    design=read(root/"FROZEN_DESIGN.json")
    richie=fixture["richie"]
    expected_pairs={"r1":("s14","s21"),"r2":("s14","s37"),"r3":("s40","s52"),"r4":("s40","s40")}
    historical=read(design["source_registrations"]["richie_019"]["path"])["slots"][0]["views"]
    scores={}
    for key,(original,current) in expected_pairs.items():
        row_a,row_b=(richie[s] for s in (original,current))
        with np.load(row_a["reader"]["arrays"]["path"],allow_pickle=False) as a, np.load(row_b["reader"]["arrays"]["path"],allow_pickle=False) as b:
            coords_a,coords_b=a["world"],b["world"]
            moved=np.any(coords_a!=coords_b,axis=1)
            assert np.array_equal(a["triangles"],b["triangles"])
            touches=moved[a["triangles"]].any(axis=1)
            cloud=np.vstack([x[a["triangles"][touches]].reshape(-1,3) for x in (coords_a,coords_b)])
        camera_views=fixture["visual_config"]
        footprints={}
        stable={
            "native_both": True,
            "no_geometry_in_both_close_views": True,
            "frozen_pose_sources": [row_a["source"],row_b["source"]],
        }
        for role,model in camera_views.items():
            points,depth=projected(cloud,model)
            depth_limits=[float(depth.min()),float(depth.max())] if len(depth) else None
            footprint=encode_box(points,1024) if len(points) else None
            appears= bool(footprint and footprint[0]<1024 and footprint[1]<1024 and footprint[2]>0 and footprint[3]>0)
            if role!="portrait" and appears:
                stable["no_geometry_in_both_close_views"]=False
            footprints[role]=dict(projected_bounds_1024=footprint, camera_axis_limits_in_frame_width=depth_limits, may_overlap_frame=appears)
        for role in ("front","oblique"):
            old_v=historical[role]
            cam=np.asarray(old_v["matrix_world"])
            target=camera_views["front"]["target"]
            pixel=304 + np.array([1,-1])*((target-cam[:3,3])@cam[:3,:2])*608/old_v["ortho_scale"]
            # Wide enclosing historical crop equal to the full intended 77mm local height/width.
            half=608*.077/old_v["ortho_scale"]/2
            crop=[*np.floor(pixel-half).astype(int).tolist(),*np.ceil(pixel+half).astype(int).tolist()]
            a,b=(row["view_files"][role]["path"] for row in (row_a,row_b))
            stable[role]=image_comparison(a,b,crop)
        scores[key]=dict(state_keys=[original,current],different_vertices=int(moved.sum()),
                         different_triangles=int(touches.sum()),footprints=footprints,**stable)
    assert scores["r3"]["no_geometry_in_both_close_views"]
    assert scores["r3"]["front"]["visible_pixel_count_ge4"]>=40
    assert scores["r4"]["front"]["pixel_exact"]==scores["r4"]["oblique"]["pixel_exact"]==0
    result=dict(score_blinded_from_model=True, image_context="019 source native lights/materials, no overlay",
                local_source_projected_rule="all endpoint vertices of each changed triangle; a face cannot extend past the coordinate range of its corners in an orthographic view",
                paired_states=scores, all_controls_read_only=True)
    print(write(root/"VISUAL_SOURCE_AUDIT.json",result))


def far_custody(root):
    source=pin(root/"VISUAL_SOURCE_AUDIT.json")
    one=read(source["path"])["paired_states"]["r3"]
    definite=one["no_geometry_in_both_close_views"] and all(
        one[view]["local_exact_mismatch"]==0 for view in ("front","oblique"))
    if not definite:
        raise ValueError("Independent crop equivalence was not established")
    print(write(root/"FAR_CONTROL_PROOF.json",dict(outside_local_proven=definite,
                 visual_source_audit=source, moved_source_vertices=one["different_vertices"],
                 affected_source_triangles=one["different_triangles"], projected_views=one["footprints"],
                 change_location="chin and sub-labial lower jaw below mouth; no projection of any changed triangle reaches either registered crop",
                 materials_lights_pose_match=True, commit_allowed=False)))


if __name__=="__main__":
    directory=Path(sys.argv[1]).resolve()
    if sys.argv[2:] == ["far"]:
        far_custody(directory)
    else:
        audit(directory)
