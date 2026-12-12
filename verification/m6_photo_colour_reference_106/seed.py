"""Offline retrospective on 105. Run python -B seed.py --freeze, then --score.

No Blender call or image write. The freeze contains all input texels and every
delta required to reproduce the proposals. Only scoring opens the healthy PNG.
"""
from hashlib import sha256
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
OUT = Path(__file__).with_name("SEED.json")
METHODS = ["first_105", "screened_105", "uniform_median", "edge_limited_median"]
NAMES = ["artec", "lee", "holdout"]
NEIGHBOURS = ((-1,0), (1,0), (0,-1), (0,1))
INDEX = ROOT / "RAW_INVENTORY.json"
INDEX_HASH = "4bcff57709abda48dda2cf83c77b1489b81362f750f1b2cdf62d38f1f584bcd5"


def require(ok, context):
    if not ok:
        raise ValueError(context)


def digest(path):
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


require(digest(INDEX) == INDEX_HASH, INDEX)
PINS = {row["relative"]:row["sha256"] for row in json.loads(INDEX.read_bytes())["files"]}


def checked(name):
    file = ROOT/name
    require(digest(file) == PINS[file.relative_to(ROOT).as_posix()], name)
    return file


def read(name):
    return json.loads(checked(name).read_bytes())


def rgb(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def xy_set(mask):
    return {(int(x), int(y)) for y, x in np.argwhere(mask)}


def freeze_one(name):
    key = "TEST_LOCK.json" if name=="holdout" else "B_LOCK.json"
    all_outputs = read(key)["outputs"][name]
    lock = all_outputs.get("final", all_outputs)
    forecast = checked(lock["forecast"])
    require(digest(forecast) == lock["sha256"], forecast)
    fp = read(forecast)["value"]["footprint"]
    eligible = {tuple(row["texel_top_left"]) for row in fp["proposed"]}
    removed = {tuple(row["texel_top_left"]) for row in fp["retained"]
               if row["reason"] == "photo_regression_support"}
    require(eligible == set(map(tuple, lock["proposed"])) and removed == set(map(tuple, lock["exclusion"])), key)
    candidates = eligible | removed
    if "first" in all_outputs:
        require(candidates == set(map(tuple, all_outputs["first"]["proposed"])), name)
    doc = read("source/HOLDOUT.json" if name=="holdout" else "source/PUBLIC_002.json")
    entry = doc["cases" if name=="artec" else "lee"]["texture"]
    pin = entry["colour_source"]["current"]["image"]
    source = rgb(checked(pin["path"]))
    raws = {}
    for file in (forecast.parent/"delivery/.local_refine_views").glob("*/eligible-colour.png"):
        image = rgb(checked(file))
        selected = xy_set(np.any(source!=image,axis=2))
        require(selected in (eligible, candidates), "unexpected trial")
        raws[len(selected)] = (image, file)
    require(len(raws)==2, "missing public prediction")
    points = sorted(candidates)
    idx = tuple(np.array(points)[:,::-1].T)
    start = source[idx].astype(np.int16)
    first, final = [raws[n][0][idx]-start for n in (len(candidates),len(eligible))]
    require(np.all((final==0)|(final==first)), "dose mismatch")
    # Include zeros. Truncation at the half step is always toward zero.
    median = np.trunc(np.median(first, axis=0)).astype(np.int16)
    step = np.broadcast_to(median, first.shape)
    limited = step.copy()
    boundary = 0
    for i,(x,y) in enumerate(points):
        outside = [source[y+dy,x+dx] for dx,dy in NEIGHBOURS if (x+dx,y+dy) not in candidates
                   and 0<=x+dx<source.shape[1] and 0<=y+dy<source.shape[0]]
        if outside:
            boundary += 1
            delta = np.median(np.array(outside)-start[i],axis=0)
            limited[i] = np.sign(median)*np.clip(np.sign(median)*delta,0,np.abs(median))
    deltas = {}
    for method, array in zip(METHODS,(first, final, step, limited),strict=True):
        deltas[method] = (np.clip(start+array,0,255)-start).tolist()
    return {"lock":key,"forecast_sha256":digest(forecast),"current":pin,
            "first_image_sha256":digest(raws[len(candidates)][1]), "screened_image_sha256":digest(raws[len(eligible)][1]),
            "proposed_before_native_check":lock["initial"],"eligible":len(candidates),"boundary":boundary,
            "removed_by_original_light_check":len(removed),"median_delta_rgb":median.tolist(),
            "columns":["x","y","current_rgb",*METHODS],
            "rows":[[x,y,start[i].tolist(),*[deltas[m][i] for m in METHODS]] for i,(x,y) in enumerate(points)]}


def freeze():
    return {"context":"All three are known 105 examples. No new or blinded holdout.",
            "basis":"First eligible Linear footprints only. Removed light regressions are reintroduced only as offline numbers. Native denials remain excluded.",
            "uniform_median":"Per channel signed median of first candidate deltas including zeros, truncated toward zero, applied on the original eligible set.",
            "edge_limited_median":"At the eligible boundary clamp each signed median by the same-direction median difference to current outside four-neighbours. A 2D atlas-only probe with no surface continuity assumption.",
            "inventory":INDEX_HASH, "inputs":{name:freeze_one(name) for name in NAMES}}


def lock_hash(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def score_one(name, item):
    # This function is called only after the on-disk proposal has passed its checksum.
    extra = read("fixture/D_"+name+"_001/DIAGNOSTIC.json")
    clean = extra["private_scoring"]["private_sources"]["clean"]
    require(digest(Path(clean["path"])) == clean["sha256"], name)
    truth = rgb(Path(clean["path"]))
    source = rgb(checked(item["current"]["path"]))
    rows = item["rows"]
    cells = [tuple(r[:2]) for r in rows]
    change = np.asarray([r[3:] for r in rows],dtype=np.int16)
    damaged = xy_set(np.any(source!=truth,axis=2))
    all_points = sorted(damaged | set(cells))
    lookup = {p:i for i,p in enumerate(all_points)}
    idx = tuple(np.asarray(all_points)[:,::-1].T)
    initial = source[idx].astype(np.int16)
    target = truth[idx].astype(np.int16)
    eligible = [lookup[p] for p in cells]
    require(initial[eligible].tolist()==[r[2] for r in rows], "source changed")
    h,w,_ = truth.shape
    edges = {tuple(sorted(((x,y),(x+dx,y+dy)))) for x,y in all_points for dx,dy in NEIGHBOURS
             if 0<=x+dx<w and 0<=y+dy<h}
    left,right = np.array([[lookup.get(p,-1) for p in pair] for pair in sorted(edges)]).T
    def levels(array):
        diff = np.vstack((array-target,np.zeros(3,dtype=np.int16)))
        return np.abs(diff[left]-diff[right]).sum(1)
    original_grad = levels(initial)
    original_error = np.abs(initial-target)
    total = int(original_error.sum())
    scores = {}
    for j,method in enumerate(METHODS):
        updated = initial.copy()
        updated[eligible] += change[:,j]
        error = np.abs(updated-target)
        active = np.any(initial!=updated,axis=1)
        require(np.all((updated>=0)&(updated<=255)), "range")
        grad = levels(updated)
        residual = int(error.sum())
        scores[method] = {
            "edited":int(active.sum()), "normal_edited":int((active & (original_error==0).all(1)).sum()),
            "added_nonzero_channels_vs_first":int(((change[:,j]!=0)&(change[:,0]==0)).sum()),
            "worsened_channels":int((error>original_error).sum()),
            "worsened_texels_any_channel":int((error>original_error).any(1).sum()),
            "exactly_recovered":int((active & (error==0).all(1)).sum()),
            "residual_l1":residual, "l1_reduction_pct":100*(total-residual)/total,
            "gradient_error_l1":int(grad.sum()), "gradient_error_change":int(grad.sum()-original_grad.sum()),
            "worse_edges":int((grad>original_grad).sum()), "better_edges":int((grad<original_grad).sum()),
            "maximum_gradient_error_increase":int((grad-original_grad).max()),
        }
    require(scores["screened_105"]["residual_l1"]==extra["atlas"]["after_l1"], "105 baseline")
    return {"damaged":len(damaged),"clean_sha256":clean["sha256"],"source_l1":total,
            "source_gradient_error_l1":int(original_grad.sum()),"edges":len(edges),"scores":scores}


def main():
    parser = argparse.ArgumentParser()
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--freeze", action="store_true")
    actions.add_argument("--score", action="store_true")
    opts = parser.parse_args()
    proposal = freeze()
    signature = lock_hash(proposal)
    if OUT.exists():
        result = json.loads(OUT.read_bytes())
        require(result["frozen_sha256"]==signature==lock_hash(result["frozen"]), "frozen proposal mismatch")
    else:
        require(opts.freeze, "run --freeze first")
        result = {"frozen_sha256":signature,"frozen":proposal}
    if opts.score:
        result["scores"] = {k:score_one(k,result["frozen"]["inputs"][k]) for k in NAMES}
        result["limits"] = "Full atlas RGB8 residual and horizontal/vertical gradient error. No rendering, appearance, indirect light, surface adjacency, trial or writing qualification."
    if not OUT.exists() or opts.score:
        OUT.write_bytes((json.dumps(result,ensure_ascii=False,separators=(",",":"))+"\n").encode())
    print(signature,digest(OUT))


if __name__=="__main__":
    main()
