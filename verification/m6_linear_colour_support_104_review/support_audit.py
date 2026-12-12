"""Independent UV/mesh audit on the retained 104 files. Run with python -B.

A centre/rectangle SAT from the preflight supplies one answer. Enumerating the
vertices of the constraint polytope in barycentric space supplies a second.
Only sealed existing data are read. No renderer or plugin is started.
"""
from collections import defaultdict
from fractions import Fraction as Q
from hashlib import sha256
import importlib.util
from itertools import combinations
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("preflight", HERE.parent / "m6_linear_colour_support_104" / "support.py")
pre = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pre)
check = pre.check
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104")
INVENTORY = "0e3ac1e712996953f5500cea6c676377ce8e257353d67eaa49714d6aa1754256"
B = "709826eadde712f6d6e927b5d9ac8aee2675c096"
GUARD = Q(1, 2**20)
index = ROOT / "RAW_INVENTORY.json"
check(pre.digest(index) == INVENTORY, "inventory")
pins = {r["relative"]: r for r in json.loads(index.read_bytes())["files"]}


def path(relative):
    name = (ROOT / relative).relative_to(ROOT).as_posix()
    file = pre.verified(pins[name])
    check(file == ROOT / name, name)
    return file


def read(relative):
    return json.loads(path(relative).read_bytes())


def sources():
    source = read("product_B/PRODUCT.json")["product"]
    check(source["commit"] == B, "product")
    changed = subprocess.check_output(["git", "diff", "--name-only", "44c9035ea", B, "--", "human_eye_plugin"],
                                      cwd=HERE, text=True).splitlines()
    actual = {it["path"]: it["sha256"] for it in source["identity"]["source_files"]}
    for name in changed:
        contents = subprocess.check_output(["git", "show", B + ":" + name], cwd=HERE)
        check(sha256(contents).hexdigest() == actual[name], name)
    return {name: actual[name] for name in changed}


def corners(uv, cell, radius):
    # Use b0 and b1 as free variables, b2 = 1 - b0 - b1.
    # Each half-plane is a*b0 + b*b1 <= c. Include all equality cases.
    constraints = [(1, 1, 1), (-1, 0, 0), (0, -1, 0)]
    for coords, p in zip(uv.T, cell):
        u, v, origin = map(Q, coords.tolist())
        a, b, delta = u-origin, v-origin, p + Q(1, 2) - origin
        constraints.extend([(a, b, delta + radius), (-a, -b, radius - delta)])
    found = set()
    for (a, b, c), (d, e, f) in combinations(constraints, 2):
        det = a*e - b*d
        if det:
            x, y = Q(c*e-b*f, det), Q(a*f-c*d, det)
            if all(h*x + k*y <= rhs for h, k, rhs in constraints):
                found.add((x, y, 1-x-y))
    return found


def polygons(triangles, active, cells, half, margin):
    # Independent of the product's row-indexing and clipping order.
    radius = half + margin
    low, high = triangles.min(1), triangles.max(1)
    centres = np.array(cells) + 0.5
    ids = active[((high[active] >= centres.min(0)-float(radius)) &
                  (low[active] <= centres.max(0)+float(radius))).all(1)]
    parts = {}
    candidates = []
    for face in ids.tolist():
        hits = np.flatnonzero(((low[face] <= centres+float(radius)) &
                               (high[face] >= centres-float(radius))).all(1))
        for i in hits:
            cell = cells[i]
            candidates.append((cell, face))
            verts = corners(triangles[face], cell, radius)
            if verts:
                parts[cell, face] = verts
    sat = pre.support(triangles, active, cells, size=(int(margin/GUARD),)*2, radius=half)
    check(set(parts) == {(c, i) for c, (_, rows) in sat.items() for i in rows}, "SAT disagreement")
    check(len(candidates) == sum(r[0] for r in sat.values()), "candidate disagreement")
    return candidates, parts


