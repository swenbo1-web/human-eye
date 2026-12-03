"""Compare fixed native Wind studio controls without selecting detector inputs."""

from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from PIL import Image, ImageDraw

from run_wind071 import ROOT, pin, put, read


CONDITIONS = {
    "baseline": "controls_001", "repeat": "controls_001",
    "light_shift": "controls_002", "no_custom_normal": "controls_002",
    "uniform_material": "controls_002",
}
PROBES = ("light_shift", "no_custom_normal", "uniform_material")


def png(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def load_arrays(path):
    with np.load(path, allow_pickle=False) as container:
        return dict(container)


def compare(before, after, threshold):
    difference = np.abs(before.astype(np.int16) - after.astype(np.int16))
    largest_channel = difference.max(axis=2)
    return {"pixels": int(largest_channel.size), "different": int(np.count_nonzero(largest_channel)),
            "at_or_above_threshold": int(np.count_nonzero(largest_channel >= threshold)),
            "max_channel_dn": int(largest_channel.max()), "mean_abs_channel_dn": float(difference.mean())}


def native_neighbors(native):
    incidence = defaultdict(list)
    for polygon, (start, count) in enumerate(zip(native["start"], native["total"], strict=True)):
        vertices = native["corners"][start:start + count].tolist()
        for first, second in zip(vertices, vertices[1:] + vertices[:1], strict=True):
            incidence[tuple(sorted((first, second)))].append(polygon)
    return {tuple(sorted(pair)) for pair in incidence.values() if len(pair) == 2}


def knot_steps(intensity, labels, dimension):
    if dimension == "y":
        intensity, labels = intensity.T, labels.T
    # Line fits to three same-face pixel centers on either side of the half-pixel boundary.
    # Evaluate both fits at that boundary to remove a smooth local luminance slope.
    width = intensity.shape[1]
    groups = [intensity[:, j:width-5+j] for j in range(6)]
    ids = [labels[:, j:width-5+j] for j in range(6)]
    a,b,c,d,e,f = groups
    jump = ((d + e + f) - (a + b + c)) / 3 - .75 * (f - d + c - a)
    qualified = ((ids[0] == ids[1]) & (ids[1] == ids[2]) & (ids[3] == ids[4])
                 & (ids[4] == ids[5]) & (ids[2] >= 0) & (ids[3] >= 0))
    return jump, qualified, ids[2], ids[3]


def pixel_steps(images, ray, neighbors, threshold):
    results = {}
    for direction in ("x", "y"):
        steps = {factor: knot_steps(rgb @ [0.2126,0.7152,0.0722], ray["polygon"], direction)
                 for factor, rgb in images.items()}
        first, qualified, left, right = steps["baseline"]
        strong = qualified & (np.abs(first) >= threshold)
        by_class = defaultdict(list)
        materials = ray["material"] if direction == "x" else ray["material"].T
        for row, col in np.argwhere(strong):
            p, q = int(left[row,col]), int(right[row,col])
            ma, mb = int(materials[row,col+2]), int(materials[row,col+3])
            if p == q:
                kind = "same_native_polygon"
            elif ma != mb:
                kind = "different_material_slots"
            elif tuple(sorted((p,q))) in neighbors:
                kind = "same_material_shared_edge_faces"
            else:
                kind = "same_material_no_shared_edge"
            by_class[kind].append((row,col))
        records = {}
        for kind, indices in by_class.items():
            row, col = np.array(indices).T
            prior = np.abs(first[row,col])
            effects = {}
            for variant in PROBES:
                current = np.abs(steps[variant][0][row,col])
                effects[variant] = {
                    "below_threshold": int(np.count_nonzero(current < threshold)),
                    "weakened_by_at_least_two_dn": int(np.count_nonzero(prior - current >= 2)),
                    "strengthened_by_at_least_two_dn": int(np.count_nonzero(current - prior >= 2)),
                    "median_abs_step_dn": float(np.median(current)),
                }
            records[kind] = {"count":len(indices), "baseline_median_abs_step_dn":float(np.median(prior)),
                             "effects_at_same_pixels":effects}
        results[direction] = {"same_face_taps_each_side":int(qualified.sum()),
                              "strong_at_fixed_threshold":int(strong.sum()), "types":records}
    return results


def repr_groups(plan, image, rays, native, scope):
    world = native["coords"] @ native["matrix"][:3,:3].T + native["matrix"][:3,3]
    low_x,low_y,_,_ = scope
    grayscale = image @ [0.2126,0.7152,0.0722]
    picked = []
    done = set()
    for x, y0, _, y1 in plan:
        column = x - low_x
        candidates = range(max(0, y0-low_y), min(y1-low_y, image.shape[0]-1))
        jumps = sorted(candidates, key=lambda r: abs(grayscale[r,column]-grayscale[r+1,column]), reverse=True)
        for row in jumps:
            samples = []
            for dy in (0, 1):
                p = int(rays["polygon"][row+dy,column])
                point = rays["point"][row+dy,column]
                if p < 0 or p in done:
                    continue
                for triangle in np.flatnonzero(native["triangle_polygons"] == p):
                    verts = native["faces"][triangle]
                    a,b,c = world[verts]
                    beta_gamma, _, _, _ = np.linalg.lstsq(np.array([b-a,c-a]).T,point-a,rcond=None)
                    bary = np.array([1 - sum(beta_gamma), *beta_gamma])
                    reconstructed = a*bary[0] + b*bary[1] + c*bary[2]
                    error = float(np.linalg.norm(reconstructed-point)*1000)
                    if min(bary) < .01 or error >= .008:
                        continue
                    samples.append((float(min(bary)), dy, p, int(triangle), tuple(map(int,verts)), bary, reconstructed, error))
            if samples:
                _, dy, p, triangle, vertices, bary, point, error = max(samples, key=lambda r:r[0])
                done.add(p)
                picked.append({"front_native_pixel":[x,low_y+row+dy], "polygon":p,
                               "triangle":triangle, "vertices":vertices, "barycentric":bary.tolist(),
                               "world":point.tolist(), "interior_reconstruction_error_mm":error,
                               "material":int(native["slots"][p]),
                               "front_adjacent_step_dn":float(grayscale[row+1,column]-grayscale[row,column]),
                               "adjacent_front_materials":
                                   [int(rays["material"][row+dy,column]) for dy in (0,1)],
                               "source_side":"independent forensic sample of visible band"
                               })
                break
    return picked


def sheet(output, images, box):
    crops = [Image.fromarray(images[condition]).crop(tuple(box)) for condition in ("baseline",*PROBES)]
    w,h = crops[0].size
    canvas = Image.new("RGB", (2*w+30, 2*h+83), (22,24,28))
    draw = ImageDraw.Draw(canvas)
    labels = ("Current | actual appearance","Key light moved only",
              "Authored normal off only","Uniform opaque material")
    for index, (crop, label) in enumerate(zip(crops, labels, strict=True)):
        x = 10 + (w+10)*(index % 2)
        y = 26 + (h+34)*(index // 2)
        draw.text((x,y-18), label, fill="white")
        canvas.paste(crop,(x,y))
    draw.text((10,canvas.height-18), "Same native pixel scale and camera. Diagnostic windows only.", fill="white")
    with output.open("xb") as stream:
        canvas.save(stream,format="PNG")
    return pin(output)


def main():
    begin = perf_counter_ns()
    folder = ROOT/"evidence_001"
    folder.mkdir()
    plan_path = ROOT/"factor_plan_001"/"PLAN.json"
    plan = read(plan_path)
    receipts = {}
    for condition, generation in CONDITIONS.items():
        path = ROOT/generation/condition
        receipt = read(path/"CLOSED.json")
        assert receipt["status"]==0 and receipt["source_intact"] and receipt["copy_intact"]
        assert receipt["capture"] == pin(path/"ACTUAL.json")
        receipts[condition] = (receipt, read(path/"ACTUAL.json"))
    baseline = receipts["baseline"][1]
    native = load_arrays(baseline["native"]["path"])
    areas, pictures, references = {}, {}, {}
    neighbors = native_neighbors(native)
    noise = {}
    witness = []
    for view, archived in plan["prior_same_camera_originals"].items():
        assert pin(archived["path"])==archived
        full = {}
        for condition, (_, actual) in receipts.items():
            if view in actual["images"]:
                assert baseline["camera"][view] == actual["camera"][view]
                full[condition] = png(actual["images"][view]["png"]["path"])
        references[view] = compare(full["baseline"],png(archived["path"]),1)
        noise[view] = compare(full["baseline"],full["repeat"],1)
        if view not in plan["windows"]:
            continue
        areas[view] = {}
        for area, box in plan["windows"][view].items():
            x0,y0,x1,y1 = box
            window = {k: rgb[y0:y1,x0:x1] for k,rgb in full.items()}
            ray = load_arrays(baseline["rays"][view][area]["capture"]["path"])
            front_material = ray["material"]
            behind = ray["behind_material"]
            counts = Counter(map(int,front_material.flat))
            counts["other_foreground_object"] = int(np.count_nonzero(ray["polygon"] == -2))
            counts["no_geometric_hit"] = int(np.count_nonzero(ray["polygon"] == -1))
            secondary = (behind >= 0) & (front_material >= 0) & (front_material != behind)
            gaps = ray["gap_mm"][secondary]
            areas[view][area] = {"bounds":box, "first_geometric_slots":dict(counts),
                                 "other_material_behind_count":int(secondary.sum()),
                                 "different_material_front_back_pairs":{f"{a}->{b}": n for (a,b),n in
                                     Counter(zip(map(int,front_material[secondary]),map(int,behind[secondary]),strict=True)).items()},
                                 "different_material_gap_mm":None if not len(gaps) else
                                     list(map(float,np.quantile(gaps,[0,.5,1]))),
                                 "appearance_factor_differences":{condition:compare(window["baseline"],window[condition],
                                                                     plan["factor_pixel_threshold_dn"])
                                                                  for condition in PROBES},
                                 "strong_local_steps":pixel_steps(window,ray,neighbors,plan["visual_strong_step_dn"])}
            if area == "visible_band":
                pictures[view] = sheet(folder/f"{view}_band_compare.png",full,box)
                if view == "front":
                    witness = repr_groups(plan["segments"][view],window["baseline"],ray,native,box)
    record = {"frozen_plan":pin(plan_path), "source":plan["source"],
              "detector_registration":plan["approved"], "same_state_repeat":noise,
              "historical_originals_rgb_compare":references, "read_only_raster_diagnostics":areas,
              "diagnostic_sheets":pictures, "front_source_witness_candidates":witness,
              "material_snapshot":baseline["material_snapshot"],
              "factors":{condition:receipt for condition,(receipt,actual) in receipts.items()},
              "failed_first_light_receipt":pin(ROOT/"controls_001/light_shift/CLOSED.json"),
              "private_originals":{view:base["png"] for view,base in baseline["images"].items()},
              "seconds":(perf_counter_ns()-begin)/1e9}
    put(folder/"RESULTS.json",record)
    print(folder/"RESULTS.json",flush=True)


if __name__ == "__main__":
    main()
