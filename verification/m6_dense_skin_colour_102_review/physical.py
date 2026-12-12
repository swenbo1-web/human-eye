"""Independent Blender check of the actual user-linked Artec file from 102."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-DENSE-SKIN-COLOUR-102")
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_colour_surround_reference_100_review"))
from receipts import app_transactions
from native import BASE, blender, box_mask, checked, compare_views, digest, membership, read, rgb
from cold_evidence import PILOT


def collect(key):
    slot = ROOT / "consumer/m001" / key
    replies = [json.loads(output["content"][0]["text"]) for _, _, output in app_transactions(slot)]
    return slot, replies


def inspect(key, work):
    slot, (gallery, assess, preview, photos, review, saved) = collect(key)
    assert preview["preview_ref"] == photos["preview_ref"] == review["preview_ref"] == saved["preview_ref"]
    assert review["review_ref"] == saved["review_ref"]
    path, = (slot / "delivery").glob("*.blend")
    assert path == Path(saved["path"]) and digest(path) == saved["saved_sha256"]
    assert path.as_posix() in (slot / "turn_1/FINAL.txt").read_text("utf8")
    spec = read(ROOT / "engineering/inputs/PUBLIC.json")["cases"]["texture"]
    original = checked(spec["blend"])
    allowed = set(spec["writable_faces"]) - set(spec["protected_faces"])
    q=read(HERE.parent / "m6_dense_skin_colour_102/QUALIFICATION.json")
    expected_skips={tuple(reversed(a["target"])) for a in q["reopen"]["failed_rays"]}
    assert set(q["permission"])==allowed
    strict=collect("e3a6f2fb")[1][-1]
    strict_views=compare_views(strict)
    views = compare_views(assess)
    for v in views:
        assert views[v]["rgb_sha256"]==strict_views[v]["rgb_sha256"]
    images = {x["role"]: checked(x) for x in photos["originals_delivery"]["files"]}
    predictions = {x["role"]: checked(x) for x in assess["surround_reference"]["originals_delivery"]["files"]}
    select = assess["selection"]["box"]
    blender(BASE / "cold.py", dict(source=str(original), trial=str(path), allowed=sorted(allowed)), work)
    cold = read(work / "cold.json")
    source = rgb(checked(spec["colour_source"]["current"]["image"]))
    target = rgb(checked(spec["colour_source"]["reference"]["image"]))
    cells = np.argwhere((source != target).any(axis=2))
    assert sha256(target.tobytes()).hexdigest()==q["reopen"]["decoded_sha256"]
    assert set(map(tuple,cells))=={(1386+y,2305+x) for x in range(-8,9) for y in range(-8,9) if x*x+y*y<=64}
    y,x=cells.T
    raw=target[y,x].astype(int)
    raw[:,0]+=np.where(raw[:,0]<=207,48,-48)
    raw[:,1]+=np.where(raw[:,1]>=36,-36,36)
    assert np.array_equal(raw,source[y,x])
    materials = list(cold["native_slot_sources"].values())
    assert all(np.array_equal(rgb(work / (r["original"] + ".png")), source) for r in materials)
    fixed, = [rgb(work / (r["correction"] + ".png")) for r in materials if "correction" in r]
    change = (source != fixed).any(axis=2)
    assert np.array_equal(fixed[change], target[change])
    restored = {tuple(reversed(x["texel_top_left"])): set(x["native_faces"]) for x in assess["footprint"]["proposed"]}
    assert set(restored) == set(map(tuple, np.argwhere(change)))
    assert len(restored) == 194 and len(cells) == 197
    assert set.union(*restored.values()) == set(cold["material_slot_changed_faces"]) <= allowed
    assert set(map(tuple,cells))-set(restored)==expected_skips
    assert len(cold["material_slot_changed_faces"])==17 and cold["total_faces"]==300000
    assert saved["colour_delivery"]["faces"]==cold["material_slot_changed_faces"]
    sys.path.insert(0,str(HERE.parent/"m6_dense_skin_colour_102"))
    from source import load
    origin,_,world,faces,raw_uv,mapping,_,_=load()
    assert origin==q["source"]
    expected_uv=raw_uv[mapping]
    expected_uv[:,:,1]=1-expected_uv[:,:,1]
    with np.load(work / "mesh.npz", allow_pickle=False) as mesh:
        m = mesh["world"]
        xyz = mesh["xyz"].astype(float) @ m[:3,:3].T + m[:3,3]
        assert np.array_equal(mesh["faces"],faces) and np.array_equal(mesh["uv"],expected_uv)
        assert np.max(np.abs(xyz-world))<2e-8
        grid, _, _ = membership(dict(world=xyz, uv=mesh["uv"], tri=mesh["faces"]), spec, cells, select, source.shape[:2])
        outside = np.ones(len(mesh["slots"]), dtype=bool)
        outside[sorted(allowed)] = False
        assert np.array_equal(mesh["slots"][outside], mesh["source_slots"][outside])
    actual = [x for x in grid if change[x["y"],x["x"]]]
    assert len(actual) == len(restored)
    assert all(x["eligible"] and set(x["faces"]) <= restored[x["y"],x["x"]] for x in actual)
    assert set.union(*(set(x["faces"]) for x in actual))==set(cold["material_slot_changed_faces"])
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
        health = read(ROOT / "engineering/inputs/PUBLIC.json")["cases"]["healthy"]
        assert np.array_equal(ref, rgb(checked(health["views"][role]["file"])))
        assert (np.abs(on.astype(int)-ref) <= np.abs(off.astype(int)-ref)).all()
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
        assert masks[mode]["outside"] == (29 if mode=="studio" else 0)
    assert digest(path) == saved["saved_sha256"] and original == checked(spec["blend"])
    return dict(strict_measured=strict_views,strict_box=strict["selection"]["box"], native_faces=300000, native_corners=900000, source_xy=origin["sample_uv_indices"], sha256=saved["saved_sha256"], file=path.as_posix(), selection=select, mesh=cold["geometry"],
                changed_faces=cold["material_slot_changed_faces"], outside_permitted_faces=int(outside.sum()),
                texels=len(restored), untouched_yx=np.argwhere((fixed!=target).any(axis=2)).tolist(),
                correction_rgb_sha256=sha256(fixed.tobytes()).hexdigest(), inset_px=margin,
                ordinary_photos_and_predictions_identical=4, views=views, lighting_controls=masks)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="m6-102-reopen-") as tmp:
        result=inspect("1357e946",Path(tmp))
    (HERE/"COLD.json").write_text(json.dumps(result,indent=2)+"\n", encoding="utf-8",newline="\n")
    print(result["sha256"],result["texels"],result["untouched_yx"],result["lighting_controls"])