def project(view, xyz):
    camera = np.asarray(view["world_camera"])
    local = (xyz-camera[:3, 3]) @ camera[:3, :3]
    width, height = view["full_resolution"]
    check(width == height, "camera")
    return np.column_stack((local[:, 0], -local[:, 1]))*(width/view["scale"]) + width/2


def separated(poly, tri):
    # Convex hull vertices need not be in cyclic order. All chords include all edges.
    axes = np.asarray([[u[1]-v[1], v[0]-u[0]]
                       for s in (poly, tri) for u, v in combinations(s, 2)])
    a, b = poly @ axes.T, tri @ axes.T
    return np.any((a.max(0) < b.min(0)) | (b.max(0) < a.min(0)))


def projected(case, parts, xyz):
    world = {pair: np.array(sorted(vertices), dtype=float) @ xyz[pair[1]] for pair, vertices in parts.items()}
    return {view: {pair: project(camera, points) for pair, points in world.items()}
            for view, camera in case["views"].items()}


def card_control(case, xyz, uv, by_mode):
    # Collected independent cold scene coordinates, never the proposed centre.
    blocker = np.asarray(read("fixture/OWNERS_002/foreground.json")["other_triangles"])
    results = {}
    for mode, views in by_mode.items():
        for view, projected_parts in views.items():
            camera = case["views"][view]
            card = [project(camera, clause) for clause in blocker]
            hit = [(cell, face, k) for (cell, face), poly in projected_parts.items()
                   for k, tri in enumerate(card) if not separated(poly, tri)]
            expected = [((2300, 1392), 73246, k) for k in (0, 1)] if (mode, view) == ("Linear", "front") else []
            check(hit == expected, ("card", mode, view, hit))
            results[mode + "_" + view] = {"tested_parts": len(projected_parts), "overlap": hit}
    tri = xyz[73246]
    xy = project(case["views"]["front"], tri)
    card = np.unique(blocker.reshape(-1, 3), axis=0)
    bary = np.linalg.solve(np.column_stack((xy, np.ones(3))).T,
                           np.column_stack((project(case["views"]["front"], card), np.ones(len(card)))).T).T
    depths = (card - bary @ tri) @ np.asarray(case["views"]["front"]["world_camera"])[:3, 2]
    dist = np.abs(bary @ uv[73246] - [2300.5, 1392.5])
    check(bary.min() > 0 and depths.min() > 0 and dist.max() < 1 and
          dist[:, 1].min() > 0.5 + 4096*float(GUARD), "card position")
    results.update(barycentric_min=float(bary.min()), depth_in_front_mm=[float(v*1000) for v in (depths.min(), depths.max())],
                   nearest_square_clearance_texels=float(dist[:, 1].min()-0.5-4096*float(GUARD)),
                   positive_linear_margin_texels=float(1-dist.max()))
    return results


def trace_check(name, triangles, side, parts):
    ordered = read(f"fixture/ORDER_001/{name}_Linear.json")
    exact = {(tuple(p["texel_top"]), p["face"]): {tuple(map(Q, x)) for x in p["barycentric"]}
             for p in ordered["parts"]}
    check(exact == parts, "exact guarded vertices")
    rows = read(f"fixture/TRACE_001/{name}.json")["rows"]
    trace = {(tuple(row["texel_top_left"]), row["face"]): row["rays"] for row in rows}
    check(len(rows) == len(trace) and trace.keys() == parts.keys(), "trace inventory")
    max_drift = max_bary_diff = max_weight_diff = 0.
    weights = []
    for (cell, face), rays in trace.items():
        inner = corners(triangles[face], cell, Q(1))
        check(len(inner) >= 3 and set(rays) == {"front", "oblique"}, "unresolved inner")
        intended = np.array(sorted(inner), dtype=float).mean(0) @ triangles[face]
        for reading in rays.values():
            bary = np.array(reading["barycentric"])
            check(bary.min() >= -1e-6 and abs(bary.sum()-1.) < 1e-9, "barycentric")
            tex = np.array([reading["uv"][0], 1-reading["uv"][1]])*side
            err = np.abs(tex-intended).max()/side
            check(abs(err-reading["uv_error"]) < 1e-14 and err <= float(GUARD), "drift")
            weight = np.maximum(0., 1.-np.abs(tex - cell - .5)).prod()
            check(weight > 0 and abs(weight-reading["weight"]) < 1e-11, "tap")
            weights.append(float(weight))
            max_weight_diff = max(max_weight_diff, float(abs(weight-reading["weight"])))
            max_bary_diff = max(max_bary_diff, float(np.max(np.abs(bary @ triangles[face]-tex))/side))
            max_drift = max(max_drift, float(err))
    check(max_bary_diff < 1e-12, "independent ray UV interpolation")
    return rows, {"guarded_vertices": sum(map(len, exact.values())), "paired_parts": len(rows),
                  "rays": len(weights), "minimum_weight": min(weights), "max_weight_error": max_weight_diff,
                  "max_reconstructed_uv_error": max_bary_diff, "max_uv_drift": max_drift,
                  "max_drift_over_guard": max_drift / float(GUARD)}


