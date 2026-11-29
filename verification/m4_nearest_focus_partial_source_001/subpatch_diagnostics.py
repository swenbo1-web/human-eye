"""Test each predeclared useful direction on the installed rasterizer and on actual first-hit pixels."""
from fractions import Fraction as F
from pathlib import Path
import argparse
import json
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from partial_holdouts import PRIOR, CASES, prior
sys.path.insert(0, str(PRIOR))
from source_patch_probe import clip
from pixel_field import coords, pixels
from boundary_identity import check as boundary

def read(path):
    return json.loads(path.read_bytes())

def write(path,value):
    with path.open("x",encoding="utf8",newline="\n") as handle:
        json.dump(value,handle,indent=2,allow_nan=False)
        handle.write("\n")

def cross(a,b):
    return a[0]*b[1]-a[1]*b[0]

def local_polygon(data, slope, who="Piece", *, extra_anchors=False):
    # Project every aperture to the actual source plane along the observed camera direction.
    rotation=[[F(x) for x in row] for row in data["rotation"]]
    origin=[F(x) for x in data["origin"]]
    mesh,=[m for m in data["capture"]["meshes"] if m["name"]==who]
    tri=[mesh["vertices"][i] for i in mesh["faces"][0]]
    def to_local(world):
        delta=[F(x)-a for x,a in zip(world,origin)]
        return [sum(row[i]*v for row,v in zip(rotation,delta)) for i in range(3)]
    plane=[to_local(p) for p in tri]
    assert all(q[2]==0 for q in plane)
    tri2=[tuple(q[:2]) for q in plane]
    poly=tri2[:]
    for section in data["sections"]:
        ring=[[F(x) for x in p] for p in section["local_ring_xyz"]]
        rim=[(x-z*slope[0], y-z*slope[1]) for x,y,z in ring]
        winding=1 if sum(cross(a,b) for a,b in zip(rim,rim[1:]+rim[:1]))>0 else -1
        for a,b in zip(rim,rim[1:]+rim[:1]):
            x,y=b[0]-a[0],b[1]-a[1]
            poly=clip(poly,winding*y,-winding*x,winding*(y*a[0]-x*a[1]))
    share=prior.twice_area(poly)/prior.twice_area(tri2) if poly else F(0)
    if share==0:
        return share,None
    center=tuple(sum(p[j] for p in poly)/len(poly) for j in range(2))
    positions=[center]
    if extra_anchors:
        for vertex in poly:
            positions.append(tuple((v+c)/2 for v,c in zip(vertex,center)))
    points=[[t+sum(a*b for a,b in zip(row,(*p,F(0)))) for t,row in zip(origin,rotation)] for p in positions]
    return share,(points if extra_anchors else points[0])

def project_pixel(pose, point):
    vp=np.asarray(pose["projection_matrix"])@np.asarray(pose["view_matrix"])
    w,h=pose["size_px"]
    q=vp@np.r_[list(map(float,point)),1.]
    xy=((q[:2]/q[3]+1)*[.5,-.5]+[0,1])*[w-1,h-1]
    col,row=np.floor(xy).astype(int)
    assert 0<=col<w and 0<=row<h
    return int(row),int(col)

def prepare(data,direction):
    from human_eye_plugin.source_region import prepare_region, display_state
    query={"region":{"object":{"name":"Piece"},"source_triangle_indices":[0]}}
    cap=data["capture"]
    p=prepare_region(cap,query,_camera_directions=[("PATCH_CHECK",direction)])
    return p,display_state(cap)

def run_one(data,truth,base):
    from human_eye_plugin.source_region import _region_image_store, _capture_region_frame
    from human_eye_plugin.attention_raster import select_sparse_attention_view, _SPARSE_GRID_SIZE
    base.mkdir(parents=True,exist_ok=True)
    if (base/"DIAG.json").is_file():
        return read(base/"DIAG.json")
    direction=data["clear_direction_world"]
    p,display=prepare(data,direction)
    camera,=[v for v in p.cameras["views"] if v["name"]=="PATCH_CHECK"]
    _,counts=select_sparse_attention_view(p.meshes,[camera],object_mask=display["participation_mask"],
                object_index=p.object_index,source_triangle_indices=p.source_triangle_indices,check_budget=lambda _:None)
    work={k:0 for k in ("raster_attempts","raster_completed","PNG_bytes","NPZ_bytes","array_payload_bytes",
                        "local_verified_images","temporary_encoded_archive_bytes","frame_array_decodes","fresh_payload_reuses")}
    if (base/"FRAME.json").exists():
        frame=read(base/"FRAME.json")
        sample=read(base/"SAMPLE.json")
        assert frame["pose"]["view_matrix"]==camera["view_matrix"] and frame["pose"]["projection_matrix"]==camera["projection_matrix"]
        work={"completed_frame_reused_from_calibration":1,"additional_rasters":0}
    else:
        p.images=_region_image_store(p,base,display)
        frame,sample=_capture_region_frame(p,"PATCH_CHECK",None,display,work,{},None,lambda _:None,
                                          sampled_pixel=True,primary_source_triangle_index=0)
        write(base/"FRAME.json",frame)
        write(base/"SAMPLE.json",sample)
    slope=[F(v) for v in truth["interior_direction_local"]]
    area,source=local_polygon(data,[q/slope[2] for q in slope[:2]])
    assert source is not None and area>0
    row,col=project_pixel(frame["pose"],source)
    in_scope,=[o["object_index"] for o in frame["image_scope"]["objects"] if o["object_name"]=="Piece"]
    with np.load(frame["arrays_path"],allow_pickle=False) as d:
        owner=int(d["owners"][row,col]);src=int(d["triangle_ids"][row,col])
        mask=(d["owners"]==in_scope)&(d["triangle_ids"]==d["face_patch_offsets"][in_scope])
        witnessed=bool(mask[row,col])
        assert int(mask.sum())==sample["selected_surface_pixels"]
    triangle,windows=coords(data)
    pixel_validation=pixels(frame,triangle,windows,"Piece")
    assert pixel_validation["observed_only"]==pixel_validation["predicted_only"]==0
    output=dict(pixels=sample["selected_surface_pixels"],grid_size=_SPARSE_GRID_SIZE,
        grid_votes=counts["PATCH_CHECK"],all_views_source_fraction=truth["feasible_source_area_fraction"],
        this_view_source_fraction=str(area),world_interior=[str(q) for q in source],
        nearest_pixel=[row,col],nearest_pixel_owner=owner,nearest_pixel_triangle_id=src,
        nearest_pixel_hits_source=witnessed,attribution=boundary(frame,data["capture"],"Piece"),
        full_pixel_check=pixel_validation,frame_sha256=frame["image_sha256"],work=work)
    write(base/"DIAG.json",output)
    return output

def main(site):
    sys.path.insert(0,str(site.resolve(strict=True)))
    import human_eye_plugin.source_region as prod
    assert Path(prod.__file__).resolve().is_relative_to(site.resolve(strict=True))
    index=read(HERE/"holdout_inputs/INDEX.json")
    truth=read(HERE/"EXACT_WINDOWS.json")
    output={}
    for key,spec in index.items():
        if not spec["open"]:
            output[key]={"mathematical_positive_area":False,"rasters":0}
            continue
        data=read(HERE/"holdout_inputs"/(key+".json"))
        output[key]=run_one(data,truth[key],HERE/"calibration"/key)
    write(HERE/"CALIBRATED_PIXELS.json",output)
    print([(k,v.get("pixels"),v.get("grid_votes"),v.get("nearest_pixel_hits_source")) for k,v in output.items()])

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("site",type=Path);main(cli.parse_args().site)
