"""Detached inverse-colour observation. No edit tokens, renderer, asset or reference writes."""
from collections import Counter
from hashlib import sha256
import json
from time import perf_counter_ns

import numpy as np


VIEWS = ("front", "oblique")
RIDGE = .01
CONDITION_LIMIT = 10.
MAX_COLUMNS = 384
MAX_PIXELS = 16384


def linear(rgb):
    x = np.asarray(rgb, float)/255.
    return np.where(x <= .04045, x/12.92, ((x+.055)/1.055)**2.4)


def encode(values):
    v = np.clip(values, 0, 1)
    return np.where(v <= .0031308, 12.92*v, 1.055*v**(1/2.4)-.055)*255.


def shape(h):
    n = h.shape[1]
    # Condition the observation itself, before adding a diagonal stabilizer.
    sv = np.linalg.svd(h, compute_uv=False)
    rank = int(np.sum(sv > (sv[0] if sv.size else 0.)*np.finfo(float).eps*max(h.shape)))
    return dict(rows=len(h), columns=n, rank=rank,
                condition=float(sv[0]/sv[-1]) if rank == n and n else None,
                support=(h > 0).sum(axis=0).tolist(), mass=h.sum(axis=0).tolist())


def centre_comparison(pairs, current):
    """Two scalar radiance ratios sampled at the material centre, independent of H."""
    p, q = pairs[:, :, 0, :], pairs[:, :, 1, :]
    seen = ((p > 0) & (p < 255) & (q > 0) & (q < 255)).all(axis=1)
    agree = (q[:, 0]-p[:, 0])*(q[:, 1]-p[:, 1]) > 0
    ratio = np.divide(linear(q), linear(p), out=np.zeros_like(q, dtype=float), where=p > 0)
    result = np.rint(encode(linear(current[:, None, :])*ratio).mean(axis=1)-current)
    return np.where(seen & agree, result, 0).astype(int), seen & agree


def solve(H, observation):
    gram = H.T @ H + RIDGE*np.eye(H.shape[1])
    return np.linalg.solve(gram, H.T @ observation)


def rmse(v):
    return float(np.sqrt(np.mean(v*v))) if v.size else None


def gain(h, change, response):
    u = h @ change
    square = float(u @ u)
    excited = int((abs(u) > 1e-10).sum())
    if square <= 1.e-18 or excited < 3:
        return dict(status="unexcited", gain=None, excited=excited)
    strength = float(u @ response)/square
    power = float(response @ response)
    cosine = strength*np.sqrt(square/power) if power > 0 else 0.
    stable = float(cosine) >= .5 and strength > 0
    return dict(status="measured" if stable else "inconsistent_response",
                gain=strength if stable else None, slope=strength, excited=excited,
                residual_rms=rmse(response-strength*u), cosine=float(cosine))


def dose_gate(rows, delta, signals, keys, current):
    """A stricter offline check only. The original uniform-component brush stays untouched."""
    reasons = Counter()
    seeds = np.array([r["hops"] == 0 for r in rows])
    old = np.asarray([r["delta_rgb"] for r in rows])
    power = np.einsum("ij,ij->i", delta, delta)
    reasons["empty_row"] = int((power == 0).sum())
    reasons["component_above_full"] = int((abs(delta) > abs(old)).sum())
    reasons["point_above_full"] = int((power > (old**2).sum(1)).sum())
    reasons["centre_sign"] = int(((signals*delta[:, None, :] <= 0) &
                                  (delta[:, None, :] != 0)).sum())
    for i, row in enumerate(rows):
        same = np.asarray([r["component"] == row["component"] for r in rows]) & seeds
        v = delta[i]
        median = np.median(signals[same] @ v, axis=0)
        if np.any(median <= 0) or np.any(4*(signals[i] @ v) < median):
            reasons["projection"] += 1
        parent = row["from_top_left"]
        if parent is not None:
            j = keys[tuple(parent)]
            if abs(int((current[i]-current[j]) @ v)) > power[i]:
                reasons["edge"] += 1
    return dict(failures=dict(reasons), proposed_total_l1=int(abs(delta).sum()),
                original_total_l1=int(abs(old).sum()), uniform_original_brush=bool(np.array_equal(delta, old)))


