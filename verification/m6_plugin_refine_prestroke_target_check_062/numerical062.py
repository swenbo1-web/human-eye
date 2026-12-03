"""Independent public evidence, true fit/arrival counters, and original brush allowance."""

import argparse
from fractions import Fraction
from hashlib import file_digest
import json
from math import fsum, inf, nextafter, ulp
from pathlib import Path
from time import perf_counter_ns

import numpy as np


RUNS = Path("D:/HumanEye/runs")
OLD = RUNS / "M6-PLUGIN-REFINE-YANYITE-PATCH-060"
NEW = RUNS / "M6-PLUGIN-REFINE-PRESTROKE-TARGET-CHECK-062"
FROZEN = OLD / "annotation_001/frozen_public"
YANYITE = "afcd55c6cfcfbe8d316417d0aa47e45628742d2dd478499c1c9b2c811414cb00"
PUBLIC_DIGEST = "9242dc49ce6c7d9526cd9005d6b5ed363b3fe9820f9bdcb5a23799b243236f05"
NATIVE_EPSILON_MM = .002
ARRIVAL_MM = .105
MODERATE_FRACTION = .12


def must(value, message):
    if not value:
        raise ValueError(message)


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "sha256": digest, "bytes": path.stat().st_size}


def read(path):
    return json.loads(Path(path).read_bytes())


def checked(record):
    path = Path(record["path"])
    actual = pin(path)
    must(actual["sha256"] == record["sha256"] and actual["bytes"] == record["bytes"], "Source changed")
    return path


def dump(path, value):
    encoded = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8") as stream:
        stream.write(encoded)


def brush(world, faces, proof):
    """Direct all-pairs shortest paths on just the actual approved graph."""
    approved = sorted(proof["transition_vertices"])
    protected = {int(v) for group in proof["hard_regions"].values() for v in group}
    must(not protected.intersection(approved), "Permission touches hard protection")
    index = {vertex: row for row, vertex in enumerate(approved)}
    path = np.full((len(approved), len(approved)), inf)
    np.fill_diagonal(path, 0.)
    edges = {tuple(sorted((int(a), int(b)))) for i, j, k in faces for a, b in ((i, j), (j, k), (k, i))}
    radius, scale = proof["max_radius_m"], proof["units_m"]
    boundary = set()
    for a, b in edges:
        if a in index and b in index:
            length = np.linalg.norm(world[a] - world[b]) * scale
            path[index[a], index[b]] = path[index[b], index[a]] = length
        elif a in index or b in index:
            boundary.add(a if a in index else b)
    for i in range(len(approved)):
        path = np.minimum(path, path[:, i:i+1] + path[i:i+1, :])
    seeds = np.asarray(proof["source_vertices"])
    starts = np.linalg.norm(world[seeds] - proof["point_world"], axis=1) * scale
    geodesic = np.min(path[:, [index[v] for v in seeds]] + starts, axis=1)
    cutoff = min(radius / 2., .0018)
    margin = np.min(path[:, [index[v] for v in boundary]], axis=1) if boundary else np.full(len(path), inf)
    t = np.minimum(geodesic / radius, 1.)
    f = np.minimum(margin / cutoff, 1.)
    values = (1. - t)**4 * (1. + 4. * t) * f**2 * (3. - 2. * f)
    return {v: float(w) for v, w in zip(approved, values, strict=True) if w > 0.}, sorted(boundary), protected


def camera_transform(camera):
    frame = np.asarray(camera["world_camera"], dtype=float)
    half = np.asarray(camera["full_resolution"], dtype=float) * .5
    factor = np.asarray([half[0], -half[1]]) * 2 / float(np.float32(camera["scale"]))
    crop = np.asarray(camera["crop"][:2])
    return frame, half, factor, crop


def optical_interval(point, goal, axis, camera):
    frame, half, factor, crop = camera_transform(camera)
    coordinate = np.linalg.solve(frame[:3, :3], point-frame[:3, 3])
    origin = coordinate[:2] * factor + half - crop
    velocity = np.linalg.solve(frame[:3, :3], axis)[:2] * factor
    windows = []
    for o, v, g in zip(origin, velocity, goal, strict=True):
        if abs(v) < 1e-9:
            must(abs(o-g) <= .5, "Source pixel disagrees with a stationary camera axis")
        else:
            windows.append(sorted(((g-o-.5)/v, (g-o+.5)/v)))
    low, high = (max(w[0] for w in windows), min(w[1] for w in windows)) if windows else (-inf, inf)
    must(low <= high, "Per-camera authored target conflict")
    return {"current_crop_xy": origin.tolist(), "pixels_per_mm":velocity.tolist(),
            "target_crop_xy":goal, "interval_mm":[x if np.isfinite(x) else None for x in (low, high)]}


