"""Select only reported current first hits and derive a single unsampled camera."""
from collections import Counter
from math import atan2, ceil, cos, degrees, floor, hypot, isfinite, pi, radians, sin
from statistics import median

import numpy as np


VISIBLE = "verified_visible_native_surface"
EMPTY = frozenset(("missing_subject_surface", "no_display_hit", "background", "no_first_layer"))
ANGLES = (0, 25, -25, 90, -90, 155, -155)
SCOPES = {
    "grid_axis_limit": 24,
    "view_limit": 8,
    "region_limit": 3,
    "retained_per_view": 32,
    "minimum_pairs": 2,
    "min_recess_ratio": .045,
    "min_relief_pixels": .55,
    "max_depth_slope": 1.6,
    "min_slope_consensus": .60,
    "orientation_min_world_z": .25,
    "grazing_cosine": .78,
    "min_camera_novelty_deg": 12.,
    "min_incidence_gain": .08,
    "maximum_pitch_deg": 50.,
    "pose_quantum_deg": 5,
    "region_frame_scale": .080,
    "region_sample_scale": 1.75,
}


def _need(condition, reason):
    if not condition:
        raise ValueError(reason)


def _unit(values):
    v = np.asarray(values, dtype=float)
    _need(v.shape == (3,) and np.isfinite(v).all(), "invalid current coordinate vector")
    n = np.linalg.norm(v)
    _need(n > 1e-12, "zero current direction")
    return v / n


def _ids(hit):
    return hit["source_object_id"], hit["source_uid"]


def _where(hit):
    return tuple(int(x) for x in hit["pixel_rc"])


def _source_depth(hit):
    return float(hit["camera_ray_distance_world"])


def _current_layer(hit, owner):
    return hit is not None and hit["status"] == VISIBLE and _ids(hit) == owner


def _registered_lattice(survey):
    view, hits = survey["view"], survey["hits"]
    width, height, pitch = int(view["width"]), int(view["height"]), float(view["world_step_per_pixel"])
    _need(min(width, height) > 0 and isfinite(pitch) and pitch > 0., "invalid registered survey scale")
    pairs = [_where(hit) for hit in hits]
    rows = sorted({v[0] for v in pairs})
    cols = sorted({v[1] for v in pairs})
    _need(0 < len(rows) <= SCOPES["grid_axis_limit"] and 0 < len(cols) <= SCOPES["grid_axis_limit"]
          and len(pairs) == len(set(pairs)) == len(rows) * len(cols)
          and rows[0] >= 0 and rows[-1] < height and cols[0] >= 0 and cols[-1] < width,
          "survey does not contain one actual hit receipt per registered lattice address")
    return view, {p:hit for p,hit in zip(pairs,hits,strict=True)}, rows, cols, pitch


