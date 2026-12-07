"""Render only the frozen public holdout surfaces, with no private correspondence input."""
from pathlib import Path
import sys

import numpy as np

from freeze_holdout089 import ROOT, checked, pin, read, save

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engineering"))
from fixture089 import prepare_render_job


def render(public):
    metadata = read(public/"PUBLIC.json")
    source = read(public/"RENDER_INPUTS.json")
    for role in ("current","historical"):
        record = source["sources"][role]
        if record["source"]!=metadata["actual_blender_inputs"][role] or not checked(record["readback"]).is_relative_to(public.resolve()):
            raise ValueError("Render may use only published geometry from the locked holdout")
    archive = public/"HISTORY_WORLD.npz"
    with np.load(checked(source["sources"]["historical"]["readback"]),allow_pickle=False) as actual,archive.open("xb") as file:
        np.savez_compressed(file,world_mm=actual["world"].astype(float)*1000.,faces=actual["triangles"])
    gallery = prepare_render_job(source,public/"gallery",name="holdout")
    path = public/"HOLDOUT_PAIR.json"
    save(path,{"gallery":gallery,"history_solver":pin(archive),"case":"artec","continuity_from_builder":True,
               "public_identity":pin(public/"PUBLIC.json")})
    print(pin(path))


if __name__=="__main__":
    render(ROOT/"holdout_public"/"h01")