def invert(rows, current, centre, batches, guard):
    """Observe one domain, then at most one fixed-mask refit per channel."""
    xy = {tuple(r["texel_top_left"]): i for i,r in enumerate(rows)}
    signals = centre[:, :, 1]-centre[:, :, 0]
    estimates, centre_valid = centre_comparison(centre, current)
    H = np.vstack([b["H"] for b in batches])
    guard()
    metrics = {v:shape(b["H"]) for v,b in zip(VIEWS,batches)}
    metrics["joint"] = shape(H)
    guard()
    ok = (all(d["rank"] == len(rows) for d in metrics.values())
          and metrics["joint"]["condition"] <= CONDITION_LIMIT)
    base = linear(current)
    step = linear(current + np.array([r["delta_rgb"] for r in rows]))-base
    variants = dict(center=estimates)
    variants.update({k:np.zeros_like(current) for k in ("uncalibrated","calibrated","final")})
    audit = dict(sampling=metrics, eligible=ok, centre_available=centre_valid.tolist(),
                 channels=[], condition_limit=CONDITION_LIMIT, ridge=RIDGE)
    if ok:
        for c in range(3):
            guard()
            data = []
            for batch in batches:
                now, full, historical = (linear(batch[key][:, c]) for key in ("now", "full", "historical"))
                factor = batch["base"][:, c] / now
                first, desired = factor*(full-now), factor*(historical-now)
                data.append((batch["H"], desired, gain(batch["H"], step[:, c], first)))
            light = [v[2] for v in data]
            summary = {"channel":"RGB"[c], "response":light}
            audit["channels"].append(summary)
            def converted(sol):
                value = base[:, c]+sol
                return np.rint(encode(value)).astype(int)-current[:, c], (value < 0) | (value > 1)
            raw = solve(H, np.concatenate([d for _,d,_ in data]))
            variants["uncalibrated"][:, c], clipped = converted(raw)
            summary["raw_gamut_clips"] = np.flatnonzero(clipped).tolist()
            factors = [v["gain"] for v in light]
            if None in factors or max(factors) > 2*min(factors):
                summary.update(status="unknown_gain", held_count=len(rows))
                continue
            target = [d / f for (_,d,_),f in zip(data,factors)]
            right = np.concatenate(target)
            single = [solve(b["H"],d) for b,d in zip(batches,target)]
            sol = solve(H,right)
            draft, outside = converted(sol)
            variants["calibrated"][:, c] = draft
            reasons = {"insufficient_or_opposite_centre": ~centre_valid[:,c], "gamut": outside,
                       "single_view_disagreement": single[0]*single[1] <= 0,
                       "joint_disagreement": (np.stack(single)*sol <= 0).any(0),
                       "centre_conflict": (signals[:, :, c]*sol[:, None] <= 0).any(1)}
            fixed = np.logical_or.reduce(list(reasons.values()))
            free = ~fixed
            constrained = sol.copy()
            if np.any(fixed):
                constrained[fixed] = 0
                if free.any():
                    constrained[free] = solve(H[:,free], right)
            result, clipped = converted(constrained)
            bad = free & (clipped | (np.stack(single)*constrained <= 0).any(0)
                          | (signals[:, :, c]*constrained[:,None] <= 0).any(1))
            result[fixed | bad] = 0
            variants["final"][:,c] = result
            summary.update(status="estimated", fixed_by={k:np.flatnonzero(v).tolist() for k,v in reasons.items()},
                           held_count=int((fixed | bad).sum()), refit=bool(fixed.any() and free.any()),
                           conflict_after_refit=np.flatnonzero(bad).tolist(),
                           cross_prediction_rms=[rmse(batches[i]["H"] @ single[1-i] - target[i]) for i in range(2)],
                           joint_rms=rmse(H @ sol-right), constrained_rms=rmse(H @ constrained-right),
                           gain_independent_uncalibrated_rms=rmse(H @ raw-np.concatenate([d for _,d,_ in data])))
    audit["estimates"] = {k:arr.tolist() for k,arr in variants.items()}
    audit["offline_limits"] = dose_gate(rows, variants["final"], signals, xy, current) if ok else None
    return audit