def samples(group, side):
    data = read(f"source/sample_check_001/{group}_RESULTS.json")
    strips = [r for r in data if r["mode"] in ("fine", "wide")]
    count = 20 if group == "cases" else 16
    check(len(strips) == count and len({(r["mode"], r["tag"], r["view"]) for r in strips}) == count, "strips")
    check(all(r["margin"] == float(GUARD)*side and r["outside_changed"] == 0 and
              r["max_outside_delta"] == 0 and r["inside_changed"] == r["inside"] for r in strips), "samples")
    def overhang(r):
        excess = np.abs(np.asarray(r["farthest_changed"]["uv"])-r["texel"]-.5)-1
        return float(np.max(excess-r["pixel_uv_half_span"])/r["margin"])
    extreme = max(strips, key=overhang)
    check(overhang(extreme) < 1, "reported farthest exceeds guard")
    rays = {r["view"]+"_"+r["mode"]: r["center_delta"] for r in data if r["tag"] == "witness"}
    if group == "cases":
        for view in ("front", "oblique"):
            check(not any(rays[view+"_Closest"]) and any(rays[view+"_Linear"]), "witness")
    return {"strip_count": len(strips), "outside_changed": 0, "outside": sum(r["outside"] for r in strips),
            "inside_changed": sum(r["inside_changed"] for r in strips),
            "uncertainty_band": sum(r["uncertainty_band"] for r in strips),
            "uncertainty_band_changed": sum(r["band_changed"] for r in strips),
            "reported_farthest_less_half_span_excess_div_guard": overhang(extreme),
            "extreme_site": [extreme[k] for k in ("view", "mode", "tag")], "sampled_witness_delta": rays}

def wire(tag):
    if tag.startswith("M_"):
        row = read(f"fixture/{tag}_001/SOURCES.json")["wire"][0]
        rx = path(row["service"]["path"])
    else:
        rx = path(next((ROOT/"engineering"/f"b_{tag}_001").glob("*/production/RX.jsonl")))
    out = {}
    with rx.open("rb") as f:
        for line in f:
            item = json.loads(line)
            block = item.get("result", {}).get("content", [{}])[0]
            if block.get("type") == "text":
                value = json.loads(block["text"])
                if value.get("status") in ("appearance_assessed", "previewed", "saved"):
                    out.setdefault(value["status"], (item["id"], value))
    return rx.relative_to(ROOT).as_posix(), out


def owner_table(rows):
    result = {tuple(r["texel_top_left"]): r["native_faces"] for r in rows}
    check(len(result) == len(rows), "duplicate")
    return result