def _relief(hit, rc, cells, ri, ci, rows, cols, pitch, scale):
    """Cancel affine screen-plane depth using opposite first-layer receipts."""
    metrics = []
    owner = _ids(hit)
    for dr, dc in ((1, 0), (0, 1), (1, 1), (1, -1)):
        ends = [(ri + sign*scale*dr, ci + sign*scale*dc) for sign in (-1, 1)]
        if not all(0 <= r < len(rows) and 0 <= c < len(cols) for r,c in ends):
            continue
        ends = [(rows[r], cols[c]) for r,c in ends]
        others = [cells.get(p) for p in ends]
        if not all(_current_layer(p, owner) for p in others):
            continue
        lens = [pitch * hypot(r-rc[0], c-rc[1]) for r,c in ends]
        direction = [np.asarray(p,dtype=float)-np.asarray(rc,dtype=float) for p in ends]
        # Diagonals are only opposite when the registered integer grid puts them
        # close to the same line. Axial pairs are exact with unequal distances.
        opposition = -float(np.dot(direction[0],direction[1]) /
                            (np.linalg.norm(direction[0])*np.linalg.norm(direction[1])))
        if opposition < .998:
            continue
        ds = [_source_depth(other) for other in others]
        center = _source_depth(hit)
        if (not all(isfinite(z) for z in (*ds, center))
                or any(abs(d-center) > SCOPES["max_depth_slope"] * distance
                       for d,distance in zip(ds,lens,strict=True))):
            continue
        interpolated = (ds[0]*lens[1]+ds[1]*lens[0])/sum(lens)
        metrics.append({"sites_rc": [list(x) for x in ends],
                        "signed_residual_m":center-interpolated, "pair_radius_m":sum(lens)/2})
    if len(metrics) < SCOPES["minimum_pairs"]:
        return None
    pos = [m["signed_residual_m"] for m in metrics]
    resid = float(median(pos))
    rad = float(median(m["pair_radius_m"] for m in metrics))
    sign = 1. if resid>0 else -1.
    agree = sum(sign*v > 0.0 for v in pos) / len(pos)
    if agree < SCOPES["min_slope_consensus"] or abs(resid) < max(
            SCOPES["min_relief_pixels"]*pitch, SCOPES["min_recess_ratio"]*rad):
        return None
    return {"scale":scale,"signed_residual_m":resid,"radius_m":rad,"agreement":agree,
            "strength":min(abs(resid)/rad, .65), "opposite_pairs":metrics}


def _neighbors(owner, cells, ri, ci, rows, cols):
    same, background, others = [], [], []
    for dr, dc in ((-1,0),(0,-1),(0,1),(1,0),(-1,-1),(-1,1),(1,-1),(1,1)):
        r,c = ri+dr,ci+dc
        if 0 <= r < len(rows) and 0 <= c < len(cols):
            key = rows[r],cols[c]
            hit = cells[key]
            if _current_layer(hit, owner):
                same.append(key)
            elif hit["status"] in EMPTY:
                background.append(key)
            else:
                others.append(key)
    return same,background,others


def _pose_of(view):
    return (float(view["yaw_degrees"]), float(view.get("pitch_degrees", 0.)))


def _site_distance(a, b):
    return float(np.linalg.norm(np.asarray(a["xyz_world"]) - b["xyz_world"]))


def _sort_nomination(row):
    return (-row["open_score"],row["survey_index"],*_where(row["reference"]))


def _per_view(survey, index, separation):
    view, cells, rows, cols, pitch = _registered_lattice(survey)
    camera_b = _unit(view["camera_back"])
    actual = []
    reasons = Counter()
    for ri,row in enumerate(rows):
        for ci,col in enumerate(cols):
            rc = row,col
            hit = cells[rc]
            if hit["status"] != VISIBLE:
                reasons[hit["status"]] += 1
                continue
            normal = _unit(hit["normal_toward_camera_world"])
            location = np.asarray(hit["xyz_world"],float)
            _need(location.shape == (3,) and np.isfinite(location).all()
                  and np.isfinite(_source_depth(hit)), "visible sample lacks a current physical center")
            incidence = float(np.dot(camera_b,normal))
            if incidence < -1e-9:
                raise ValueError("front-layer normal is reversed relative to observed camera")
            rel = [v for s in (1,2)
                   if (v:=_relief(hit,rc,cells,ri,ci,rows,cols,pitch,s)) is not None]
            pair_background, contour = [], 0.
            same, edge, unknown = _neighbors(_ids(hit),cells,ri,ci,rows,cols)
            if edge and len(same) >= 3:
                pair_background = edge
                contour = .20 + .06*min(len(edge),4) + .14*(1.-incidence)
            rel_score = 0.
            if rel:
                strength = max(v["strength"] for v in rel)
                same_sign = len(rel) == 2 and rel[0]["signed_residual_m"]*rel[1]["signed_residual_m"] > 0
                rel_score = .45 + min(strength, .65) + (.08 if same_sign else 0.)
            orientation = bool(len(same) >= 3 and (
                (abs(float(normal[2])) >= SCOPES["orientation_min_world_z"]
                 and incidence < SCOPES["grazing_cosine"]) or (contour and incidence < SCOPES["grazing_cosine"])
            ))
            opening_priority = max(contour,rel_score)
            if not opening_priority and not orientation:
                reasons["regular_current_surface"] += 1
                continue
            actual.append({
                "survey_index":index,"reference":hit,"current_normal_toward_camera_world":normal.tolist(),
                "incidence":incidence,"open_score":opening_priority,
                "orientation_cue":orientation,"relief":rel,
                "outline_background_rc":pair_background,"neighbor_unknown_count":len(unknown),
                "same_owner_neighbor_count":len(same),
            })
    # Preserve physically separated nominations per view before admitting the next view.
    keep = []
    for row in sorted(actual,key=lambda x:(*_sort_nomination(x), not x["orientation_cue"])):
        if not any(_site_distance(row["reference"],p["reference"]) < separation*.45 for p in keep):
            keep.append(row)
            if len(keep)==SCOPES["retained_per_view"]:
                break
    return keep, {"survey_index":index,"pose":list(_pose_of(view)),"camera_back":camera_b.tolist(),
                  "sample_count":len(cells),
                  "visible_count":sum(h["status"]==VISIBLE for h in cells.values()),
                  "raw_nomination_count":len(actual),"retained_count":len(keep),
                  "not_nominated":dict(reasons)}


