"""Independent floating-point projection and colour-error audit of the measured photo restriction."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")


def read(path):
    return json.loads((ROOT/path).read_bytes())


def clip(poly, axis, edge, sign):
    out = []
    for a, b in zip(poly, poly[1:]+poly[:1], strict=True):
        i, j = sign*(a[axis]-edge) >= 0, sign*(b[axis]-edge) >= 0
        if i:
            out.append(a)
        if i != j:
            out.append(a + (b-a)*((edge-a[axis])/(b[axis]-a[axis])))
    return out


def cell_bounds(key, faces, mesh, wh, error, cameras):
    corners = []
    origin = np.array([key[0]+.5, wh[1]-key[1]-.5])
    for idx in faces:
        uv = mesh["uv"][idx*3:idx*3+3]*wh
        p = list(np.column_stack([uv, mesh["points"][mesh["faces"][idx]]]))
        for axis in (0, 1):
            for sign in (1, -1):
                p = clip(p, axis, origin[axis]-sign*(1+error*wh[axis]), sign)
        assert p
        corners.extend(p)
    model = np.array(corners)[:, 2:]
    transform = mesh["world"]
    world = model @ transform[:3, :3].T + transform[:3, 3]
    for view, cam in cameras.items():
        m = np.array(cam["world_camera"])
        width, height = cam["full_resolution"]
        assert width == height
        local = (world - m[:3, 3]) @ m[:3, :3]
        pos = width*(.5 + local[:, :2]*np.array([1, -1])/cam["scale"])
        yield view, (pos.min(axis=0), pos.max(axis=0))


def view_score(row, files):
    images = {}
    for rec in files:
        p = Path(rec["path"])
        assert sha256(p.read_bytes()).hexdigest() == rec["sha256"]
        with Image.open(p) as pic:
            rgb = np.asarray(pic.convert("RGB"))
        assert sha256(rgb.tobytes()).hexdigest() == row["rgb_sha256"][rec["state"]]
        images[rec["state"]] = rgb.astype(int)
    err0, err1 = (np.abs(images[s] - images["registered_reference"]) for s in ("source", "candidate"))
    bad = np.argwhere(np.any(err1 > err0, axis=2))[:, ::-1].tolist()
    assert bad == row["regressions_xy"]
    return {"initial_rgb_abs": err0.sum((0, 1)).tolist(), "remaining_rgb_abs": err1.sum((0, 1)).tolist(),
            "reduction_pct": 100*(1-err1.sum()/err0.sum()), "worse_pixels": bad,
            "previously_exact_now_different": int((~err0.any(2) & err1.any(2)).sum())}


def replay(name, slot, photo_source):
    response = read(slot)["value"]
    fp = response["footprint"]
    sr = response["surround_reference"]
    cfg = photo_source["colour_source"]
    with Image.open(cfg["current"]["image"]["path"]) as tex:
        size = np.array(tex.size)
    with np.load(photo_source["native"]["path"], allow_pickle=False) as file:
        mesh = {k: file[k].astype(np.float64 if k != "faces" else np.int64)
                for k in ("world", "points", "uv", "faces")}
    cams = {k: img["camera"] for k, img in cfg["reference"]["photos"].items()}
    proof = sr.get("restriction")
    items = sr["originals_delivery"]["files"]
    views = {}
    for view, row in sr["views"].items():
        links = [item for item in items if item["role"].startswith(view+"_")]
        views[view] = view_score(row, links)
        if proof:
            idx = next(i for i, item in enumerate(links) if item["state"]=="candidate")
            initial = proof["initial_views"][view]
            role = "front" if view=="front" else "target_angle"
            matches = []
            for img in (ROOT/slot).parent.glob("delivery/.local_refine_views/*/candidate/"+role+"_full.png"):
                with Image.open(img) as p:
                    if sha256(p.convert("RGB").tobytes()).hexdigest()==initial["rgb_sha256"]["candidate"]:
                        matches.append(img)
            assert matches
            links[idx] = {"state":"candidate", "path":str(matches[0]), "sha256":sha256(matches[0].read_bytes()).hexdigest()}
            views[view]["pre_screen"] = view_score(initial, links)
    chosen = set(tuple(row["texel_top_left"]) for row in fp["proposed"])
    withheld = set(map(tuple, proof["drop_xy"])) if proof else set()
    assert not (chosen & withheld)
    forced = set()
    if proof:
        margin = fp["photo_border_guard_px"]
        uv = mesh["uv"].reshape(-1,3,2) * size
        lo_uv, hi_uv = uv.min(1), uv.max(1)
        for key in sorted(chosen | withheld):
            texel = np.array([key[0]+.5, size[1]-.5-key[1]])
            reach = size * fp["uv_guard_normalized"] + 1
            possible = np.flatnonzero(((lo_uv < texel+reach) & (hi_uv > texel-reach)).all(1))
            hits = []
            for face in possible:
                p = list(uv[face])
                for axis in (0, 1):
                    for sign in (1, -1):
                        p = clip(p, axis, texel[axis]-sign*reach[axis], sign)
                if p:
                    hits.append(face)
            assert hits and set(hits) <= set(photo_source["writable_faces"]) - set(photo_source["protected_faces"])
            if key in chosen:
                assert hits == next(row["native_faces"] for row in fp["proposed"] if tuple(row["texel_top_left"])==key)
            for view, (lo, hi) in cell_bounds(key, hits, mesh, size, fp["uv_guard_normalized"], cams):
                for xy in views[view]["pre_screen"]["worse_pixels"]:
                    pixel = np.array(xy) + .5
                    if np.all(pixel >= lo-margin) and np.all(pixel <= hi+margin):
                        forced.add(key)
        assert forced == withheld
    return {"path":slot, "retained_texels":len(chosen), "independent_rejections":len(forced), "views":views}


if __name__ == "__main__":
    out = argparse.ArgumentParser(description=__doc__)
    out.add_argument("destination")
    path = ROOT / out.parse_args().destination
    dev = read("B_LOCK.json")["outputs"]
    src = read("source/PUBLIC_002.json")
    rows = {name:replay(name, dev[name]["final"]["forecast"], src[key]["texture"])
            for name,key in (("artec","cases"),("lee","lee"))}
    held = read("TEST_LOCK.json")["outputs"]["holdout"]["forecast"]
    rows["holdout"] = replay("holdout", held, read("source/HOLDOUT.json")["lee"]["texture"])
    with path.open("x", encoding="utf-8") as file:
        json.dump(rows, file, indent=2)
    print(path, sha256(path.read_bytes()).hexdigest())
