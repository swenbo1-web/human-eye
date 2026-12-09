"""Independently decode the published JPEG, prepared maps and rendered evidence."""
import argparse
import json
from hashlib import file_digest
from pathlib import Path

import numpy as np
from PIL import Image


JPEG = Path("D:/HumanEye/runs/M6-PLANNING-APPEARANCE-SOURCES/source_001/Map-COL.jpg")
VIEWS = ("front", "oblique")


def rgb(path):
    with Image.open(path) as image:
        assert image.mode == "RGB", (path, image.mode)
        return np.array(image, dtype=np.int16)


def actual_file(record):
    path = Path(record["path"])
    with path.open("rb") as file:
        assert file_digest(file, "sha256").hexdigest() == record["sha256"], path
    assert path.stat().st_size == record["bytes"], path
    return path


def stats(left, right, box=None):
    assert left.shape == right.shape
    delta = np.abs(left-right).max(axis=-1)
    patch = delta if box is None else delta[box["y1"]:box["y2"], box["x1"]:box["x2"]]
    return dict(whole=dict(peak=int(delta.max()), any=int(np.count_nonzero(delta))),
                roi=dict(peak=int(patch.max()), any=int(np.count_nonzero(patch)),
                         ge4=int(np.count_nonzero(patch>=4)), ge16=int(np.count_nonzero(patch>=16)),
                         ge24=int(np.count_nonzero(patch>=24))))


def shared_polygon(left,right,vertices):
    quad=np.array(vertices,dtype=float)
    x,y=np.meshgrid(np.arange(left.shape[1])+.5,np.arange(left.shape[0])+.5)
    all_sides=[]
    for anchor,end in zip(quad,np.roll(quad,-1,axis=0)):
        vector=end-anchor
        distance=(vector[0]*(y-anchor[1])-vector[1]*(x-anchor[0]))/np.linalg.norm(vector)
        all_sides.append(distance)
    sides=np.array(all_sides)
    visible=np.all(sides>=2,axis=0)|np.all(sides<=-2,axis=0)
    delta=np.abs(left-right).max(axis=-1)[visible]
    assert delta.size>250
    return dict(interior_pixels=int(delta.size),different_pixels=int(np.count_nonzero(delta)),peak=int(delta.max()))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("native", type=Path)
    cli.add_argument("--delivery", type=Path)
    cli.add_argument("--report", type=Path, required=True)
    params=cli.parse_args()
    bundle = json.loads((params.root/"PUBLIC.json").read_bytes())["cases"]
    native = json.loads(params.native.read_bytes())["case"]
    healthy, positive = bundle["healthy"], bundle["texture"]
    original = rgb(JPEG)
    healthy_map = rgb(actual_file(healthy["colour_source"]["current"]["image"]))
    current_map = rgb(actual_file(positive["colour_source"]["current"]["image"]))
    assert np.array_equal(original, healthy_map)
    mask = np.argwhere(np.any(healthy_map!=current_map,axis=-1))
    private = json.loads((params.root/"private/EXPECTED_PIXELS.json").read_bytes())["damage"]
    assert {(int(x),1023-int(y)) for y,x in mask}=={(p["x"],p["y"]) for p in private}
    controls = {}
    outputs = {}
    orig = np.load(actual_file(healthy["native"]))
    for case, entry in bundle.items():
        actual = np.load(actual_file(entry["native"]))
        changed = {k:int(np.count_nonzero(actual[k]!=orig[k])) for k in actual}
        controls[case] = dict(npz_array_differences=changed, first_hits=native[case]["rays"])
        if case=="normals":
            delta=np.linalg.norm(actual["normals"]-orig["normals"],axis=-1)
            inside=np.isin(np.repeat(np.arange(len(orig["faces"])),3),entry["writable_faces"])
            controls[case]["normal_deltas"] = dict(outside_max=float(delta[~inside].max()), outside_gt_1e4=int(np.count_nonzero(delta[~inside]>1e-4)),
                                                    intended_gt_point1=int(np.count_nonzero(delta[inside]>.1)))
        for view in VIEWS:
            pair = outputs.setdefault(view,{})
            rendered=rgb(actual_file(entry["views"][view]["file"]))
            expected=rgb(actual_file(healthy["views"][view]["file"]))
            pair[case]=stats(rendered,expected,entry["coarse_boxes"][view])
            if case=="healthy":
                repeat=rgb(actual_file(native["healthy"]["repeat"][view]["file"]))
                pair["same_state_cold_render_noise"] = stats(repeat,expected,entry["coarse_boxes"][view])
            if case=="texture":
                a=rgb(actual_file(native["texture"]["closeup"][view]["file"]))
                b=rgb(actual_file(native["healthy"]["closeup"][view]["file"]))
                pair["close_texture_pixels_vs_healthy"]=stats(a,b)
    report = dict(original_jpeg_vs_common_lossless_baseline="all 3145728 RGB channels exact",
                  calibration_top_left_rgb=original[376,574].tolist(), damage_count=len(mask),
                  cases=controls, actual_rgb=outputs)
    if params.delivery is not None:
        delivery=json.loads(params.delivery.read_bytes())
        entry=bundle[delivery["case"]]
        result={}
        for view in VIEWS:
            replies=delivery["comparison"]
            a=rgb(actual_file(replies["on"][view]["file"]))
            b=rgb(actual_file(replies["off"][view]["file"]))
            c=rgb(actual_file(replies["again"][view]["file"]))
            before=rgb(actual_file(entry["views"][view]["file"]))
            yes=rgb(actual_file(healthy["views"][view]["file"]))
            assert np.array_equal(a,c) and np.array_equal(b,before), (view,stats(a,c),stats(b,before))
            box=entry["coarse_boxes"][view]
            result[view]=dict(active_restored_repeated_exact=True, inactive_original_exact=True,
                              active_vs_healthy=stats(a,yes,box), inactive_vs_healthy=stats(b,yes,box),
                              active_vs_original=stats(a,b,box))
            if delivery.get("shared_quad_pixels"):
                result[view]["shared_visible_owner"]=shared_polygon(a,b,delivery["shared_quad_pixels"][view])
            if "close" in replies:
                local=rgb(actual_file(replies["close"][view]["file"]))
                clean=rgb(actual_file(native["healthy"]["closeup"][view]["file"]))
                result[view]["close_active_vs_healthy"]=stats(local,clean)
        report["delivery_pixels"]=result
    with params.report.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")


if __name__=="__main__":
    main()
