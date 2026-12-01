"""Bounded current-scene contour proposals and source-backed first-look ordering."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import ceil, radians, sin, cos

import numpy as np

# Preserve the native 017 ray budget. Distances are fractions of measured whole-object height.
HEIGHT_PIXELS = 288
ANGLES = (0, 25, -25, 90, -90, 155, -155, 180)
MAX_DETAILS = 12
MAX_PUBLIC_REGIONS = 4
MAX_VERIFICATION_TRIALS = 48
MAX_RAW_REGIONS_PER_VIEW = 18
MIN_SUPPORTED_GRID_ROWS = 4
MIN_SUPPORTED_PATCH_POINTS = 8
MIN_LOCAL_SILHOUETTE = .006
MIN_LOCAL_DEPTH_MIRROR = .004
MIN_LOCAL_DEPTH_BOWL = .0025
PATCH_SEPARATION = .055
THRESHOLD_BORDER_PX = 2


@dataclass(frozen=True)
class View:
    yaw: int
    pivot: tuple
    near: float
    step: float
    width: int
    height: int

    @property
    def right(self):
        angle = radians(self.yaw)
        return np.array([-sin(angle), cos(angle), 0.])

    @property
    def back(self):
        angle = radians(self.yaw)
        return np.array([cos(angle), sin(angle), 0.])

    @property
    def center(self):
        return np.asarray(self.pivot) + self.near*self.back

    def ray(self, row, col):
        return self.center + (col+.5-.5*self.width)*self.step*self.right + \
               (.5*self.height-row-.5)*self.step*np.array([0.,0.,1.]), -self.back

    def project(self, point):
        pos = np.asarray(point)-self.center
        col = pos @ self.right / self.step + .5*self.width - .5
        row = self.height*.5 - pos[2]/self.step - .5
        return row, col, -(pos @ self.back)

    def public(self):
        return {"yaw_degrees": self.yaw,"width":self.width,"height":self.height,
                "world_center":list(self.pivot),"camera_range_before_aim_point":self.near,
                "world_step_per_pixel":self.step,"camera_right":self.right.tolist(),"camera_back":self.back.tolist(),
                "up_world":[0.,0.,1.],"pixel_sample":"integer array indices, pixel centers"}


def views(world):
    lower, upper = world.min(axis=0), world.max(axis=0)
    h = float(upper[2] - lower[2])
    if not .01 <= h <= 10000:
        raise ValueError("invalid_primary_scene_extent")
    mid = .5*(lower+upper)
    # A global whole-body median before mirrored sampling. Do not use an anatomy band.
    mm = float(np.median(world[:,1]))
    box_width = upper[1]-lower[1]
    if abs(mm-mid[1]) < .08*box_width:
        mid[1] = .5*(mm+mid[1])
    step = h/HEIGHT_PIXELS
    grid_h = HEIGHT_PIXELS+16
    radius = float(np.linalg.norm((world-mid)[:,:2],axis=1).max())
    grid_w = 2*(ceil(radius/step)+6)
    if grid_w > 500:
        raise ValueError("unusually_wide_subject_outside_registered_scan_budget")
    return h, {angle:View(angle,tuple(mid.tolist()),2.0*h+radius,step,grid_w,grid_h) for angle in ANGLES}


def box_average(values, valid, radius):
    def rolled(source):
        padded = np.pad(source, radius)
        integral=np.pad(padded,((1,0),(1,0))).cumsum(0).cumsum(1)
        length=2*radius+1
        return integral[length:,length:]-integral[:-length,length:]-integral[length:,:-length]+integral[:-length,:-length]
    weights = rolled(valid.astype(np.int32))
    total = rolled(np.where(valid, values, 0.))
    return np.divide(total,weights,out=np.zeros(values.shape,dtype=np.float64),where=weights!=0),weights


def supported_edges(valid):
    has = valid.any(axis=1)
    first = np.argmax(valid, axis=1)
    last = valid.shape[1]-1-np.argmax(valid[:,::-1],axis=1)
    return has, first, last


def smooth_rows(values, valid, near, wide):
    def moving(window):
        kernel = np.ones(2*window+1)
        den = np.convolve(valid.astype(np.float64),kernel, mode="same")
        total=np.convolve(np.where(valid,values,0.),kernel, mode="same")
        return np.divide(total,den,out=np.zeros_like(total),where=den>0)
    return moving(near)-moving(wide)


def raw_silhouette(depth, peer, view, h, widths=(12, 14)):
    own, left, right = supported_edges(np.isfinite(depth))
    corresponding, reflected_left, reflected_right = supported_edges(np.isfinite(peer))
    good = own & corresponding & ((right-left)>9) & ((reflected_right-reflected_left)>9)
    ncol=depth.shape[1]
    dims = []
    for side, outer, reflect in [(0,left,ncol-1-reflected_right),(1,right,ncol-1-reflected_left)]:
        outward = 2*side-1
        mirror = outward*(outer-reflect)*view.step
        own_fluct = outward*smooth_rows(outer.astype(float),good,2,widths[0])*view.step
        local = smooth_rows(mirror,good,2,widths[1])
        # A local outward/inward contour turn accompanied by a measurable
        # same-current-image mirrored disparity. The affected side is not inferred
        # simply from the sign of the pair difference.
        qualified = good & (abs(local)>=MIN_LOCAL_SILHOUETTE*h) & (abs(own_fluct)>=.0035*h) \
                         & (np.sign(local)==np.sign(own_fluct))
        row_ids=np.flatnonzero(qualified)
        groups=np.split(row_ids,np.flatnonzero((np.diff(row_ids)>2) | (np.diff(np.sign(local[row_ids]))!=0))+1)
        for group in groups:
            if len(group)<MIN_SUPPORTED_GRID_ROWS:
                continue
            order=group[np.argsort(np.abs(local[group]),kind="stable")[::-1]]
            pair_measure=np.median(np.abs(mirror[group]))
            rr=order[0]
            dims.append({"kind":"localized_outline_turn","row":int(rr),"column":int(outer[rr]),
                  "score":float(abs(local[rr])/h+min(pair_measure/h,.026)*.35 + .00032*min(18,len(group))),
                  "extent_px":[int(outer[group].min()),int(group.min()),int(outer[group].max())+1,int(group.max())+1],
                  "sign":"outward_of_local_profile" if local[rr]>0 else "inward_of_local_profile",
                  "amount_world":float(abs(local[rr])),"paired_edge_difference_world":float(abs(mirror[rr])),
                  "rows":int(len(group)),"grid_samples":[[int(q),int(outer[q])] for q in order[:7]]})
    return dims


def raw_depth(depth, peer, normal_alignment, view, h):
    own=np.isfinite(depth)
    paired=np.isfinite(peer[:,::-1])
    valid=own & paired
    mirror=np.subtract(depth,peer[:,::-1],out=np.zeros(depth.shape),where=valid)
    # Actual concavity against a wider neighborhood on the subject-facing side.
    outer,outer_size=box_average(depth,own,8)
    inner,_=box_average(depth,own,2)
    mm_wide,mirror_size=box_average(mirror,valid,10)
    mm_inner,_=box_average(mirror,valid,2)
    bowl=inner-outer
    local_mirror=mm_inner-mm_wide
    _, interior_n = box_average(depth,own,THRESHOLD_BORDER_PX)
    interior=(interior_n>=(2*THRESHOLD_BORDER_PX+1)**2) & (normal_alignment>.32)
    supported=valid & interior & (outer_size>=.88*17**2) & (mirror_size>=.72*21**2)
    passing = supported & (bowl>=MIN_LOCAL_DEPTH_BOWL*h) & (local_mirror>=MIN_LOCAL_DEPTH_MIRROR*h)
    weight=(.55*bowl+.72*local_mirror)/h
    # Quasi-connected region: contiguous accepted samples with 8-connected
    # occupancy. A one-point curvature spike is excluded.
    all_points=set(map(tuple,np.argwhere(passing)))
    regions=[]
    while all_points:
        seed=min(all_points)
        q=[seed]
        all_points.remove(seed)
        members=[]
        for y,x in q:
            members.append((y,x))
            for dy,dx in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,-1),(1,1),(-1,1)):
                cell=(y+dy,x+dx)
                if cell in all_points:
                    q.append(cell)
                    all_points.remove(cell)
        if len(members)<MIN_SUPPORTED_PATCH_POINTS:
            continue
        ys,xs=zip(*members)
        if max(ys)-min(ys)<2 or max(xs)-min(xs)<2:
            continue
        if max(ys)-min(ys)>.18*depth.shape[0] or max(xs)-min(xs)>.30*depth.shape[1]:
            # Separate structures can be reported as unmodelled large shape
            # differences, but do not get a small local repair claim.
            continue
        order=sorted(members,key=lambda point: (-weight[point],point))
        y,x=order[0]
        regions.append({"kind":"local_recess_of_visible_surface","row":int(y),"column":int(x),
             "score":float(weight[y,x]+.00024*min(32,len(members))),
             "extent_px":[int(min(xs)),int(min(ys)),int(max(xs))+1,int(max(ys))+1],
             "sign":"behind_wider_local_surface", "amount_world":float(bowl[y,x]),
             "mirror_local_contrast_world":float(local_mirror[y,x]),
             "support_pixels":len(members),"grid_samples":[[int(r),int(c)] for r,c in order[:11]]})
    return regions



def _proposal_order(hit):
    return (-hit["score"], ANGLES.index(hit["yaw"]), hit["kind"], hit["row"], hit["column"])


def _multiscale_outline(depth, peer, view, height):
    short = raw_silhouette(depth, peer, view, height)
    wide = raw_silhouette(depth, peer, view, height, (24, 28))
    proposals = []
    for hit in sorted(short + wide, key=lambda r: (-r["score"], r["row"], r["column"])):
        # Same-view near-identical proposals only spend one verification unit.
        # Retain the actual addresses, including wider support available at the same sign.
        present = next((row for row in proposals
                        if row["sign"] == hit["sign"]
                        and abs(row["row"] - hit["row"]) <= 3
                        and abs(row["column"] - hit["column"]) <= 2), None)
        if present is None:
            proposals.append(hit)
            continue
        samples = list(dict.fromkeys(map(tuple, present["grid_samples"] + hit["grid_samples"])))
        present["grid_samples"] = [list(pair) for pair in samples[:7]]
    return proposals


def scan(depths, alignments, camera, h, *, profile="ranked"):
    """Nominate from the current subject only. Validate visibility separately."""
    if profile not in {"legacy", "wide", "ranked"}:
        raise ValueError("unknown_contour_nomination_profile")
    candidates = []
    for angle in ANGLES:
        view = camera[angle]
        other = -angle if angle not in (0, 180) else angle
        depth, peer, alignment = depths[angle], depths[other], alignments[angle]
        shape = (view.height, view.width)
        if depth.shape != shape or peer.shape != shape or alignment.shape != shape:
            raise ValueError("contour_grid_and_registered_camera_shape_differ")
        if profile == "ranked":
            outline = _multiscale_outline(depth, peer, view, h)
        else:
            widths = (24, 28) if profile == "wide" else (12, 14)
            outline = raw_silhouette(depth, peer, view, h, widths)
        patches = raw_depth(depth, peer, alignment, view, h)
        rows = [{"yaw": angle, **row} for row in outline + patches]
        candidates.extend(sorted(rows, key=_proposal_order)[:MAX_RAW_REGIONS_PER_VIEW])
    return sorted(candidates, key=_proposal_order)


_VISIBLE = "verified_visible_native_surface"
_BLOCKED = "blocked_by_other_scene_geometry"
_COMMON = frozenset({0, 25, -25})
_KINDS = ("localized_outline_turn", "local_recess_of_visible_surface")
_DETECTION_ARC_DEGREES = 90


def _sample(probe, camera, yaw, row, col):
    view = camera[yaw]
    if not (0 <= row < view.height and 0 <= col < view.width):
        return None
    witness = probe(yaw, int(row), int(col))
    if witness is None:
        return None
    if witness.get("yaw", yaw) != yaw or tuple(witness.get("pixel_rc", (row, col))) != (row, col):
        raise ValueError("contour_probe_address_mismatch")
    return {**witness, "yaw": yaw, "pixel_rc": [int(row), int(col)]}


def _unique(rows):
    return list({(row["yaw"], *row["pixel_rc"]): row for row in rows}.values())


def _proposal_receipt(item, direct, camera, probe):
    # Tracing all fields from the very same integer-pixel center is part of the
    # producer contract. Never infer visibility from the subject-only grid.
    visible = [w for w in direct if w["status"] == _VISIBLE]
    blocked = [w for w in direct if w["status"] == _BLOCKED]
    if len(visible) < 3 or len(blocked) >= len(visible):
        return None
    anchor = np.asarray(visible[0]["xyz_world"])
    alternates = []
    for yaw, camera_view in camera.items():
        if yaw == item["yaw"]:
            continue
        rr, cc, z = camera_view.project(anchor)
        if z <= 0:
            continue
        hit = _sample(probe, camera, yaw, round(rr), round(cc))
        if hit is None:
            continue
        if hit["status"] == _VISIBLE and np.linalg.norm(np.asarray(hit["xyz_world"]) - anchor) > 2 * camera_view.step:
            continue
        if hit["status"] in {_VISIBLE, _BLOCKED}:
            alternates.append(hit)
    return {"proposal": item, "anchor": anchor, "direct": visible,
            "alternate": alternates, "blocked": blocked}


def _region_matches(region, item, height):
    # Use actual source triangles when available and a bounded physical
    # neighborhood around the strongest witness. Checking the original anchor
    # prevents a chain of adjacent proposals from covering distinct regions.
    a, b = region["anchor"], item["anchor"]
    distance = float(np.linalg.norm(a - b))
    if distance < .035 * height:
        return True
    if distance >= 1.7 * PATCH_SEPARATION * height:
        return False
    if {w["triangle"] for w in region["direct"]} & {w["triangle"] for w in item["direct"]}:
        return True
    if any(region["proposal"][k] != item["proposal"][k] for k in ("kind","sign")):
        return False
    if abs(a[2] - b[2]) > height * .05:
        return False
    seen = np.asarray([w["xyz_world"] for w in region["direct"]])
    visible = np.asarray([w["xyz_world"] for w in item["direct"]])
    # Adjacent yaws can pick different contour extrema on one local turn.
    # A nearby pair of actual rays joins overlapping surface footprints.
    return np.min(np.sum((seen[:, None, :] - visible[None, :, :]) ** 2, axis=2)) <= (3 * height / HEIGHT_PIXELS) ** 2


def _merge(group, item, height):
    # Prevent chains of overlapping rays from merging arbitrarily distant regions.
    return all(np.linalg.norm(row["anchor"] - item["anchor"]) < .18 * height for row in group)


def _spread(rows, main_yaw, limit):
    angles = sorted(ANGLES, key=lambda yaw: (yaw not in _COMMON, yaw != main_yaw, ANGLES.index(yaw)))
    by_angle = {a: [row for row in rows if row["yaw"] == a] for a in angles}
    first = [row for a in angles if a in _COMMON for row in by_angle[a][:3]]
    first.extend(row for a in angles if a not in _COMMON for row in by_angle[a][:1])
    return _unique(first + rows)[:limit]


def _repeated_public_area(a, b, height):
    delta = np.asarray(a["representative_world"]) - b["representative_world"]
    distance = np.linalg.norm(delta)
    if distance < PATCH_SEPARATION * height:
        return True
    if (a["kind"] != b["kind"] or a["sign"] != b["sign"]
            or distance >= 1.7 * PATCH_SEPARATION * height or abs(delta[2]) > .023 * height):
        return False
    left, right = [np.asarray(row["_footprint"]) for row in (a, b)]
    # Two actual sampled three-cell neighborhoods can overlap even when
    # their rounded first-ray addresses or archived excerpt rows do not.
    return np.min(np.sum((left[:, None, :] - right[None, :, :]) ** 2, axis=2)) <= (6 * height / HEIGHT_PIXELS) ** 2


def _independent_detections(group, primary, height):
    """Find a nearby angular cluster of actual same-signal detections."""
    signal = primary["proposal"]
    footprints = [
        (item["proposal"]["yaw"], np.asarray([w["xyz_world"] for w in item["direct"]]))
        for item in group
        if all(item["proposal"][key] == signal[key] for key in ("kind", "sign"))
    ]
    # Use the same overlap distance as publication deduplication. All votes
    # overlap one measured footprint; a long chain of near neighbors cannot vote.
    max_gap_sq = (6 * height / HEIGHT_PIXELS) ** 2
    best = ()
    for _, anchor in footprints:
        yaws = sorted({yaw for yaw, points in footprints
                       if np.min(np.sum((anchor[:, None, :] - points[None, :, :]) ** 2, axis=2)) <= max_gap_sq},
                      key=ANGLES.index)
        for start in yaws:
            arc = tuple(yaw for yaw in yaws if (yaw - start) % 360 <= _DETECTION_ARC_DEGREES)
            if (len(arc), signal["yaw"] in arc) > (len(best), signal["yaw"] in best):
                best = arc
    # Antipodal outlines can show the same contour. A single arc never
    # includes both and a duplicate nomination in one direction votes once.
    return best


def _summarize(group, height):
    primary = min(group, key=lambda row: (
        -int(row["proposal"]["yaw"] in _COMMON), *_proposal_order(row["proposal"])))
    main = primary["proposal"]
    visible = _unique(w for item in group for w in item["direct"])
    alternate = _unique(w for item in group for w in item["alternate"] if w["status"] == _VISIBLE)
    blocked = _unique(w for item in group for w in item["blocked"] + item["alternate"] if w["status"] == _BLOCKED)
    direct_counts = Counter(w["yaw"] for w in visible)
    angle_counts = Counter(w["yaw"] for w in _unique(visible + alternate))
    multi = len(angle_counts) >= 2
    # Prefer a region with actual sample support on the front and its nearby
    # canonical views; other proven views still support the same world region.
    common_count = sum(n for yaw, n in direct_counts.items() if yaw in _COMMON)
    score = max(item["proposal"]["score"] for item in group)
    independent = _independent_detections(group, primary, height)
    priority = (int(multi), int(common_count >= 3), len(independent), score + .002 * min(3, len(angle_counts)))
    return {
        **{k: v for k, v in main.items() if k != "grid_samples"},
        "representative_world": primary["anchor"].tolist(),
        "status": "suggested_review" if multi else "insufficient_multiview_support",
        "interpretation": "Current visible shape merits closer review." if multi
          else "Additional independent view support is needed.",
        "artistic_defect_confirmed": False,
        "checks": {
            "native_visible_samples": len(visible),
            "visible_yaw_degrees": sorted(angle_counts, key=ANGLES.index),
            "actual_sample_count_by_view": {str(k): v for k, v in angle_counts.items()},
            "direct_sample_count_by_view": {str(k): v for k, v in direct_counts.items()},
            "blocked_addresses": len(blocked),
            "partly_obstructed": bool(blocked),
            "merged_proposal_count": len(group),
            "priority_class": "multiview" if multi else "insufficient",
        },
        "observed_kinds": sorted({row["proposal"]["kind"] for row in group}),
        "witnesses": _spread(visible, main["yaw"], 18),
        "same_surface_other_views": _spread(alternate, main["yaw"], 8),
        "unavailable_samples": _spread(blocked, main["yaw"], 8),
        "_priority": priority,
        "_independent_detection_yaws": list(independent),
        "_footprint": [w["xyz_world"] for w in _unique(visible + alternate)],
    }


def _select_public(details, height):
    public = []
    supported_families_chosen = Counter()
    available = details.copy()
    while available and len(public) < MAX_PUBLIC_REGIONS:
        supported = [row for row in available if row["_priority"][0] and row["_priority"][2] >= 2]
        if supported:
            # Give an independently supported family a turn when it has an
            # eligible head. A single family can use all four positions.
            selected = min(supported, key=lambda row: supported_families_chosen[row["kind"]])
            supported_families_chosen[selected["kind"]] += 1
        else:
            selected = available[0]
        public.append(selected)
        available = [row for row in available if row is not selected and not _repeated_public_area(row, selected, height)]
    return public


def _priority_order(summaries, details, public):
    retained = {id(row): ordinal for ordinal, row in enumerate(details, 1)}
    issued = {id(row): ordinal for ordinal, row in enumerate(public, 1)}
    return [
        {"kind": row["kind"], "yaw": row["yaw"], "row": row["row"], "column": row["column"],
         "nearby_independent_detection_yaws": row["_independent_detection_yaws"],
         "detail_ordinal": retained.get(id(row)), "first_reply_ordinal": issued.get(id(row)),
         "score": row["_priority"][-1], "multiple_views_verified": bool(row["_priority"][0]),
         "common_view_addresses_verified": bool(row["_priority"][1])}
        for row in summaries
    ]


def select(candidates, cameras, height, verify, checkpoint=None):
    """Validate fixed-grid nominations, merge repeated source support, and order at most four."""
    if len(candidates) > len(ANGLES) * MAX_RAW_REGIONS_PER_VIEW:
        raise ValueError("contour_raw_nomination_budget_exceeded")
    check = checkpoint or (lambda: None)
    seen = {}
    limits = Counter()
    unresolved = []
    proposals = []
    groups = []
    for examined, item in enumerate(candidates[:MAX_VERIFICATION_TRIALS], start=1):
        check()
        yaw = item["yaw"]

        def cached(angle, row, col):
            address = (angle, row, col)
            if address not in seen:
                seen[address] = verify(*address)
            return seen[address]

        cap = 7 if item["kind"] == _KINDS[0] else 11
        direct = []
        for row, col in dict.fromkeys(map(tuple, item["grid_samples"][:cap])):
            hit = _sample(cached, cameras, yaw, row, col)
            if hit is not None:
                direct.append(hit)
        limits["regions_examined"] = examined
        verified = _proposal_receipt(item, direct, cameras, cached)
        blocked = [w for w in direct if w["status"] == _BLOCKED]
        if blocked and verified is None:
            unresolved.append({"yaw": yaw, "kind": item["kind"], "status": "unknown_due_to_obstruction",
                               "pixel_rc": [item["row"], item["column"]],
                               "blocked_sample_count": len(blocked), "samples": blocked[:5]})
        if verified is not None:
            proposals.append(verified)
    for item in proposals:
        group = [item]
        overlaps = [old for old in groups if any(_region_matches(row, item, height) for row in old)]
        for old in overlaps:
            if all(_merge(group, row, height) for row in old):
                group.extend(old)
                groups[:] = [existing for existing in groups if existing is not old]
        groups.append(group)
    summaries = sorted((_summarize(group, height) for group in groups),
                       key=lambda row: row["_priority"], reverse=True)
    per_kind = Counter()
    details = []
    for row in summaries:
        if len(details) == MAX_DETAILS:
            break
        if per_kind[row["kind"]] == MAX_DETAILS // 2:
            continue
        per_kind[row["kind"]] += 1
        details.append(row)
    public = _select_public(details, height)
    priority_order = _priority_order(summaries, details, public)
    for row in details:
        del row["_priority"]
        del row["_independent_detection_yaws"]
        del row["_footprint"]
    return {
        "candidates": public,
        "details": details,
        "_priority_order": priority_order,
        "unresolved": unresolved[:MAX_DETAILS],
        "work": {
            "raw_nomination_count": len(candidates),
            "raw_nominations_by_view": dict(Counter(str(row["yaw"]) for row in candidates)),
            "regions_examined": limits["regions_examined"],
            "native_verification_probes": len(seen),
            "verified_nominations": len(proposals),
            "distinct_regions": len(groups),
            "merged_nominations": len(proposals) - len(groups),
            "details_retained": len(details),
            "obstructed_regions": len(unresolved),
            "first_packet_regions": len(public),
        },
    }