def audited(tag, case, fixture, side, candidates, parts, images, trace, denied):
    relative, rpc = wire(tag)
    rid, assessed = rpc["appearance_assessed"]
    footprint = assessed["footprint"]
    check(footprint["candidate_cell_face_tests"] == len(candidates), "AABB")
    if "dense_scan" in footprint:
        broad = "".join(f"{f},{y},{x}\n" for f, y, x in sorted((f, side-1-y, x) for (x,y),f in candidates))
        check(sha256(broad.encode()).hexdigest() == footprint["dense_scan"]["candidate_sha256"], "ordered AABB")
    check(footprint["uv_guard_normalized"] == float(GUARD) and footprint["photo_border_guard_px"] == 2., "guards")
    owners = defaultdict(list)
    for cell, face in parts:
        owners[cell].append(face)
    expected = {c: sorted(faces) for c, faces in owners.items() if c not in denied}
    retained = {tuple(t["texel_top_left"]): t for t in footprint["retained"]}
    check(len(owners) == 197 and set(retained) == denied, (tag, "denied"))
    check(owner_table(footprint["proposed"]) == expected, (tag, "wrong face set"))
    if tag == "reduced":
        check(all(t["reason"]=="shared_with_unpermitted_face" and t["face"]==73246 for t in retained.values()), tag)
    if tag == "foreground":
        t, = retained.values()
        check(t["face"]==73246 and t["reason"]=="foreground_inside_texel_footprint" and t["view"]=="front", tag)
    if trace:
        sample = footprint["linear_sampling"]
        keep = [r for r in trace if tuple(r["texel_top_left"]) in expected]
        ray_hash = sha256(b"".join(json.dumps(r, sort_keys=True, allow_nan=False).encode() for r in keep)).hexdigest()
        check(ray_hash == sample["paired_rays_sha256"] and sample["owners"] == len(parts)
              and sample["ray_hits"] == 2*len(keep), (tag, "ray digest"))
    box = assessed["selection"]["box"]
    lo = np.array([box["x1"],box["y1"]])
    hi = np.array([box["x2"],box["y2"]])
    px = np.concatenate(list(images["front"].values()))
    room = float(np.minimum(px-lo,hi-px).min())
    check(room > 2., "photo filter")
    if "previewed" in rpc:
        preview = rpc["previewed"][1]
        check(owner_table(preview["actually_restored"]) == expected, (tag, "preview"))
    if fixture:
        job = read(f"fixture/{fixture}_001/JOB.json")
        scope = job["scope"]
        check(job["box"] == box and scope["native"]["sha256"] == case["native"]["sha256"], "job")
        permitted = set(case["writable_faces"]) - ({73246} if tag == "reduced" else set())
        check(permitted == set(scope["writable_faces"]) and scope["protected_faces"] == case["protected_faces"], tag)
        saved = rpc["saved"][1]
        cold = read(f"fixture/{fixture}_001/OUTPUT/NATIVE.json")
        check(saved["saved_sha256"] == cold["actual_readback_source"]["sha256"], "cold file")
        state = cold["physical_restoration"]
        layer, = state["per_slot_actual_delivery"]
        actual = {(x,side-1-y) for x,y in layer["actual_atlas_texels"]}
        assigned = set(layer["actual_native_assignments"])
        check(actual == set(expected) and assigned == set().union(*expected.values())
              and assigned <= permitted and not assigned.intersection(scope["protected_faces"])
              and state["interpolation"] == "Linear", (tag, "cold scope"))
    return {"wire": relative, "assess_rpc": rid, "preview_rpc": rpc.get("previewed", [None])[0],
            "save_rpc": rpc.get("saved", [None])[0], "cold_fixture": fixture,
            "owner_rows_matched": len(expected), "matched_pairs": sum(map(len, expected.values())),
            "distinct_faces": sorted(set().union(*expected.values())), "denied": sorted(denied),
            "box": box, "min_front_clearance_px": room, "after_photo_guard_px": room-2,
            "ray_sha256_verified": ray_hash if trace else None}


