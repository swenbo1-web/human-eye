"""Audit retained M6-105 ordinary results against unmodified PNGs and UVs.

Run with python -B. Requires NumPy, Pillow and the planning tree's 104
geometric audit. This reads sealed evidence only and never starts Blender.
"""
import importlib.util
import json
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "uv104", HERE.parent / "m6_linear_colour_support_104_review" / "support_audit.py")
uv104 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(uv104)
check = uv104.check
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-PHOTO-COLOUR-REFERENCE-105")
INVENTORY = "4bcff57709abda48dda2cf83c77b1489b81362f750f1b2cdf62d38f1f584bcd5"
PRODUCT = "47467a3e5fae2702d3c175e4c47f76ad36527012"
MANIFEST = ROOT / "RAW_INVENTORY.json"
check(uv104.pre.digest(MANIFEST) == INVENTORY, "inventory")
PINS = {entry["relative"]: entry for entry in json.loads(MANIFEST.read_bytes())["files"]}
VIEWS = {"front": "front_full.png", "oblique": "target_angle_full.png"}


def verify(name):
    file = ROOT / name
    entry = PINS[file.relative_to(ROOT).as_posix()]
    check(file == uv104.pre.verified(entry), file)
    return file


def read(name):
    return json.loads(verify(name).read_bytes())


def rgb(name):
    with Image.open(verify(name)) as f:
        return np.array(f.convert("RGB"))


def coordinates(mask):
    return [(int(x), int(y)) for y, x in np.argwhere(mask)]


def changed(a, b):
    return np.any(a != b, axis=2)


def atlas_stats(start, trial, healthy):
    rows = sorted(set(coordinates(changed(start, healthy))) | set(coordinates(changed(start, trial))))
    y, x = zip(*[(v, u) for u, v in rows])
    u, v, truth = (a[y, x].astype(np.int16) for a in (start, trial, healthy))
    old, new = u - truth, v - truth
    edited = (u != v).any(axis=1)
    damaged = (u != truth).any(axis=1)
    before = int(np.abs(old).sum())
    after = int(np.abs(new).sum())
    # All horizontal/vertical nearest edges with a possibly nonzero residual.
    height, width = start.shape[:2]
    edges = set()
    for i, j in rows:
        for q in ((i-1, j), (i+1, j), (i, j-1), (i, j+1)):
            if 0 <= q[0] < width and 0 <= q[1] < height:
                edges.add(tuple(sorted(((i, j), q))))
    a, b = (np.array(p)[:, ::-1].T for p in zip(*sorted(edges)))
    def diff(array):
        return array[tuple(a)].astype(np.int16) - array[tuple(b)]
    base = np.abs(diff(start) - diff(healthy)).sum(axis=1)
    current = np.abs(diff(trial) - diff(healthy)).sum(axis=1)
    left, right = (np.any(start[tuple(p)] != trial[tuple(p)], axis=1) for p in (a, b))
    boundaries = left != right
    return {
        "original_damaged": int(damaged.sum()), "edited": int(edited.sum()),
        "changed_channels_rgb": (u != v).sum(axis=0).tolist(),
        "untouched_damaged": int((damaged & ~edited).sum()),
        "normal_edited": int((edited & ~damaged).sum()),
        "restored_exactly": int((damaged & (v == truth).all(axis=1)).sum()),
        "worse_channels": int((np.abs(new) > np.abs(old)).sum()),
        "abs_error": [before, after], "reduction_pct": 100*(before-after)/before,
        "neighbour_pairs": len(edges), "gradient_abs_error": [int(base.sum()), int(current.sum())],
        "larger_error_pairs": int((current > base).sum()), "smaller_error_pairs": int((current < base).sum()),
        "edited_to_unedited_pairs": int(boundaries.sum()),
        "gradient_error_change_across_edit_boundary": int((current-base)[boundaries].sum()),
        "gradient_error_change_inside_edit": int((current-base)[left & right].sum())
    }


def supports(case, side, first):
    with np.load(verify(case["native"]["path"]), allow_pickle=False) as data:
        check(data["texel_interpolation"] == "Linear" and
              np.array_equal(data["world"], np.eye(4)), "basis")
        uv = data["uv"].reshape(-1, 3, 2).astype(float)*side
        uv[:,:,1] = side-uv[:,:,1]
        active = np.flatnonzero(data["materials"] == case["material_slot"])
        xyz = data["points"][data["faces"]]
    _, parts = uv104.polygons(uv, active, sorted(first), Fraction(1), side*uv104.GUARD)
    owners = {cell: sorted(f for key, f in parts if key == cell) for cell in first}
    check(all(owners.values()) and set().union(*owners.values()) <= set(case["writable_faces"]), "owners")
    check(not set().union(*owners.values()).intersection(case["protected_faces"]), "protected")
    rects = {}
    for name, projected in uv104.projected(case, parts, xyz).items():
        rects[name] = {}
        for cell in first:
            points = np.concatenate([projected[cell, face] for face in owners[cell]])
            rects[name][cell] = (points.min(axis=0)-2., points.max(axis=0)+2.)
    return owners, rects