def ray_hit(vertices, faces, camera, point):
    frame, _, _, _ = camera_transform(camera)
    back = frame[:3, 2].copy()
    back /= np.linalg.norm(back)
    eye = point + back * np.dot(frame[:3, 3] - point, back)
    a, b, c = vertices[faces].transpose(1,0,2)
    u, v = b-a, c-a
    h = np.cross(-back,v)
    determinant = np.sum(u*h,axis=1)
    safe = np.abs(determinant)>1e-16
    relative = eye-a
    q = np.cross(relative,u)
    ratio = np.zeros(len(faces))
    ratio[safe] = 1/determinant[safe]
    x, y, t = np.sum(relative*h,axis=1)*ratio, (q@(-back))*ratio, np.sum(q*v,axis=1)*ratio
    hit = np.flatnonzero(safe & (x>=-1e-10) & (y>=-1e-10) & (x+y<=1+1e-10) & (t>.01) & (t<8.))
    must(len(hit)>0, "No native ray hit")
    ordered = hit[np.lexsort((hit,t[hit]))]
    first = int(ordered[0])
    return {"first_source_triangle":first, "deviation_from_registered_mm":float(np.linalg.norm(eye-t[first]*back-point)*1000),
            "next_separation_mm":float(t[ordered[1]]-t[first])*1000 if len(ordered)>1 else None}


def bound(coefficients, peak_mm, total_mm):
    """A generous LP bound with exact allocation on the actual accepted masks."""
    remaining = Fraction(total_mm)
    value = Fraction(0)
    for weight in sorted(map(Fraction, coefficients),reverse=True):
        amount = min(remaining,Fraction(peak_mm))
        value += weight * amount
        remaining -= amount
    return nextafter(float(value),inf) if value else 0.


def outcomes(target_interval, upper, admitted=None):
    low, high = target_interval
    allowed = [high-ARRIVAL_MM+NATIVE_EPSILON_MM, low+ARRIVAL_MM-NATIVE_EPSILON_MM]
    return {"nominal_target_not_reached_by_any_allowed_stroke_proved":upper < low,
            "arrival_tolerance_not_reached_by_any_allowed_stroke_proved":upper < low-ARRIVAL_MM,
            "whole_interval_guarantee_ruled_out_by_upper_bound":upper < high-ARRIVAL_MM,
            "reported_amounts_guaranteeing_whole_interval_given_noise_mm":allowed if allowed[0]<=allowed[1] else None,
            "actual_amount_guarantees_whole_interval":(allowed[0]<=admitted<=allowed[1]) if admitted is not None else None}


