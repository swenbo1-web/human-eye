"""Freeze optical screens before reading separately preserved scoring evidence."""
from argparse import ArgumentParser
from hashlib import file_digest
import json
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]))
from human_eye_plugin.local_refine_visible_seam_rank import rank_visible_seams


RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/image"
WIND = RUNS / "M6-PLUGIN-COARSE-EYE-CAUSE-071/wind"


def pin(file):
    path = Path(file).resolve(strict=True)
    with path.open("rb") as handle:
        digest = file_digest(handle,"sha256").hexdigest()
    return {"path":str(path),"sha256":digest,"bytes":path.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    with Path(path).open("x",encoding="utf-8") as handle:
        json.dump(value,handle,ensure_ascii=False,indent=2,allow_nan=False)
        handle.write("\n")
    return pin(path)


def checked(info):
    if pin(info["path"]) != info:
        raise ValueError(f"Frozen file changed: {info['path']}")
    return Path(info["path"])


def _image(info, dimensions):
    with Image.open(checked(info)) as opened:
        if opened.format != "PNG" or opened.size != tuple(dimensions) or opened.mode not in ("RGB","RGBA"):
            raise ValueError(f"Image dimensions or channels do not match native camera: {info['path']}")
        return np.array(opened)


def wind_public():
    registered = pin(WIND/"public/APPROVED.json")
    return {"configuration":registered,"optical_frames":{
        "current":pin(WIND/"controls_001/baseline/front.png"),
        "repeat":pin(WIND/"controls_001/repeat/front.png"),
        "normal_only":pin(WIND/"controls_002/no_custom_normal/front.png"),
        "lighting_only":pin(WIND/"controls_002/light_shift/front.png")},
        "current_oblique":pin(WIND/"controls_001/baseline/oblique.png"),
        "same_optics_and_source_control_receipts":{key:pin(WIND/phase/"ACTUAL.json") for key,phase in (
         ("current","controls_001/baseline"),("repeat","controls_001/repeat"),
         ("normal_only","controls_002/no_custom_normal"),("lighting_only","controls_002/light_shift"))}}


def independent_public(source_path, configuration):
    source = read(source_path)
    config = read(configuration)
    if source["current"] != config["asset"] or source["cameras"] != config["cameras"] or source["eyes"] != config["eyes"]:
        raise ValueError("Public optical and native registrations are different")
    names = {"current":"front","repeat":"repeat","normal_only":"normal_only","lighting_only":"light_only"}
    return {"configuration":pin(configuration),"optical_source_receipt":pin(source_path),
            "optical_frames":{key:source[field] for key,field in names.items() if field in source},
            "current_oblique":source["oblique"]}


def score_unblinded(public, pixel=None):
    started = perf_counter_ns()
    config = read(checked(public["configuration"]))
    checked(config["asset"])
    size = config["cameras"]["front"]["full_resolution"]
    shots = {key:_image(item,size) for key,item in public["optical_frames"].items()}
    current,repeat = shots.pop("current"),shots.pop("repeat")
    began = perf_counter_ns()
    trials = {"combined":rank_visible_seams(config["eyes"],current,repeat,**shots),
              "same_render":rank_visible_seams(config["eyes"],current,repeat,normal_only=repeat)}
    for key,image in shots.items():
        trials[key] = rank_visible_seams(config["eyes"],current,repeat,**{key:image})
    if pixel is not None:
        trials["specified"] = rank_visible_seams(config["eyes"],current,repeat,pixel=pixel,**shots)
    else:
        leads = trials["combined"]["candidates"]
        if leads:
            point = leads[0]["strongest_edge"][0]
            trials["specified_product_pixel_only"] = rank_visible_seams(config["eyes"],current,repeat,pixel=point,**shots)
    return {"trials":trials,"pinned_source":config["asset"],"registered_native_resolution":size,
            "decode_and_verify_ns":began-started,"all_trials_ns":perf_counter_ns()-began}


def contains(box,pixel):
    return box[0] <= pixel[0] < box[2] and box[1] <= pixel[1] < box[3]


def wind_score(prediction):
    forensic = pin(WIND/"witnesses_001/witness/ACTUAL.json")
    original = pin(WIND.parent/"ordinary/physical_005/wind/DIAGNOSE.json")
    witness = read(checked(forensic))["records"]
    original_value = read(checked(original))["value"]
    native = set(row for candidate in original_value["candidates"] for row in candidate["patch_faces"])
    results = {}
    for kind,trial in prediction["trials"].items():
        results[kind] = [{str(record["point"]["triangle"]):contains(candidate["image_box"],record["point"]["front_native_pixel"])
                          for record in witness} for candidate in trial["candidates"]]
    image = prediction["trials"]["combined"]
    shared_cap = min(image["area_budget_px2"],original_value["area_budget"]["permitted_px2"])
    actual = {key:{"projection_px":record["point"]["front_native_pixel"],
                  "071_patch":int(key) in native}
              for record in witness for key in [str(record["point"]["triangle"])]}
    return {"verification_only_not_global_truth":actual,"trial_window_witnesses":results,"original_071":original,"witnesses":forensic,
            "common_area_ceiling_px2":shared_cap,
            "original_071_selected_sampled_skin_area_px2":original_value["area_budget"]["allocated_px2"],
            "image_selected_bounding_rectangle_area_px2":image["allocated_window_area_px2"],
            "both_selected_sets_fit_smaller_ceiling":max(original_value["area_budget"]["allocated_px2"],
                                                         image["allocated_window_area_px2"]) <= shared_cap}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("name")
    cli.add_argument("--public",type=Path)
    cli.add_argument("--independent",type=Path,nargs=2,metavar=("IMAGE_SOURCES","APPROVED"))
    cli.add_argument("--wind",action="store_true")
    cli.add_argument("--pixel",type=int,nargs=2)
    args = cli.parse_args()
    dst = ROOT/args.name
    dst.mkdir(parents=True,exist_ok=False)
    if args.wind:
        public = wind_public()
    elif args.independent:
        public = independent_public(*args.independent)
    else:
        public = read(args.public)
    manifest = write(dst/"PUBLIC.json",public)
    frozen = pin(HERE/"FROZEN_METHOD.json")
    code = pin(HERE.parents[2]/"human_eye_plugin/local_refine_visible_seam_rank.py")
    ranked = score_unblinded(public,args.pixel)
    prediction = write(dst/"PREDICTIONS.json",{**ranked,"method":frozen,"product_source":code,"public":manifest})
    if args.wind:
        print(write(dst/"REVIEW.json",{"prediction":prediction,**wind_score(ranked)}))
    else:
        print(prediction)