def nominate(surveys):
    """Return the actual observed sites with bounded relief/outline cues and scale."""
    _need(1 <= len(surveys) <= SCOPES["view_limit"], "invalid observed survey count")
    lattices = [_registered_lattice(v) for v in surveys]
    scale = min(float(view["height"])*pitch for view,_,_,_,pitch in lattices)
    pitch_list = []
    for _,_,rows,cols,pitch in lattices:
        spacing = [float(median(np.diff(x)))*pitch for x in (rows,cols) if len(x)>1]
        if spacing:
            pitch_list.append(min(spacing))
    sampling = min(pitch_list,default=scale)
    separation = max(scale*SCOPES["region_frame_scale"], sampling*SCOPES["region_sample_scale"])
    all_candidates, coverage = [], []
    for i,survey in enumerate(surveys):
        c,info = _per_view(survey,i,separation)
        all_candidates.extend(c)
        coverage.append(info)
    return {"method":"observed_opposed_ray_relief_and_grazing_orientation",
            "observed_views":coverage,
            "separation_m":separation,"sampling_scale_m":sampling,
            "frame_height_m":scale,
            "nomination_count":len(all_candidates),
            "candidates":sorted(all_candidates,key=_sort_nomination)}


def _compatible_patch(a,b,radius):
    p,q = a["reference"],b["reference"]
    if _ids(p)!=_ids(q) or _site_distance(p,q)>radius:
        return False
    return p["triangle"]==q["triangle"] or len(set(p["vertices"])&set(q["vertices"]))>=2


def _snap(angle, quantum=SCOPES["pose_quantum_deg"]):
    return (1 if angle>=0 else -1)*quantum*floor(abs(angle)/quantum+.5)


def _direction(yaw,pitch):
    y,p = radians(yaw),radians(pitch)
    return np.array([cos(p)*cos(y),cos(p)*sin(y),sin(p)])


def _heading_sign(views):
    for v in views:
        yaw = v["pose"][0]
        if 10. < abs(yaw)<170.:
            return 1 if sin(radians(yaw))*v["camera_back"][1]>0 else -1
    return 1