def yanyite(output):
    started = perf_counter_ns()
    public, source = pin(FROZEN/"PUBLIC_FREEZE.json"), read(FROZEN/"INPUTS.json")
    must(public["sha256"]==PUBLIC_DIGEST and pin(checked(source["asset"]))["sha256"]==YANYITE,
         "Unexpected material or mark authority")
    proof = read(checked(source["registration"]))
    marking = read(checked(source["sparse_targets"]))["guides"][0]["points"]
    path = OLD/"intake/current_uv_001/NATIVE.npz"
    capture = read(path.with_suffix(".json"))
    source_digest = capture.get("source_sha256",(capture.get("source") or {}).get("sha256"))
    must(source_digest==YANYITE,"Not the independently read original current asset")
    arrays = np.load(path,allow_pickle=False)
    world,faces = arrays["world"],arrays["triangles"]
    live_cameras = OLD/"annotation_001/narrow_002/current/CAMERAS.json"
    cameras = {k:v["camera_readback"] for k,v in read(live_cameras).items()}
    active,boundary,protected = brush(world,faces,proof)
    peak = 1000.*proof["max_radius_m"]*MODERATE_FRACTION
    total = peak*fsum(active.values())
    outward = np.asarray(proof["view_direction_outward"])
    axis = outward/(np.linalg.norm(outward)*proof["units_m"]*1000.)
    marks = []
    for spec in marking:
        row = spec["triangle"]
        vertices = [int(v) for v in faces[row]]
        bary = np.asarray(spec["barycentric"]); bary /= bary.sum()
        bary[-1] = 1.-bary[0]-bary[1]
        material_point = bary @ world[vertices]
        views = {role:{**optical_interval(material_point,spec["target_pixels"][role],axis,camera),
                       **ray_hit(world,faces,camera,material_point)} for role,camera in cameras.items()}
        must(all(view["first_source_triangle"]==row and view["deviation_from_registered_mm"]<=NATIVE_EPSILON_MM
                 for view in views.values()), "Archived named-skin first-face corroboration did not hold")
        lo=float(max(v["interval_mm"][0] for v in views.values() if v["interval_mm"][0] is not None))
        hi=float(min(v["interval_mm"][1] for v in views.values() if v["interval_mm"][1] is not None))
        must(0 < lo<=hi and hi-lo<=.21,"Guided fit interval unresolved")
        supported={v:float(w) for v,w in zip(vertices,bary,strict=True) if v in active and v not in protected}
        relaxed=bound(supported.values(),peak,total)
        report_upper=nextafter(relaxed+NATIVE_EPSILON_MM+8*ulp(peak),inf)
        marks.append({"source_triangle":row,"corner_ids":vertices,"barycentric":bary.tolist(),"views":views,
                      "common_target_interval_mm":[lo,hi],"supported_corner_coefficients":supported,
                      "fixed_corners":[v for v in vertices if v not in supported],"relaxed_upper_mm":relaxed,
                      "rounding_widened_upper_mm":report_upper,"nominal_gap_before_allowance_mm":lo-relaxed,
                      "remaining_nominal_minimum_mm":lo-report_upper,"criteria":outcomes((lo,hi),report_upper)})
    dump(output,{"status":"independent_public_yanyite_clear_reference_only","source":pin(path),"public":public,
                 "camera_receipts":pin(live_cameras),"brush":{"radius_mm":1000*proof["max_radius_m"],
                     "positive_weights":active,"boundary":boundary,"original_peak_mm":peak,"original_total_mm":total},
                 "fixed_marker_corner_union":sorted({v for m in marks for v in m["fixed_corners"]}),"marks":marks,
                 "group_arrival_tolerance_impossible":any(m["criteria"]["arrival_tolerance_not_reached_by_any_allowed_stroke_proved"] for m in marks),
                 "first_layer_proof_scope":"Archived exact named native mesh rays; no claim of new Blender scene interposition tests.",
                 "health_reference_used":False,"read_only_native_inputs":True,"elapsed_ns":perf_counter_ns()-started})