def run(name, group):
    old = pre.archive(list(pre.ARCHIVES)[1])("engineering/inputs/PUBLIC.json")[group]["texture"]
    case = read("source/PUBLIC.json")[group]["texture"]
    check(case["native_signatures"] == old["native_signatures"] and case["texel_interpolation"] == "Linear", "104")
    for key in ("writable_faces", "protected_faces", "uv_map", "material_slot"):
        check(old[key] == case[key], key)
    with np.load(path(case["native"]["path"]), allow_pickle=False) as data:
        for key, h in case["native_signatures"].items():
            check(sha256(data[key].tobytes()).hexdigest() == h, key)
        check(data["texel_interpolation"].item() == "Linear" and np.array_equal(data["world"], np.eye(4)), "native")
        xyz, uv = data["points"][data["faces"]], data["uv"].reshape(-1,3,2)
        active = np.flatnonzero(data["materials"] == case["material_slot"])
    imgs = []
    for key in ("current", "reference"):
        pin = case["colour_source"][key]["image"]
        check(pin["sha256"] == old["colour_source"][key]["image"]["sha256"], key)
        with Image.open(pre.verified(pin)) as image:
            imgs.append(np.asarray(image.convert("RGB")))
    y,x = np.where(np.any(imgs[0] != imgs[1], axis=2))
    cells = sorted(zip(x.tolist(),y.tolist()))
    side = imgs[0].shape[0]
    check(side == imgs[0].shape[1] and len(cells) == 197, "size")
    uv = uv.astype(float)*side
    uv[:,:,1] = side-uv[:,:,1]
    all_views, table = {}, {}
    result = {"edge": side, "source_native": case["native"]["sha256"], "strip_samples": samples(group, side)}
    for mode, r in (("Closest", Q(1,2)), ("Linear", Q(1))):
        candidates, parts = polygons(uv, active, cells, r, side*GUARD)
        images = projected(case, parts, xyz)
        clearance = {}
        for view, rows in images.items():
            points = np.concatenate(list(rows.values()))
            clearance[view] = float(np.minimum(points,1440-points).min())
            check(clearance[view] > 2., "viewport")
        result[mode] = {"candidate_pairs": len(candidates), "intersections": len(parts),
                        "minimum_viewport_clearance_px": clearance}
        all_views[mode] = images
        table[mode] = candidates, parts, images
    trace, result["trace"] = trace_check(name,uv,side,table["Linear"][1])
    before = set(table["Closest"][1])
    after = set(table["Linear"][1])
    result["new_owners"] = sorted({f for c,f in after}-{f for c,f in before})
    result["cells_gaining_owners"] = len({c for c,f in after-before})
    old_held = pre.archive(list(pre.ARCHIVES)[1])("fixture/"+("S01" if group=="cases" else "S02")+"_001/EVIDENCE.json")
    closest = "closest" if group == "cases" else "closest_lee"
    slots = {closest: audited(closest,case,None,side,*table["Closest"],None,
                              {tuple(c) for c in old_held["full_atlas"]["actual_kept"]})}
    if group == "cases":
        result["foreground"] = card_control(case,xyz,uv,all_views)
        tests = [("save","E_save",set()), ("foreground","E_fg",{(2300,1392)}),
                 ("reduced","E_reduced",{c for c,f in after if f==73246}), ("shared","E_shared",set())]
    else:
        tests = [("lee","E_lee",set())]
    tests.append(("M_"+name,"M_"+name,set()))
    for key, fixture, denied in tests:
        slots[key] = audited(key,case,fixture,side,*table["Linear"],trace,denied)
    result["production"] = slots
    return result


def main():
    out = {"commit": B, "raw_inventory_sha256": INVENTORY, "changed_sources": sources(),
           "basis": "Sealed data. All pairs checked via SAT and independent barycentric half-plane intersections.",
           "limits": "Uses retained ray observations, strip records and cold arrays. No new renderer or continuous filter bound.",
           "normalized_guard": str(GUARD), "photo_guard_px": 2, "artec": run("artec","cases"), "lee": run("lee","lee")}
    target = HERE / "SUPPORT_AUDIT.json"
    target.write_bytes((json.dumps(out, indent=2, allow_nan=False)+"\n").encode())
    print(target.name, pre.digest(target))


if __name__ == "__main__":
    main()
