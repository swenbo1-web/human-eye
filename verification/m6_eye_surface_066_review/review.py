"""Audit M6-066. Run with --reopen to repeat the five read-only Blender checks."""

import argparse
import base64
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066"
SCORE = ROOT / "independent/score_all_002"
OTHER_EYE = RUNS / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048"
PINS = {"vision/candidate_001": "b17e11460575e596faec3fc0a2103582b6512e99",
        "repair_002": "6cb9eb3d7d775298269a8d9ecc50b0e0ce7a7874",
        "repair_003": "5aad1931c47dfc300a722cfaf08ced9fbd0a0efd"}


def read(p):
    return json.loads(p.read_bytes())


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def seal():
    manifest = ROOT / "RAW_INVENTORY.json"
    sha = digest(manifest)
    assert sha == "503274cadfa344bab3e8ee3c88c3fb6cc225cbfdbf46ebf1edfc0d98822f9354"
    names = set()
    total = 0
    for entry in read(manifest)["files"]:
        p = (ROOT / entry["relative"]).resolve()
        assert p.is_relative_to(ROOT) and p == Path(entry["path"]).resolve() and p not in names
        assert p.stat().st_size == entry["bytes"] and digest(p) == entry["sha256"]
        total += entry["bytes"]
        names.add(p)
    products = {}
    for lane, rev in PINS.items():
        folder = ROOT / lane
        product = read(folder / "PRODUCT.json")["product"]
        assert product["commit"] == rev
        rows = product["identity"]["source_files"]
        tree = subprocess.check_output(["git", "ls-tree", "-rz", rev], cwd=HERE.parents[1])
        files = dict((p.decode(), head.split()[-1].decode()) for head, p in
                     (s.split(b"\t", 1) for s in tree.rstrip(b"\0").split(b"\0")))
        for row in rows:
            data = (folder / "src" / row["path"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == row["sha256"]
            assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == files[row["path"]]
        products[lane] = {"revision": rev, "verified_source_files": len(rows)}
    return {"raw_files": len(names), "raw_bytes": total, "manifest_sha256": sha, "products": products}


def new_native_readbacks():
    results = {}
    normal = read(ROOT / "fixtures/frozen_002/inputs/PUBLIC.json")["lanes"]["face_normal"]["asset"]
    for case in ("face_normal", "s01", "s02", "s03", "s04"):
        source = Path(normal["path"]) if case == "face_normal" else ROOT / f"vision/rasters/physical_003/{case}/scene.blend"
        start = digest(source)
        with tempfile.TemporaryDirectory(prefix="m6-reviewed-") as d:
            args = ["D:/Tools/blender5.2/blender.exe", "-b", "--factory-startup", "--disable-autoexec", str(source),
                    "--python-exit-code", "1", "--python", str(HERE / "native_check.py"), "--", case]
            proc = subprocess.run(args, cwd=d, capture_output=True, check=True, timeout=60,
                                  creationflags=subprocess.CREATE_NO_WINDOW,
                                  env={**os.environ, "BLENDER_USER_RESOURCES": d, "PYTHONDONTWRITEBYTECODE": "1"})
            results[case], = [json.loads(line.split(b"=", 1)[1]) for line in proc.stdout.splitlines()
                              if line.startswith(b"M6_REVIEW066=")]
        assert digest(source) == start
    return results


def vision(native):
    frozen = read(ROOT / "vision/private_score/freeze_001/SCORE_FREEZE.json")
    rows = {}
    for case in frozen["roles"]:
        slot = ROOT / f"vision/formal/compare_001/{case}"
        turn_ids = [read(slot / f"turn_{i}/TURN.json")["turn_id"] for i in (1, 2)]
        images = {k: [] for k in turn_ids}
        for line in (slot / "app_protocol/RX.jsonl").read_bytes().splitlines():
            frame = json.loads(line)
            if frame.get("method") != "rawResponseItem/completed":
                continue
            params = frame["params"]
            item = params["item"]
            parts = item.get("content") or item.get("output") or []
            if not isinstance(parts, list):
                continue
            for part in parts:
                if part.get("type") == "input_image":
                    data = base64.b64decode(part["image_url"].split(",", 1)[1], validate=True)
                    images[params["turnId"]].append(hashlib.sha256(data).hexdigest())
                elif part.get("type") == "image" and part.get("mimeType") == "image/png":
                    images[params["turnId"]].append(hashlib.sha256(base64.b64decode(part["data"])).hexdigest())
        first = ROOT / f"vision/rasters/physical_003/{case}/front.png"
        assert images[turn_ids[0]] == [digest(first)] and not images[turn_ids[1]]
        masks = frozen["masks"][case]
        with Image.open(masks["path"]["path"]) as im:
            mask = np.asarray(im) > 0
        mask &= np.load(masks["first_hit_skin_mask"]["path"])
        yy, xx = np.where(mask)
        height, width = mask.shape
        with Image.open(first) as im:
            assert im.size == (width, height) == (700, 700)
        final = (slot / "turn_1/FINAL.txt").read_text(encoding="utf8")
        boxes = []
        for rect in re.findall(r"\[\s*([\d.,，\s]+?)\s*\]", final):
            terms = re.split(r"\s*[,，]\s*", rect.strip())
            if len(terms) != 4:
                continue
            a, b, c, d = map(float, terms)
            x0, y0, x1, y1 = math.floor(a*width), math.floor(b*height), math.ceil(c*width), math.ceil(d*height)
            dx = np.maximum.reduce([x0-xx, xx-(x1-1), np.zeros_like(xx)])
            dy = np.maximum.reduce([y0-yy, yy-(y1-1), np.zeros_like(yy)])
            boxes.append({"box": [x0,y0,x1,y1], "overlap_pixels": int(mask[y0:y1,x0:x1].sum()),
                          "nearest_pixel_center_distance": float(np.hypot(dx,dy).min()) if len(xx) else None})
        combined = read(slot / "COMBINED_BUSINESS_ATTEMPTS.json")
        refused = combined["unbound_or_duplicate_relay_requests"]
        assert all(z["reason"] == "unbound_execution" and not z["admitted"] and z["wire_sent_ns"] is None for z in refused)
        assert all(not probe["original_got_witness"] and len(probe["verified_options"]) == 1 for probe in native[case])
        rows[case] = {"first_image_sha256": digest(first), "first_nominations": boxes, "verified_pixels": len(xx),
                      "support_pixel_dimensions": [int(xx.max()-xx.min()+1), int(yy.max()-yy.min()+1)] if len(xx) else None,
                      "followup_not_forwarded": len(refused), "followup_images_in_model": 0}
    wide = read(ROOT / "vision/rasters/physical_003/s01/JOB.json")
    registered = read(OTHER_EYE / "visual/front_registered_001/before/RENDERED.json")["images"]["front_material"]
    assert digest(Path(registered["file"]["path"])) == registered["file"]["sha256"]
    return {"cases": rows, "wind_7mm_nominal_px_across_image_plane": {
        "tested_066": wide["size"]*.007/wide["front"]["scale"],
        "available_048_direct_render": registered["resolution"][0]*.007/registered["scale"]},
        "independent_verified_triangle_max_closure_mm": max(probe["verified_options"][0]["closure_mm"]
        for case in rows for probe in native[case])}


def above_area(area, levels, limit):
    lo, mid, hi = np.sort(levels, axis=1).T
    fraction = (lo >= limit).astype(float)
    lower = (lo < limit) & (limit < mid)
    upper = (mid <= limit) & (limit < hi) & (lo < limit)
    fraction[lower] = 1 - (limit-lo[lower])**2/((mid[lower]-lo[lower])*(hi[lower]-lo[lower]))
    fraction[upper] = (hi[upper]-limit)**2/((hi[upper]-mid[upper])*(hi[upper]-lo[upper]))
    return float(area @ fraction)


def face(native):
    lanes = read(ROOT / "fixtures/frozen_002/inputs/PUBLIC.json")["lanes"]
    normal_ids = set(native["face_normal"]["changed_ids"])
    summary = {}
    with np.load(SCORE / "private_healthy/NATIVE.npz") as ref:
        truth, faces, loops = ref["world"], ref["faces"], ref["loops"]
    healthy_fit = read(ROOT / "ordinary/physical_002/face_normal/geometry/PREVIEW.json")["value"]["surface_estimate"]["fit"]
    for case in ("face_tight","face_wide"):
        lane = ROOT / f"ordinary/physical_002/{case}/geometry"
        reg = read(Path(lanes[case]["registration"]["path"]))
        with np.load(SCORE / f"before_{case}/NATIVE.npz") as old, np.load(lane / "native_evaluation/NATIVE.npz") as new:
            assert np.array_equal(faces, new["faces"]) and np.array_equal(loops, new["loops"])
            assert np.array_equal(old["points"], new["off_points"])
            before, after = old["world"], new["world"]
            moved = np.any(old["points"] != new["points"], axis=1)
        mm = reg["units_m"]*1000
        displacement = np.linalg.norm(after-before, axis=1)*mm
        actual_damage = np.linalg.norm(truth-before, axis=1)*mm > .001
        assert not moved[np.concatenate(list(reg["hard_regions"].values()))].any()
        assert not moved[~np.isin(np.arange(len(before)),reg["transition_vertices"])].any()
        region = actual_damage[faces].any(axis=1) & ~np.isin(faces,reg["source_vertices"]).any(axis=1)
        triangles = faces[region]
        corners = truth[triangles]*mm
        areas = .5*np.linalg.norm(np.cross(corners[:,1]-corners[:,0], corners[:,2]-corners[:,0]),axis=1)
        measures = []
        for state in (before,after):
            z = ((state-truth) @ np.asarray(reg["view_direction_outward"])*mm)[triangles]
            mean_square = (np.square(z.sum(axis=1)) + np.square(z).sum(axis=1))/12
            measures.append({"rms_mm":float(np.sqrt(np.average(mean_square,weights=areas))),
                             "inward_area_mm2":above_area(areas,-z,.15),"overfill_area_mm2":above_area(areas,z,.15)})
        reference = next(row["score"]["area_score"]["all_damage_incident_unmarked"] for row in
                         read(SCORE / "SCORES.json")["scores"] if row["case"]==case and row["status"]=="saved_verified")
        for key, m in zip(("before","after"),measures,strict=True):
            assert np.allclose(list(m.values()), [reference[key][k] for k in
                               ("depth_rms_mm","still_inward_area_mm2","outward_overshoot_area_mm2")],rtol=0,atol=1e-8)
        fit = read(lane / "PREVIEW.json")["value"]["surface_estimate"]["fit"]
        actual_ids = set(np.flatnonzero(moved).tolist())
        summary[case] = {"moved":len(actual_ids),"same_points_moved_on_uninjured_original":len(normal_ids & actual_ids),
                         "originally_within_0p001mm_moved":int(np.sum(moved & ~actual_damage)),
                         "of_these_above_0p15mm":int(np.sum((displacement>.15) & ~actual_damage)),
                         "operating_fit_identical_to_healthy":fit==healthy_fit,
                         "native_area_stats_before_after":measures}
    return {"normal_moved":len(normal_ids),"normal_peak_mm":native["face_normal"]["max_displacement_mm"],
            "normal_two_target_estimates_disagreement_rms_mm":healthy_fit["target_method_disagreement_rms_mm"],
            "cases":summary}


def wind():
    registration = read(OTHER_EYE / "registration/BASE_POINTS.json")
    catalog = read(ROOT / "geometry/private_scoring/ACTUAL_WIND_SCORE_001.json")["by_stage"]
    indexes = {"original":SCORE / "before_wind/NATIVE.npz", "archived_052":SCORE / "existing_052/NATIVE.npz"}
    indexes.update({k:ROOT / f"ordinary/physical_003/wind/{k}/native_evaluation/NATIVE.npz" for k in ("geometry","learned")})
    results = {}
    with np.load(indexes["original"]) as original:
        source, polygons = original["world"], original["faces"]
    for stage, p in indexes.items():
        with np.load(p) as data:
            assert np.array_equal(polygons,data["faces"])
            current = data["world"]
            if stage in ("geometry","learned"):
                assert np.array_equal(source,data["off_world"])
        residuals = {}
        for eye, rows in registration.items():
            if eye not in ("target","reference"):
                continue
            v = np.full((len(rows),len(rows[0])),np.nan)
            for y, row in enumerate(rows):
                for x, site in enumerate(row):
                    if site["status"] == "measured" and site["front"]["owner"]=="subject":
                        hit = site["front"]
                        v[y,x] = 1000 * (np.asarray(hit["barycentric"]) @ current[polygons[hit["row"]],0])
            u = np.linspace(0,1,v.shape[1])
            residuals[eye] = v - (v[:,:1]*(1-u)+v[:,-1:]*u)
        paired = residuals["reference"] - residuals["target"]
        joint_rms = float(np.sqrt(np.nanmean(np.square(paired))))
        center = float(paired[paired.shape[0]//2, paired.shape[1]//2])
        assert abs(joint_rms-catalog[stage]["local_fixed_alignment_axial_rms_mm"])<1e-9
        assert abs(center+catalog[stage]["center_target_minus_reference_mm"])<1e-9
        results[stage] = {"center_gap_mm":center,"common_rms_mm":joint_rms,"comparable":int(np.isfinite(paired).sum())}
    return results


def heldout():
    path = ROOT / "learning"
    model = read(path / "fit_001/MODEL.json")
    shape = tuple(model["shape"])
    yy, xx = np.meshgrid(np.linspace(-1,1,shape[0]), np.linspace(-1,1,shape[1]),indexing="ij")
    x,y = xx.ravel(),yy.ravel()
    hidden = (x/.8)**2 + (y/.78)**2 <= 1
    linear = np.column_stack((np.ones_like(x),x,y))
    quadratic = np.column_stack((linear,x*x,x*y,y*y))
    mean, modes = np.asarray(model["mean"]), np.asarray(model["modes"]).T
    combined = np.column_stack((linear,modes))
    with np.load(path / "holdout_001/SURFACES.npz") as dataset:
        assert dataset["valid"].all()
        depths = dataset["depth"].reshape(2,-1)
    items = []
    widths = read(path / "holdout_001/NATIVE.json")["conditions"]
    for target, eye in zip(depths,widths,strict=True):
        for use in (~hidden, ~hidden & ((y>=.66)|(x>=.72))):
            geometry = quadratic @ np.linalg.lstsq(quadratic[use],target[use],rcond=None)[0]
            precision = combined[use].T @ combined[use]
            precision[3:,3:] += np.eye(modes.shape[1])*(.004**2)*use.sum()
            c = np.linalg.solve(precision, combined[use].T @ (target-mean)[use])[3:].clip(-2.5,2.5)
            learned = mean+modes @ c
            learned += linear @ np.linalg.lstsq(linear[use],(target-learned)[use],rcond=None)[0]
            errors = [float(np.sqrt(np.mean((v[hidden]-target[hidden])**2))*eye["width_mm"])
                      for v in (geometry,.75*geometry+.25*learned)]
            items.append(errors)
    reported = [[r["geometry"]["rms_mm"],r["geometry_plus_learned"]["rms_mm"]] for r in read(path / "HOLDOUT_SCORE_001.json")["rows"]]
    assert np.allclose(items,reported,rtol=0,atol=1e-10)
    return {"character": "Chipow", "eyes":2,"hidden_positions_per_condition":int(hidden.sum()),
            "geometry_then_with_prior_rms_mm":items}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reopen", action="store_true")
    args = parser.parse_args()
    path = HERE / "NATIVE_READBACK.json"
    if args.reopen:
        path.write_text(json.dumps(new_native_readbacks(),indent=2,allow_nan=False)+"\n", encoding="utf8",newline="\n")
    checks = read(path)
    print(json.dumps({"integrity":seal(),"vision":vision(checks),"face":face(checks),"wind":wind(),
                      "heldout":heldout()},indent=2,allow_nan=False))