def yunhex(output):
    started = perf_counter_ns()
    past = RUNS/"M6-PLUGIN-JOINT-REFINE-TARGET-027"
    intake = past/"intake/holdout.json"
    source = read(intake)
    proof = read(checked(source["registration"]))
    specifications = read(checked(source["sparse_targets"]))["guides"][0]["points"]
    release = past/"engineering/live_002/holdout"
    saved_pin = release/"PRODUCT_REOPEN.json"
    saved = read(saved_pin)
    trial = read(release/"PREVIEW.json")["business"]
    closed = past/"scoring/holdout/native/new_readback"
    native_meta = read(closed/"NATIVE.json")
    saved_asset = pin(saved["save_receipt"]["path"])
    must(saved_asset["sha256"]==saved["saved_file"]["sha256"]==native_meta["source_sha256"]
         and saved["status"]=="verified" and native_meta["pid"]!=saved["save_receipt"]["saved_host_pid"]
         and trial["strength"]=="moderate"
         and trial["evaluated_geometry_sha256"]==saved["verification"]["readback"]["evaluated_geometry_sha256"],
         "Historical selected moderate file and independent readback do not agree")
    actual = NEW/"ordinary/a_yunhex_001/A"
    clear = read(actual/"ORDINARY_SPARSE.json")
    evidence = clear["body"]["target_evidence"]
    must(pin(checked(source["asset"]))["sha256"]=="7a289d56fb24fd61890619ba7da97fc21bfda266cd54d0b4b3e2c36903b289bf"
         and evidence["geometry_sha256"]==clear["body"]["evaluated_geometry_sha256"]==source["base_geometry_sha256"]
         and len(evidence["points"])==len(specifications) and not clear["body"]["wrote_shape_key"],
         "Fresh ordinary original measurement did not come from the held source")
    before_pin = actual/"NATIVE_BEFORE.npz"
    after_pin = closed/"NATIVE.npz"
    with np.load(before_pin,allow_pickle=False) as a, np.load(after_pin,allow_pickle=False) as b:
        must(all(np.array_equal(a[key],b[key]) for key in ("triangles","matrix")),"Historical topology or pose changed")
        before, after, faces = a["world"],b["world"],a["triangles"]
    active,boundary,protected = brush(before,faces,proof)
    outward = np.asarray(proof["view_direction_outward"],dtype=float)
    outward /= np.linalg.norm(outward)
    axis = outward/(proof["units_m"]*1000.)
    scale = proof["units_m"]*1000.
    delta=(after-before)*scale
    exact_moved=set(np.flatnonzero(np.any(delta!=0.,axis=1)))
    must(exact_moved<=set(active) and not exact_moved&protected,"Historical positive moved protection or unsupported controls")
    amount = scale*proof["max_radius_m"]*MODERATE_FRACTION/proof["units_m"]
    total = amount*fsum(active.values())
    lengths=np.linalg.norm(delta,axis=1)
    must(max(lengths)<=amount and fsum(lengths)<=total,"Historical positive exceeded original dose")
    markers=[]
    for stated, req in zip(evidence["points"],specifications,strict=True):
        face=req["triangle"]
        bary=np.asarray(req["barycentric"])
        bary/=bary.sum()
        bary[-1]=1.-bary[0]-bary[1]
        vertices=faces[face]
        world=bary@before[vertices]
        views={r:optical_interval(world,req["target_pixels"][r],axis,evidence["cameras"][r])
               for r in ("front","target_angle")}
        must(stated["triangle"]==face and stated["vertices"]==vertices.tolist()
             and all(stated["views"][r]["native_source_ray"]=="same_open_triangle" for r in views),
             "Fresh ordinary positive lacks same source")
        lo=float(max(v["interval_mm"][0] for v in views.values() if v["interval_mm"][0] is not None))
        hi=float(min(v["interval_mm"][1] for v in views.values() if v["interval_mm"][1] is not None))
        must(np.allclose((lo,hi),stated["interval_mm"],rtol=0.,atol=2e-8),"Independent optical interval disagrees")
        realized=float((bary@delta[vertices])@outward)
        remaining=[lo-realized,hi-realized]
        allocation=bound([float(w) for v,w in zip(vertices,bary,strict=True) if v in active],amount,total)
        markers.append({"source_triangle":face,"common_target_interval_mm":[lo,hi],"views":views,
                        "historical_cold_native_axial_mm":realized,"historical_remaining_interval_mm":remaining,
                        "historical_within_tolerance_of_some_approved_target":bool(lo-ARRIVAL_MM<=realized<=hi+ARRIVAL_MM),
                        "independent_original_bound_mm":allocation,
                        "criteria":outcomes((lo,hi),allocation+NATIVE_EPSILON_MM,realized)})
    dump(output,{"status":"historical_moderate_actual_positive_supported","input_contract":pin(intake),
                 "fresh_ordinary_original_measured":pin(actual/"ORDINARY_SPARSE.json"),
                 "fresh_source_native":pin(before_pin),"frozen_receipt":pin(saved_pin),"saved":saved_asset,
                 "historical_cold_native":pin(after_pin),"markers":markers,"exact_moving_vertices":len(exact_moved),
                 "protected_vertices_materially_moved":0,"exact_peak_mm":float(max(lengths)),
                 "exact_total_mm":fsum(lengths),"original_peak_mm":amount,"original_total_mm":total,
                 "real_positive_preview_proof_is_historical_only":True,"health_reference_used":False,
                 "elapsed_ns":perf_counter_ns()-started})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yunhex",action="store_true")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if args.yunhex:
        yunhex(args.output or NEW/"geometry/HISTORICAL_YUNHEX_001.json")
    else:
        yanyite(args.output or NEW/"geometry/PUBLIC_YANYITE_002.json")