def pixels(scene, obj, graph, mesh, camera, slot, texels, before, frames, tolerance, guard):
    from .local_refine_appearance_surface import at_pixel
    from .local_refine_colour_footprint import linear_taps

    now, full, historical = frames
    h, w = before.shape[:2]
    index = {tuple(r["texel_top_left"]): i for i,r in enumerate(texels)}
    owners = {f for r in texels for f in r["native_faces"]}
    support, unclear = {}, Counter()
    tests = 0
    # A pixel inside the previous clipped influence area must resolve to that
    # same face by actual first-hit and reconstructed material coordinates.
    for f in sorted(owners):
        guard()
        world = mesh["world_points"][mesh["faces"][f]].astype(float)
        tex = mesh["uv"][mesh["loops"][f]].astype(float)
        projected = camera.pixels(world)
        low = np.maximum(0,np.floor(projected.min(0)).astype(int))
        high = np.minimum(camera.size,np.ceil(projected.max(0)).astype(int))
        tests += int(np.prod(np.maximum(0,high-low)))
        if tests > 250000:
            raise ValueError("pixel_window_budget")
        if np.any(high <= low):
            continue
        y,x = np.mgrid[low[1]:high[1],low[0]:high[0]].reshape(2,-1)
        xy = np.column_stack((x,y))
        basis = projected[1:]-projected[0]
        if abs(np.linalg.det(basis)) < 1e-10:
            unclear["degenerate"] += 1
            continue
        part = (xy+.5-projected[0]) @ np.linalg.inv(basis)
        tri = np.column_stack((1.-part.sum(1),part))
        interior = tri.min(1)>1e-5
        unclear["edge"] += int(((tri.min(1)>=0) & ~interior).sum())
        for pt, coeff in zip(xy[interior],tri[interior]):
            uv = coeff @ tex
            taps = linear_taps(uv,w,h)
            affected = [(index[u,h-1-v],a) for (v,u),a in taps.items() if (u,h-1-v) in index]
            if not affected:
                continue
            key = tuple(map(int,pt))
            if key in support:
                unclear["multiple_faces"] += 1
                support[key] = None
                continue
            if len(support) >= MAX_PIXELS:
                raise ValueError("pixel_budget")
            if len(taps)!=4 or abs(sum(taps.values())-1)>1.e-9 or any(
                    f not in texels[i]["native_faces"] for i,_ in affected):
                unclear["unverified_filter"] += 1
                continue
            support[key] = (int(f), uv, taps, affected, coeff @ world)
    samples, matrix, mix = [], [], []
    for n, ((x,y), rec) in enumerate(sorted(support.items())):
        if not (n % 32):
            guard()
        if rec is None:
            continue
        f, uv, taps, touched, expected = rec
        hit = at_pixel(scene,graph,camera,(x+.5,y+.5),obj,mesh,slot)
        if hit.get("source_polygon")!=f or hit.get("status")!="registered_skin":
            unclear["native_first_layer"] += 1
            continue
        if (np.linalg.norm(expected-hit["position_world"]) > tolerance
                or abs(uv-hit["uv"]).max() > 2.**-20
                or taps.keys()!=linear_taps(hit["uv"],w,h).keys()):
            unclear["native_weight_boundary"] += 1
            continue
        px = np.stack([a[y,x] for a in frames])
        if (px==0).any() or (px==255).any():
            unclear["zero_or_saturated"] += 1
            continue
        weighted = [(int(u),int(h-1-v),float(weight)) for (v,u),weight in taps.items()]
        rgb = linear(np.stack([before[v,u,:3] for v,u in taps]))
        mixture = np.array(list(taps.values())) @ rgb
        if mixture.min()<=0:
            unclear["zero_material"] += 1
            continue
        samples.append([x,y,f,hit["position_world"],hit["uv"],weighted,px.tolist()])
        mix.append(mixture)
        line = np.zeros(len(index))
        for col, val in touched:
            line[col]=val
        matrix.append(line)
    a = np.asarray([r[-1] for r in samples],float).reshape(-1,3,3)
    return dict(H=np.array(matrix).reshape(-1,len(index)),base=np.asarray(mix).reshape(-1,3),
                now=a[:,0],full=a[:,1],historical=a[:,2]), dict(samples=samples,rejected=dict(unclear),
                                                               raster_tests=tests)