def distances(boxes, xy):
    q = np.asarray(xy, dtype=float)+.5
    return {cell: float(np.maximum(lo-q, q-hi).max()) for cell, (lo,hi) in boxes.items()}


def photo_error(before, trial, target, report):
    a = np.abs(before.astype(np.int16)-target)
    b = np.abs(trial.astype(np.int16)-target)
    wrong = coordinates((b > a).any(axis=2))
    check(wrong == list(map(tuple, report["regressions_xy"])), "pixel witnesses")
    check(report["rgb_sha256"] == {k:sha256(v).hexdigest() for k,v in
          (("source",before),("candidate",trial),("registered_reference",target))}, "image identity")
    exact_channels = ((a == 0) & (b != 0)).sum()
    delta = changed(before, trial)
    return {"total_abs_error": [int(a.sum()), int(b.sum())],
            "changed_pixels": int(delta.sum()), "worse_pixels": wrong,
            "worse_channels_rgb": (b > a).sum((0,1)).tolist(),
            "lost_exact_channels": int(exact_channels),
            "lost_fully_matching_pixels": int(((a==0).all(2) & delta).sum()),
            "residual_pixels": int((b!=0).any(2).sum())}


def view_audit(view, diag, folders, report, boxes, retained):
    stem = VIEWS[view]
    initial, final = folders
    source = rgb(diag["registered"][view]["current"]["path"])
    ref = rgb(diag["registered"][view]["historical"]["path"])
    for folder in folders:
        check(np.array_equal(source, rgb(folder/"source"/stem)), "initial rerender")
    v1 = rgb(initial/"candidate"/stem)
    v2 = rgb(final/"candidate"/stem)
    scores = {}
    scores["initial"] = photo_error(source, v1, ref, report["restriction"]["initial_views"][view])
    scores["final"] = photo_error(source, v2, ref, report["views"][view])
    touched, indirect, warnings = set(), [], []
    for xy in scores["initial"]["worse_pixels"]:
        hits = {c for c, d in distances(boxes, xy).items() if d <= 0}
        touched |= hits
        if not hits:
            indirect.append([view, *xy])
    for x, y in scores["final"]["worse_pixels"]:
        gaps = distances(boxes, (x,y))
        a, b, c, d = (t[y, x].astype(np.int16) for t in (source, v1, v2, ref))
        warnings.append({"xy":[x,y], "before":a.tolist(), "first":b.tolist(), "final":c.tolist(),
                         "historical":d.tolist(), "error_delta": (abs(c-d)-abs(a-d)).tolist(),
                         "initial_bad": (x,y) in scores["initial"]["worse_pixels"],
                         "outside_all_initial_bounds_by_px_linf": min(gaps.values()),
                         "outside_final_bounds_by_px_linf": min(gaps[k] for k in retained),
                         "controls": {}})
    inside = np.ones(source.shape[:2], bool)
    if view == "front":
        rect = report["selected_photo_box"]
        inside.fill(False)
        inside[rect["y1"]:rect["y2"], rect["x1"]:rect["x2"]] = True
    predicted = np.zeros_like(inside)
    for cell in retained:
        low, high = boxes[cell]
        x0,y0 = np.ceil(low-.5).astype(int)
        x1,y1 = np.floor(high-.5).astype(int)
        predicted[y0:y1+1,x0:x1+1] = True
    scores["counterexamples"] = warnings
    for key, pair in diag["images"][view].items():
        check(key in ("original","zero_bounce","base_only"), key)
        off, on = [rgb(pair["versions"][k]["path"]) for k in ("off","on")]
        if key == "original":
            check(np.array_equal(source,off) and np.array_equal(v2,on), "independent render mismatch")
        delta = changed(off,on)
        counts = {"changed":int(delta.sum()),
                  "outside_projected_and_filter_boxes":int((delta & ~predicted).sum())}
        if view=="front":
            counts["outside_selected"] = int((delta & ~inside).sum())
        scores[key] = counts
        for row in warnings:
            x, y = row["xy"]
            row["controls"][key] = [off[y,x].tolist(),on[y,x].tolist()]
    return scores, touched, indirect


