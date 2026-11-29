"""Test the shipping sparse sampler at the independently reconstructed camera, without rendering another frame."""
from fractions import Fraction
from pathlib import Path
import json
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def main(site):
    sys.path.insert(0,str(site.resolve(strict=True)))
    from human_eye_plugin.source_region import prepare_region,display_state
    from human_eye_plugin.attention_raster import select_sparse_attention_view,_SPARSE_GRID_SIZE
    out={}
    ledger=read(HERE/"MESH_ONLY_RAYS.json")
    for k,v in ledger.items():
        if "frame" not in v:continue
        data=read(HERE/"holdout_inputs"/(k+".json"))
        old=read(HERE/"holdout_runs/A"/k/"PRODUCER.json")
        ref=old["facts"]["focus"]["region_ref"]
        direction=[float(Fraction(q)) for q in v["direction_world"]]
        cap=data["capture"];name="CALIBRATION"
        prepared=prepare_region(cap,{"region_ref":ref},_camera_directions=[(name,direction)])
        camera,=[c for c in prepared.cameras["views"] if c["name"]==name]
        original=read(HERE/"mesh_proposed"/k/"CALIBRATION.json")["frame"]["pose"]
        assert all(np.array_equal(camera[key],original[key]) for key in ("view_matrix","projection_matrix","target_to_eye_unit"))
        mask=display_state(cap)["participation_mask"]
        _,counts=select_sparse_attention_view(prepared.meshes,[camera],object_mask=mask,object_index=prepared.object_index,
            source_triangle_indices=prepared.source_triangle_indices,check_budget=lambda _:None)
        assert set(counts)=={name}
        out[k]=dict(sparse_primary_votes=counts[name],total_grid_points=_SPARSE_GRID_SIZE**2,target_pixels=v["frame"]["selected_pixels"],
                    frame_sha256=v["frame"]["png_sha256"],geometry=v["class_name"],new_rasters=0)
    outpath=HERE/"MESH_VIEW_SPARSE_VOTES.json"
    if outpath.exists():assert out==read(outpath)
    else:outpath.write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
    print([(k,row["sparse_primary_votes"],row["target_pixels"]) for k,row in out.items()])
if __name__=="__main__":main(Path(sys.argv[1]))