def observe(spec, scene, obj, mesh, cameras, token, data, frames, original, folder):
    import bpy
    from . import local_refine_native as native
    from .local_refine_photo_patch import sample

    start = perf_counter_ns()
    summary = dict(write_authority=False, trial_consumed=False, status="unknown", eligible=False,
                   basis="Pixel-centre Linear approximation. No validation of a repair or new permission.",
                   response=original["response_binding"])

    def guard():
        if spec["deadline_ns"]-perf_counter_ns()<3_000_000_000:
            raise ValueError("insufficient_time_for_direction")

    try:
        guard()
        rows = token["footprint"]["proposed"]
        config = spec["skin_appearance"]
        if not 0 < len(rows) <= MAX_COLUMNS or set(frames)!=set(VIEWS):
            raise ValueError("unsupported_or_incomplete_photo_input")
        if (token["texel_interpolation"]!="Linear" or not token["footprint"]["coverage_complete"]
                or not {f for r in rows for f in r["native_faces"]} <= set(config["writable_polygons"])):
            raise ValueError("unverified_proposal_domain")
        before = token["before"]
        h,w = before.shape[:2]
        x,y = np.asarray([r["texel_top_left"] for r in rows],int).T
        current = before[h-1-y,x,:3].astype(int)
        conversion = np.asarray([r["delta_rgb"] for r in rows],int)
        if not np.array_equal(current+conversion,token["after"][h-1-y,x,:3]):
            raise ValueError("unknown_applied_dose")
        positions = []
        for entry in rows:
            u,v = entry["texel_top_left"]
            face = data[1][u,h-1-v]
            uv = mesh["uv"][mesh["loops"][face]].astype(float)
            partial = (np.array([u+.5,h-v-.5])/[w,h] - uv[0]) @ np.linalg.inv(uv[1:]-uv[0])
            weights = np.r_[1-partial.sum(),partial]
            if min(weights)<=1e-7 or face not in entry["native_faces"]:
                raise ValueError("centre_identity_not_proven")
            positions.append(weights @ mesh["world_points"][mesh["faces"][face]])
        graph = bpy.context.evaluated_depsgraph_get()
        detail = dict(response=summary["response"], sources=original["views"], rows=rows,
                      current=current.tolist(),views={}, origin="top-left",tap_order="x y weight",
                      sample_fields=["x","y","native_face","ray_position","ray_uv","linear_taps",
                                     "current_full_reference_rgb"])
        centres, batches = [], []
        for role in VIEWS:
            guard()
            cam = cameras[role]
            pair = [sample(im,cam.pixels(positions)) for im in (frames[role][0],frames[role][2])]
            centres.append(np.stack(pair,axis=1))
            batch, detail["views"][role] = pixels(
                scene,obj,graph,mesh,cam,config["material_slot"],rows,before,frames[role],
                native.POSITION_TOLERANCE_M/config["units_m"],guard)
            batches.append(batch)
        guard()
        centre = np.stack(centres,axis=1)
        detail["centres"] = centre.tolist()
        detail["sampling_ns"] = perf_counter_ns()-start
        report = invert(rows,current,centre,batches,guard)
        detail["inverse"] = report
        detail["solve_ns"] = perf_counter_ns()-start-detail["sampling_ns"]
        guard()
        payload = json.dumps(detail,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
        path = folder/"direction-audit.json"
        with path.open("xb") as f:
            f.write(payload)
        summary.update(eligible=report["eligible"],status="estimated_read_only" if report["eligible"]
                       else "insufficient_sampling", sampling={k:{field:v[field] for field in (
                           "rows","columns","rank","condition")} for k,v in report["sampling"].items()},
                       unverified_components=[row["held_count"] for row in report["channels"]],
                       detail=dict(path=str(path),sha256=sha256(payload).hexdigest(),bytes=len(payload)))
    except (ValueError, TypeError, KeyError, OSError, ArithmeticError, RuntimeError, np.linalg.LinAlgError) as exc:
        summary.update(reason=str(exc))
    summary["elapsed_ns"] = perf_counter_ns()-start
    return summary