def audit(name, code):
    folder = ROOT / "engineering" / code / "texture"
    forecast = read(folder/"FORECAST.json")
    with verify(folder/"production/RX.jsonl").open("rb") as wire:
        for line in wire:
            reply = json.loads(line)
            if reply["id"] == forecast["rpc_id"]:
                break
    value = json.loads(reply["result"]["content"][0]["text"])
    check(value == forecast["value"], "service wire vs archived assessment")
    report = value["surround_reference"]
    fp = value["footprint"]
    rejection = name != "artec"
    check((value["reason"] == "one_or_more_reference_channels_would_worsen") == rejection, "decision")
    if rejection:
        check(value["read_only"] and value["writes"]==0 and value["trial_unused"] and
              not value["colour_edit_authorized"] and not list((folder/"delivery").glob("*.blend")), "unsafe state")
    check(fp["photo_border_guard_px"] == 2 and fp["uv_guard_normalized"] == float(uv104.GUARD), "margins")
    doc = read("source/HOLDOUT.json" if name=="holdout" else "source/PUBLIC_002.json")
    case = doc["cases" if name=="artec" else "lee"]["texture"]
    diag = read("fixture/D_"+name+"_001/DIAGNOSTIC.json")
    check(diag["ordinary_save_or_trial_readback"] != rejection, "diagnostic role")
    measured = read("fixture/D_"+name+"_001/OUTPUT/MEASURED.json")
    original = rgb(case["colour_source"]["current"]["image"]["path"])
    atlases = {}
    for file in (folder/"delivery/.local_refine_views").glob("*/eligible-colour.png"):
        proposal = rgb(file)
        check(np.array_equal(proposal, rgb(file.parent/"candidate/corrected-colour.png")), "packed")
        cells = set(coordinates(changed(proposal, original)))
        atlases[len(cells)] = (file.parent, proposal, cells)
    (f0, first, initial), (f1, last, retained) = [atlases[n] for n in sorted(atlases, reverse=True)]
    check(sha256(last).hexdigest() == measured["new_rgb_top_sha256"] and
          sha256(original).hexdigest() == measured["old_rgb_top_sha256"], "readback atlas")
    check(retained < initial, "contraction")
    for x,y in retained:
        check(np.array_equal(first[y,x], last[y,x]), "dose changed")
    owners, rects = supports(case, len(original), initial)
    check({c:owners[c] for c in retained} == uv104.owner_table(fp["proposed"]), "retained cells")
    views = {}
    excluded, unmatched = set(), []
    for view in VIEWS:
        stats, cuts, missed = view_audit(view, diag, (f0, f1), report, rects[view], retained)
        views[view] = stats
        excluded |= cuts
        unmatched.extend(missed)
    proof = report["restriction"]
    check(excluded == initial-retained == set(map(tuple, proof["drop_xy"])), "exclusions")
    check(sorted(unmatched) == sorted(proof["unassigned_pixels"]), "unassigned")
    clean = diag["private_scoring"]["private_sources"]["clean"]
    with Image.open(uv104.pre.verified(clean)) as f:
        truth = np.array(f.convert("RGB"))
    metrics = {k:atlas_stats(original,t,truth) for k,t in (("initial",first),("final",last))}
    check(metrics["final"]["abs_error"] == [diag["atlas"][k] for k in ("before_l1","after_l1")], "texture")
    prior = read("RESIDUAL_DIAGNOSTIC.json")[name]["atlas_neighbour_error"]
    check(metrics["final"]["gradient_abs_error"] == [prior["total_before"],prior["total_after"]], "gradients")
    return {"case":code,"rpc":forecast["rpc_id"], "reason":value["reason"],
            "proof_kind": "offline_rejected_prediction" if rejection else "saved_file_readback",
            "first_native_cells":len(initial), "removed":len(excluded), "remaining":len(retained),
            "initial_face_fragments": sum(map(len,owners.values())),
            "initial_unassigned_regressions": unmatched,
            "matching_public_wire_and_control_rgb": True, "atlas":metrics,"views":views}


def main():
    check(read("product_B2/PRODUCT.json")["product"]["commit"] == PRODUCT, "candidate")
    data = {"inventory_sha256": INVENTORY, "product": PRODUCT,
            "method":"Whole RGB8 images. Top-left pixel centres. Minimum L-infinity gap to the union of first-pass per-texel bounds with a two-pixel margin.",
            "limits":"Post-lock analysis. Camera comparisons use recorded renders. UV grid gradients are not measurements across physical seams. No assignment of an indirect effect to a specific texel.",
            "known":audit("lee","b_lee_002"), "holdout":audit("holdout","b_holdout_001"),
            "artec":audit("artec","b_artec_002")}
    file = HERE/"RESIDUAL.json"
    file.write_bytes((json.dumps(data,indent=2,allow_nan=False)+"\n").encode("utf8"))
    print(file.name,uv104.pre.digest(file))


if __name__ == "__main__":
    main()