def choose_eighth(proposal):
    """Use only nominal geometry observed in the fixed first seven registered views."""
    views = proposal["observed_views"]
    _need(len(views)==7 and [tuple(x["pose"]) for x in views]==[(y,0.) for y in ANGLES],
          "eighth choice requires the original ordered first seven only")
    sign = _heading_sign(views)
    cands = proposal["candidates"]
    qualified = []
    rejected = Counter()
    for row in cands:
        if not row["orientation_cue"]:
            rejected["no_grazing_or_tilt_cue"] += 1
            continue
        n = _unit(row["current_normal_toward_camera_world"])
        yaw = ((_snap(degrees(atan2(n[1],n[0]))*sign)+180)%360)-180
        yaw = 180 if yaw == -180 else yaw
        pitch = _snap(degrees(atan2(n[2],hypot(n[0],n[1]))))
        pitch = max(-SCOPES["maximum_pitch_deg"],min(SCOPES["maximum_pitch_deg"],pitch))
        predicted = _direction(yaw*sign,pitch)
        novelty = min(degrees(float(np.arccos(np.clip(predicted @ v["camera_back"],-1.,1.)))) for v in views)
        if novelty < SCOPES["min_camera_novelty_deg"]:
            rejected["too_near_an_acquired_direction"]+=1
            continue
        known = [other for other in cands if _compatible_patch(row,other,proposal["separation_m"]*.55)]
        best = max((v["incidence"] for v in known),default=row["incidence"])
        gain = float(n@predicted)-best
        if gain < SCOPES["min_incidence_gain"]:
            rejected["little_same_patch_incidence_gain"] += 1
            continue
        # Modulate prospective gain by independently present structure, without
        # inventing visibility in any new view or simulating an alternative.
        relevance = max(.35,row["open_score"])
        quality = gain*relevance + .08*min(novelty/45.,1.)
        qualified.append((quality,row,yaw,pitch,novelty,best,gain,len({v["survey_index"] for v in known})))
    work = {"orientation_candidates":sum(r["orientation_cue"] for r in cands),
            "qualifying_pose_cues":len(qualified),"rejections":dict(rejected),"observed_views":7,
            "virtual_views_probed":0}
    if not qualified:
        return {"yaw_deg":180,"pitch_deg":0,"reason":"fallback_no_qualified_observed_orientation_cue",
                "fallback":True,"witness":None,"work":work}
    quality,row,yaw,pitch,novelty,best,gain,known = min(qualified,key=lambda q:(-q[0],q[1]["survey_index"],
                                                                            *_where(q[1]["reference"]),q[2],q[3]))
    return {"yaw_deg":yaw,"pitch_deg":pitch,"reason":"observed_normal_and_grazing_improvement",
            "fallback":False,"witness":row,"predicted_incidence_gain":gain,
            "best_actual_same_patch_incidence":best,"same_patch_observed_views":known,
            "separation_from_acquired_deg":novelty,"score":quality,"work":work}


def choose_next_open(proposal, prior_choices):
    """Commit no more than three spatially distinct real sampled centers."""
    _need(len(prior_choices) < SCOPES["region_limit"], "third opening already reserved")
    prior_refs = [x["reference"] for x in prior_choices if x["reference"] is not None]
    cands = [x for x in proposal["candidates"] if x["open_score"]>0]
    available = [c for c in cands if not any(_site_distance(q,c["reference"]) < proposal["separation_m"]
                                             for q in prior_refs)]
    info = {"prior_open_count":len(prior_choices),"separation_m":proposal["separation_m"],
            "structural_candidates":len(cands),"separated_candidates":len(available)}
    if not available:
        return {"reference":None,"survey_index":None,"reason":"no_remaining_observed_spatially_distinct_region",
                "work":info}
    ranks = []
    for item in available:
        views = {other["survey_index"] for other in available
                 if _compatible_patch(item,other,proposal["separation_m"]*.55)}
        score = item["open_score"] + .025*min(len(views)-1,3)
        ranks.append((score,item,len(views)))
    score,winner,support = min(ranks,key=lambda q:(-q[0], *_sort_nomination(q[1])))
    return {"reference":winner["reference"],"survey_index":winner["survey_index"],
            "reason":"highest_separated_current_structural_evidence",
            "nomination":winner,"strength_with_observed_direction_support":score,
            "matching_observed_patch_directions":support,"work":info}
