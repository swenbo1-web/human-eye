"""Independent Blender check of the two actual user-linked files from 104."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_colour_surround_reference_100_review"))
from receipts import app_transactions
from native import blender, box_mask, checked, compare_views, digest, read, rgb
from qualify import projected, clip_cell
from cold_evidence import PILOT


def membership(data,spec,damaged,box,shape):
    h,w=shape
    uv=data["uv"].astype(float)*[w,-h]+[0,h]
    pixels=projected(data["world"][data["tri"]], spec["views"]["front"])
    allowed=set(spec["writable_faces"])-set(spec["protected_faces"])
    lo,hi=uv.min(axis=1),uv.max(axis=1)
    low=np.array([box["x1"],box["y1"]])
    high=np.array([box["x2"],box["y2"]])
    radius=1+np.array([w,h])*2.**-20
    region=np.flip(damaged,1)+.5
    active=np.flatnonzero(((hi>=region.min(axis=0)-radius)&(lo<=region.max(axis=0)+radius)).all(1))
    result=[]
    for y,x in damaged:
        centre=np.array([x,y])+.5
        candidates=active[((hi[active]>=centre-radius)&(lo[active]<=centre+radius)).all(1)]
        owners={}
        for i in candidates:
            bary=clip_cell((uv[i]-centre)/(2*radius)+.5,0,0)
            if len(bary):
                owners[int(i)]=bary @ pixels[i]
        projected_points=np.vstack(list(owners.values()))
        margin=min((projected_points-low).min(),(high-projected_points).min())
        result.append(dict(y=int(y),x=int(x),eligible=set(owners)<=allowed,faces=sorted(owners),margin=float(margin)))
    return result,None,None


def collect(key):
    slot = ROOT / "consumer/m001" / key
    replies = [json.loads(output["content"][0]["text"]) for _, _, output in app_transactions(slot)]
    assert [row["status"] for row in replies[6:]]==(["verified"] if key=="5110a957" else [])
    return slot, replies[:6]


def inspect(key, work):
    slot, (gallery, assess, preview, photos, review, saved) = collect(key)
    assert preview["preview_ref"] == photos["preview_ref"] == review["preview_ref"] == saved["preview_ref"]
    assert review["review_ref"] == saved["review_ref"]
    path, = (slot / "delivery").glob("*.blend")
    assert path == Path(saved["path"]) and digest(path) == saved["saved_sha256"]
    assert path.as_posix() in (slot / "turn_1/FINAL.txt").read_text("utf8")
    spec = read(ROOT / "source/PUBLIC.json")["cases" if key=="5110a957" else "lee"]["texture"]
    original = checked(spec["blend"])
    allowed = set(spec["writable_faces"]) - set(spec["protected_faces"])
    views = compare_views(assess)
    images = {x["role"]: checked(x) for x in photos["originals_delivery"]["files"]}
    predictions = {x["role"]: checked(x) for x in assess["surround_reference"]["originals_delivery"]["files"]}
    select = assess["selection"]["box"]
    blender(HERE / "cold_linear.py", dict(source=str(original), trial=str(path), allowed=sorted(allowed)), work)
    cold = read(work / "cold.json")
    source = rgb(checked(spec["colour_source"]["current"]["image"]))
    target = rgb(checked(spec["colour_source"]["reference"]["image"]))
    cells = np.argwhere((source != target).any(axis=2))
    materials = list(cold["native_slot_sources"].values())
    assert all(np.array_equal(rgb(work / (r["original"] + ".png")), source) for r in materials)
    fixed, = [rgb(work / (r["correction"] + ".png")) for r in materials if "correction" in r]
    change = (source != fixed).any(axis=2)
    assert np.array_equal(fixed, target)
    restored = {tuple(reversed(x["texel_top_left"])): set(x["native_faces"]) for x in assess["footprint"]["proposed"]}
    assert set(restored) == set(map(tuple, np.argwhere(change)))
    assert len(restored) == 197 and len(cells) == 197
    assert set.union(*restored.values()) == set(cold["material_slot_changed_faces"]) <= allowed
    with np.load(work / "mesh.npz", allow_pickle=False) as mesh:
        m = mesh["world"]
        xyz = mesh["xyz"].astype(float) @ m[:3,:3].T + m[:3,3]
        grid, _, _ = membership(dict(world=xyz, uv=mesh["uv"], tri=mesh["faces"]), spec, cells, select, source.shape[:2])
        outside = np.ones(len(mesh["slots"]), dtype=bool)
        outside[sorted(allowed)] = False
        assert np.array_equal(mesh["slots"][outside], mesh["source_slots"][outside])
    actual = [x for x in grid if change[x["y"],x["x"]]]
    assert len(actual) == len(restored)
    assert all(x["eligible"] and set(x["faces"]) == restored[x["y"],x["x"]] for x in actual)
    assert set.union(*(set(x["faces"]) for x in actual)) == set(cold["material_slot_changed_faces"])
    margin = min(x["margin"] for x in actual)
    assert margin >= 2
    for role, prefix in (("front", "front"), ("oblique", "target_angle")):
        off, on, again = (rgb(work / f"{s}_{role}.png") for s in ("off", "on", "back_on"))
        assert np.array_equal(off, rgb(checked(spec["views"][role]["file"]))) and np.array_equal(on, again)
        for tag, state, data in (("before","source",off),("preview","candidate",on)):
            published = images[prefix+"_"+tag]
            assert published.read_bytes() == predictions[role+"_"+state].read_bytes()
            assert np.array_equal(data, rgb(published))
        ref = rgb(predictions[role+"_registered_reference"])
        health = read(ROOT / "source/PUBLIC.json")["cases" if key=="5110a957" else "lee"]["healthy"]
        assert np.array_equal(ref, rgb(checked(health["views"][role]["file"])))
        assert np.array_equal(on,ref)
        views[role]["changed_channels"] = int((on != off).sum())
        if role == "front":
            outer = ~box_mask(off.shape[:2], select)
            views[role]["outside_changed_channels"] = int((on[outer] != off[outer]).sum())
    job = dict(file=str(path), object=spec["object_name"], camera=spec["views"]["front"],
               owners=cold["material_slot_changed_faces"])
    blender(PILOT / "optics.py", job, work)
    masks = {}
    for mode in ("studio","zero_bounces","visible_colour"):
        a,b = (rgb(work / f"{mode}_{state}.png") for state in ("source","restored"))
        if mode == "studio":
            assert np.array_equal(a,rgb(images["front_before"])) and np.array_equal(b,rgb(images["front_preview"]))
        delta = (a != b).any(axis=2)
        masks[mode] = dict(inside=int(delta[~outer].sum()),outside=int(delta[outer].sum()))
        assert masks[mode]["outside"] == ((23 if key=="5110a957" else 421) if mode=="studio" else 0)
    assert digest(path) == saved["saved_sha256"] and original == checked(spec["blend"])
    return dict(sha256=saved["saved_sha256"], file=path.as_posix(), selection=select, mesh=cold["geometry"],
                changed_faces=cold["material_slot_changed_faces"], outside_permitted_faces=int(outside.sum()),
                texels=len(restored), untouched_yx=np.argwhere((fixed!=target).any(axis=2)).tolist(),
                correction_rgb_sha256=sha256(fixed.tobytes()).hexdigest(), inset_px=margin,
                ordinary_photos_and_predictions_identical=4, views=views, lighting_controls=masks)


def main():
    results = {}
    for label in ("5110a957","5f24c257"):
        with TemporaryDirectory(prefix="m6-104-reopen-") as tmp:
            results[label] = inspect(label, Path(tmp))
        print(label,results[label]["sha256"],flush=True)
    old = read(HERE.parent / "m6_colour_file_delivery_103_review/COLD.json")
    for old_slot, new in zip(("7a724b82","d7238815"), results.values()):
        assert old[old_slot]["mesh"] == new["mesh"]
        assert not new["untouched_yx"]
    (HERE / "COLD.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf8",newline="\n")


if __name__ == "__main__":
    main()
