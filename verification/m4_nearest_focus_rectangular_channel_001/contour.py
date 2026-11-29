"""Measure display contrast along the actual source silhouette and test nearby mesh-derived camera directions."""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from channel_holdouts import prev
from pixel_field import read,coords,pixels

def boundary(frame,name):
    i,=[r["object_index"] for r in frame["image_scope"]["objects"] if r["object_name"]==name]
    with np.load(frame["arrays_path"],allow_pickle=False) as a:
        rgb=a["color"].astype(np.int16);owners=a["owners"];source=a["triangle_ids"];offset=a["face_patch_offsets"]
        with Image.open(frame["image_path"]) as png:assert np.array_equal(png.convert("RGB"),rgb)
        assert sha256(Path(frame["image_path"]).read_bytes()).hexdigest()==frame["image_sha256"]
        use=(owners==i)&(source==offset[i]);depth=a["depth"]
        count=Counter();other=Counter();same_rgb_depth=[]
        for axis in (0,1):
            slices=[slice(None),slice(None)]
            slices[axis]=slice(1,None);b=tuple(slices)
            slices[axis]=slice(None,-1);a0=tuple(slices)
            for own,adjacent in ((a0,b),(b,a0)):
                edges=use[own]&~use[adjacent]
                if not edges.any():continue
                diff=np.abs(rgb[own][edges]-rgb[adjacent][edges]).max(axis=-1)
                count.update(map(int,diff))
                other.update(map(int,owners[adjacent][edges]))
                gap=depth[adjacent][edges]-depth[own][edges]
                same_rgb_depth.extend(map(float,gap[(diff==0)&np.isfinite(gap)]))
        return dict(source_pixels=int(use.sum()),pixel_pairs=sum(count.values()),
            nonzero_rgb_pairs=sum(n for k,n in count.items() if k>0),max_channel_difference=max(count,default=0),
            max_channel_difference_histogram=dict(sorted(count.items())),adjacent_owner=dict(other),source_touches_image_border=bool(
            use[0,:].any() or use[-1,:].any() or use[:,0].any() or use[:,-1].any()),
            zero_rgb_minimum_abs_finite_depth_gap_m=min(map(abs,same_rgb_depth),default=None),
            png_sha256=frame["image_sha256"])

def main(site):
    sys.path.insert(0,str(site.resolve(strict=True)))
    from human_eye_plugin.source_region import prepare_region,display_state,_region_image_store,_capture_region_frame
    from human_eye_plugin.attention_raster import select_sparse_attention_view
    cap=read(ROOT/"slots/B/initial_capture.json")
    folder=ROOT/"slots/B/cases/h13"
    actual=read(folder/"PRODUCER.json")
    stage=actual["stages"]["focus_view_direction_selection"];rect=stage["rectangular_channel"]
    row,=rect["paths"];base=np.asarray(row["origin_world_m"])
    basis=np.asarray([[float(F(x)) for x in v] for v in row["basis_world_exact"]])
    mesh=next(m for m in cap["meshes"] if m["name"]=="Piece")
    q=(np.asarray(mesh["vertices"])[mesh["faces"][0]]-base)@basis.T/(basis*basis).sum(axis=1)
    c=q.mean(axis=0);full=np.array([[float(F(x)) for x in pair] for pair in row["whole_target_slope_bounds_exact"]])
    limits=[[float(F(x)) for x in s["uv_bounds_exact"]] for s in row["stations"]]
    z=np.asarray([float(F(s["depth_exact"])) for s in row["stations"]])
    windows=np.array(limits)
    centroid=np.array([[max((windows[:,2*d]-c[d])/(z-c[2])),min((windows[:,2*d+1]-c[d])/(z-c[2]))] for d in (0,1)])
    directions={n:stage["directions_world"][n] for n in rect["candidates"]}
    for d in (0,1):
        for j in (0,1):
            uv=full.mean(axis=1)
            uv[d]=(full[d,j]+centroid[d,j])/2
            directions[f"partial_{d}_{j}"]=list(np.append(uv,1)@basis)
    fixture=ROOT/"preflight/fixture";raw=read(fixture/"sealed_holdout/h13.json")
    obj=next(o for o in read(fixture/"CURRENT_SOURCE.json")["objects"] if o["name"]=="Piece")
    ofs=np.asarray(obj["matrix_world"])[:3,3]
    T,R=coords(raw,ofs);data=dict(raw,origin=(raw["origin"]+ofs).tolist())
    destination=HERE/"contour_views";destination.mkdir(exist_ok=False)
    out={}
    maps=display_state(cap)
    for name,angle in directions.items():
        outdir=destination/name
        outdir.mkdir()
        prepared=prepare_region(cap,{"region_ref":actual["facts"]["focus"]["region_ref"]},_camera_directions=[(name,angle)])
        prepared.images=_region_image_store(prepared,outdir,maps)
        work=dict.fromkeys(("raster_attempts","raster_completed","PNG_bytes","NPZ_bytes","array_payload_bytes",
                           "local_verified_images","temporary_encoded_archive_bytes","frame_array_decodes","fresh_payload_reuses"),0)
        frame,sample=_capture_region_frame(prepared,name,None,maps,work,{},None,lambda _:None,sampled_pixel=True,primary_source_triangle_index=0)
        h=prev.harness(HERE);h.runner.write(outdir/"FRAME.json",frame)
        ij=sample["sampled_pixel"];rc=[ij["row"],ij["column"]] if ij else None
        fr=h.checks.verify_frame(outdir,cap,frame,"Piece",0,rc)
        assert fr["selected_pixels"]>=16 and work["raster_completed"]==1
        hit=h.check_section_hits(data,frame,rc)
        pred=pixels(frame,T,R,"Piece")
        assert not (pred["predicted_only"] or pred["observed_only"])
        active,=[v for v in prepared.cameras["views"] if v["name"]==name]
        _,votes=select_sparse_attention_view(prepared.meshes,[active],object_mask=maps["participation_mask"],
            object_index=prepared.object_index,source_triangle_indices=prepared.source_triangle_indices,check_budget=lambda _:None)
        out[name]=dict(boundary=boundary(frame,"Piece"),sections=hit["sections_crossed"],sparse_votes=votes[name],
            original_direction=angle,frame=fr)
    original=actual["frames"][0]
    assert out[stage["chosen_candidate"]]["boundary"]==boundary(original,"Piece")
    control=read(ROOT/"slots/B/cases/v71/PRODUCER.json")["frames"][0]
    report=dict(actual_h13=boundary(original,"Piece"),actual_v71=boundary(control,"Piece v71"),
                additional_software_rasters=len(out),views=out,centroid_window=centroid.tolist(),whole_face_window=full.tolist())
    (HERE/"FRAME_CONTRAST.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print([(n,x["frame"]["selected_pixels"],x["boundary"]["nonzero_rgb_pairs"],x["boundary"]["pixel_pairs"],x["sparse_votes"]) for n,x in out.items()])
if __name__=="__main__":main(Path(sys.argv[1]))
