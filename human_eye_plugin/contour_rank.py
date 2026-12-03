"""Bounded current-scene contour proposals and source-backed first-look ordering."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from heapq import heappop, heappush
from math import ceil, dist, isfinite, radians, sin, cos
from sys import getsizeof
from time import perf_counter_ns

import numpy as np

# Preserve the native 017 ray budget. Distances are fractions of measured whole-object height.
HEIGHT_PIXELS = 288
NARROW_GRID_MAX_WIDTH = 500
MAX_GRID_WIDTH = 768
ANGLES = (0, 25, -25, 90, -90, 155, -155, 180)
MAX_DETAILS = 12
MAX_PUBLIC_REGIONS = 4
MAX_VERIFICATION_TRIALS = 48
MAX_RAW_REGIONS_PER_VIEW = 18
LOCAL_PEAK_VERIFICATION_RESERVE = 8
LOCAL_PEAK_VIEW_RESERVE = 2
MIN_SUPPORTED_GRID_ROWS = 4
MIN_SUPPORTED_PATCH_POINTS = 8
MIN_LOCAL_SILHOUETTE = .006
MIN_LOCAL_DEPTH_MIRROR = .004
MIN_LOCAL_DEPTH_BOWL = .0025
PATCH_SEPARATION = .055
THRESHOLD_BORDER_PX = 2
_RECESS_SURROUND_RADIUS = 8
_MAX_PRECAP_RECESSES = 256
_PRECAP_TRIAL = "_precap_recess_trial"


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
    def up(self):
        return np.array([0., 0., 1.])

    @property
    def center(self):
        return np.asarray(self.pivot) + self.near*self.back

    def ray(self, row, col):
        return self.center + (col+.5-.5*self.width)*self.step*self.right + \
               (.5*self.height-row-.5)*self.step*self.up, -self.back

    def project(self, point):
        pos = np.asarray(point)-self.center
        col = pos @ self.right / self.step + .5*self.width - .5
        row = self.height*.5 - pos[2]/self.step - .5
        return row, col, -(pos @ self.back)

    def public(self):
        return {"yaw_degrees": self.yaw,"width":self.width,"height":self.height,
                "world_center":list(self.pivot),"camera_range_before_aim_point":self.near,
                "world_step_per_pixel":self.step,"camera_right":self.right.tolist(),"camera_back":self.back.tolist(),
                "up_world":self.up.tolist(),"pixel_sample":"integer array indices, pixel centers"}


def views(world, *, allow_wide=False):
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
    width_limit = MAX_GRID_WIDTH if allow_wide else NARROW_GRID_MAX_WIDTH
    if allow_wide and not isfinite(radius/step):
        raise ValueError("unusually_wide_subject_outside_registered_scan_budget")
    grid_w = 2*(ceil(radius/step)+6)
    if grid_w > width_limit:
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


_NEIGHBORS_8 = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1), (-1, 1), (1, -1))
_LOCAL_PEAK = "local_peak"
_ORDINARY = "ordinary"
_MIN_PEAK_PROMINENCE = .10 * (.55 * MIN_LOCAL_DEPTH_BOWL + .72 * MIN_LOCAL_DEPTH_MIRROR)


def _extent(points):
    rows, columns = zip(*points)
    return min(columns), min(rows), max(columns) + 1, max(rows) + 1


def _local_extent(extent, shape):
    left, top, right, bottom = extent
    width, height = right - left - 1, bottom - top - 1
    return 2 <= width <= .30 * shape[1] and 2 <= height <= .18 * shape[0]


def _recess_proposal(members, weight, bowl, local_mirror, *, source=_ORDINARY):
    order = sorted(members, key=lambda point: (-weight[point], point))
    y, x = order[0]
    return {"kind": "local_recess_of_visible_surface", "row": int(y), "column": int(x),
            "score": float(weight[y, x] + .00024 * min(32, len(members))),
            "extent_px": list(map(int, _extent(members))),
            "sign": "behind_wider_local_surface", "amount_world": float(bowl[y, x]),
            "mirror_local_contrast_world": float(local_mirror[y, x]),
            "support_pixels": len(members), "grid_samples": [[int(r), int(c)] for r, c in order[:11]],
            **({"_nomination_source": _LOCAL_PEAK} if source == _LOCAL_PEAK else {})}


def _compact_peak(members, weight):
    """Extract one connected upper-half core of an oversized response."""
    cells = {point: float(weight[point]) for point in members}
    seed = min(cells, key=lambda point: (-cells[point], point))
    high, low = cells[seed], min(cells.values())
    prominence = high - low
    scratch = getsizeof(cells) + len(cells) * getsizeof(high)
    if prominence < _MIN_PEAK_PROMINENCE:
        return None, "low_prominence", prominence, scratch
    cutoff = low + prominence * .5
    core = [seed]
    unseen = {point for point, value in cells.items() if value >= cutoff}
    unseen.remove(seed)
    for y, x in core:
        for dy, dx in _NEIGHBORS_8:
            neighbor = (y + dy, x + dx)
            if neighbor in unseen:
                unseen.remove(neighbor)
                core.append(neighbor)
    # A single regional maximum is supported by the whole connected crest.
    # Disconnected tied crests have no stable single representative.
    scratch += getsizeof(unseen) + getsizeof(core)
    tie = high - 32 * np.spacing(max(1., abs(high)))
    if any(cells[point] >= tie for point in unseen):
        return None, "ambiguous_equal_peaks", prominence, scratch
    if len(core) < MIN_SUPPORTED_PATCH_POINTS:
        return None, "insufficient_core", prominence, scratch
    if not _local_extent(_extent(core), weight.shape):
        return None, "oversized_or_thin_core", prominence, scratch
    return core, "compact_core", prominence, scratch


def raw_depth(depth, peer, normal_alignment, view, h, *, peak_work=None):

    own=np.isfinite(depth)
    paired=np.isfinite(peer[:,::-1])
    valid=own & paired
    mirror=np.subtract(depth,peer[:,::-1],out=np.zeros(depth.shape),where=valid)
    # Actual concavity against a wider neighborhood on the subject-facing side.
    outer,outer_size=box_average(depth,own,_RECESS_SURROUND_RADIUS)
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
    passing_points = list(map(tuple, np.argwhere(passing)))
    all_points = set(passing_points)
    regions = []
    for seed in passing_points:
        if seed not in all_points:
            continue
        members = [seed]
        all_points.remove(seed)
        for y, x in members:
            for dy, dx in _NEIGHBORS_8:
                cell = (y + dy, x + dx)
                if cell in all_points:
                    members.append(cell)
                    all_points.remove(cell)
        if len(members) < MIN_SUPPORTED_PATCH_POINTS:
            continue
        extent = _extent(members)
        if extent[2] - extent[0] < 3 or extent[3] - extent[1] < 3:
            continue
        if _local_extent(extent, depth.shape):
            regions.append(_recess_proposal(members, weight, bowl, local_mirror))
            continue
        if peak_work is None:
            continue
        peak_work["oversized_components"] += 1
        peak_work["oversized_support_pixels"] += len(members)
        started = perf_counter_ns()
        core, result, prominence, scratch = _compact_peak(members, weight)
        peak_work["peak_extraction_ns"] += perf_counter_ns() - started
        peak_work["largest_peak_scratch_bytes"] = max(peak_work["largest_peak_scratch_bytes"], scratch)
        peak_work[result] += 1
        examples = peak_work["peak_cores"]
        core_extent = list(map(int, _extent(core))) if core is not None else None
        examples.append([float(prominence), result, list(map(int, extent)), len(members),
                         core_extent, len(core) if core is not None else 0])
        examples.sort(key=lambda row: row[0], reverse=True)
        del examples[3:]
        if core is not None:
            regions.append(_recess_proposal(core, weight, bowl, local_mirror, source=_LOCAL_PEAK))
    return regions




def _proposal_order(hit):
    return (-hit["score"], ANGLES.index(hit["yaw"]), hit["kind"], hit["row"], hit["column"])



def _nomination_source(hit):
    return hit.get("_nomination_source", _ORDINARY)


def _quota(rows, maximum, reserved):
    """Reserve space for compact peaks and return unused capacity either way."""
    ordinary, peaks = [], []
    for hit in rows:
        (peaks if _nomination_source(hit) == _LOCAL_PEAK else ordinary).append(hit)
    peak_count = min(len(peaks), max(reserved, maximum - len(ordinary)))
    return sorted(ordinary[:maximum - peak_count] + peaks[:peak_count], key=_proposal_order)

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


def _precap_key(item):
    return [item["yaw"], item["kind"], item["row"], item["column"], _nomination_source(item)]


def _ordinary_recess(item):
    return item["kind"] == _KINDS[1] and _nomination_source(item) == _ORDINARY


def _grid_points(view, pixels, distances):
    rows, cols = pixels.T
    return (view.center + (cols + .5 - .5 * view.width)[:, None] * view.step * view.right
            + (.5 * view.height - rows - .5)[:, None] * view.step * view.up
            - distances[:, None] * view.back)


def _reprojected_first_depth(view, points, depth, alignment):
    relative = points - view.center
    rows = view.height * .5 - relative[:, 2] / view.step - .5
    columns = relative @ view.right / view.step + .5 * view.width - .5
    expected = -(relative @ view.back)
    r = np.rint(rows).astype(np.intp)
    c = np.floor(columns).astype(np.intp)
    valid = (0 <= r) & (r < view.height) & (0 <= c) & (c + 1 < view.width)
    r, c, rows, cols, expected = r[valid], c[valid], rows[valid], columns[valid], expected[valid]
    left, right = depth[r, c], depth[r, c + 1]
    facing = np.minimum(alignment[r, c], alignment[r, c + 1])
    finite = np.isfinite(left) & np.isfinite(right) & (expected > 0) & (facing > .32)
    r, c, rows, cols, expected = r[finite], c[finite], rows[finite], cols[finite], expected[finite]
    left, right, facing = left[finite], right[finite], facing[finite]
    # Interpolate between two real adjacent first depths on the same row.  Use a
    # roundoff allowance for the binary32 rays, not a world-distance band that can
    # make another nearby layer look like the projected point.  This is a
    # scheduling hint; select() still proves full-scene visibility and ownership.
    fraction = cols - c
    depth_on_row = left + fraction * (right - left)
    magnitude = np.maximum(np.maximum(left, right), np.abs(view.center).max())
    roundoff = 64 * np.finfo(np.float32).eps * magnitude
    # A jump larger than the steepest slope supported by the two sampled
    # normals is an unresolved boundary rather than an interpolating surface.
    slope = np.sqrt(np.maximum(0., 1. / facing ** 2 - 1.))
    consistent = ((abs(rows - r) * view.step <= roundoff)
                  & (abs(depth_on_row - expected) <= roundoff)
                  & (abs(right - left) <= slope * view.step + roundoff)
                  & (roundoff <= view.step / 64))
    return sorted({(int(row), int(col)) for row, col in zip(r[consistent], np.rint(cols[consistent]), strict=True)})


def _scheduled_recess_heights(schedule, camera):
    heights = []
    for row in schedule:
        if row["kind"] == _KINDS[1]:
            view = camera[row["yaw"]]
            heights.extend(view.pivot[2] + (.5 * view.height - y - .5) * view.step
                           for y, _ in row["grid_samples"])
    return np.asarray(heights)


def _precap_recess_trial(candidates, omitted, depths, alignments, camera, checkpoint, audit):
    if not omitted:
        return candidates
    scheduled = _quota(candidates, MAX_VERIFICATION_TRIALS, LOCAL_PEAK_VERIFICATION_RESERVE)
    heights = _scheduled_recess_heights(scheduled, camera)
    victim = next((row for row in reversed(scheduled) if _ordinary_recess(row)), None)
    if victim is None:
        return candidates
    scheduled_ids = {id(row) for row in scheduled}
    # The raw view roster may only exchange an ordinary row that was already
    # outside the verification schedule. The 48 actual trials exchange one other
    # ordinary recess, protecting outlines and the existing compact-peak reserve.
    available = {row["yaw"]: row for row in candidates
                 if id(row) not in scheduled_ids and _nomination_source(row) == _ORDINARY}
    proposals = []
    for row in omitted:
        view = camera[row["yaw"]]
        if row["yaw"] in available:
            pixels = np.asarray(row["grid_samples"], dtype=np.intp)
            z = view.pivot[2] + (.5 * view.height - pixels[:, 0] - .5) * view.step
            gap = float(np.min(abs(z[:, None] - heights))) / view.step
            # The two wider response neighborhoods must leave a genuinely
            # uncovered band. All eight cameras use the same registered up axis.
            if gap > 2 * _RECESS_SURROUND_RADIUS:
                proposals.append((gap, row, pixels))
    audit["uncovered_recesses"] = len(proposals)
    for gap, row, pixels in sorted(proposals, key=lambda item: (-item[0], _proposal_order(item[1]))):
        if checkpoint is not None:
            checkpoint()
        view = camera[row["yaw"]]
        values = depths[view.yaw][pixels[:, 0], pixels[:, 1]]
        if not np.isfinite(values).all():
            continue
        points = _grid_points(view, pixels, values)
        for alternate, alternate_view in camera.items():
            separation = abs((alternate - view.yaw + 180) % 360 - 180)
            if not 20 <= separation <= _DETECTION_ARC_DEGREES:
                continue
            audit["independent_view_checks"] += 1
            audit["projected_addresses"] += len(points)
            hits = _reprojected_first_depth(alternate_view, points, depths[alternate], alignments[alternate])
            if len(hits) <= len(points) // 2:
                continue
            evict = available[view.yaw]
            audit.update({"admitted": _precap_key(row), "displaced_per_view": _precap_key(evict),
                          "displaced_verification": _precap_key(victim), "gap_px": gap,
                          "independent_yaw": alternate, "projected_agreeing_addresses": hits})
            return [{**row, _PRECAP_TRIAL: True} if item is evict else item for item in candidates]
    return candidates


def scan(depths, alignments, camera, h, *, profile="ranked", diagnostics=None, checkpoint=None):
    """Nominate from the current subject only. Validate visibility separately."""
    if profile not in {"legacy", "wide", "ranked"}:
        raise ValueError("unknown_contour_nomination_profile")
    candidates, by_view = [], {}
    omitted_recesses = []
    precap = {"ordinary_recesses_below_view_cap": 0, "uncovered_recesses": 0, "independent_view_checks": 0,
              "projected_addresses": 0, "precap_limit": _MAX_PRECAP_RECESSES, "admitted": None}
    for angle in ANGLES:
        if checkpoint is not None:
            checkpoint()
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
        peak_work = None
        if profile == "ranked":
            peak_work = Counter()
            peak_work["peak_cores"] = []
        patches = raw_depth(depth, peer, alignment, view, h, peak_work=peak_work)
        rows = sorted(({"yaw": angle, **row} for row in outline + patches), key=_proposal_order)
        selected = (_quota(rows, MAX_RAW_REGIONS_PER_VIEW, LOCAL_PEAK_VIEW_RESERVE)
                    if peak_work is not None else rows[:MAX_RAW_REGIONS_PER_VIEW])
        if peak_work is not None:
            proposed = sum(_nomination_source(hit) == _LOCAL_PEAK for hit in rows)
            admitted = sum(_nomination_source(hit) == _LOCAL_PEAK for hit in selected)
            admitted_ids = {id(hit) for hit in selected}
            dropped = {}
            for hit in rows:
                if id(hit) not in admitted_ids:
                    if _ordinary_recess(hit):
                        precap["ordinary_recesses_below_view_cap"] += 1
                        if len(omitted_recesses) < _MAX_PRECAP_RECESSES:
                            omitted_recesses.append(hit)
                    examples = dropped.setdefault(_nomination_source(hit), [])
                    if len(examples) < 2:
                        examples.append([hit["kind"], hit["row"], hit["column"]])
            ordinary = len(rows) - proposed
            ordinary_kept = len(selected) - admitted
            by_view[str(angle)] = {**peak_work, "ordinary_proposed": ordinary, "peak_proposed": proposed,
                                   "ordinary_kept": ordinary_kept, "peak_kept": admitted,
                                   "ordinary_dropped": ordinary - ordinary_kept, "peak_dropped": proposed - admitted,
                                   "top_view_cap_discards": dropped}
        candidates.extend(selected)
    start = perf_counter_ns()
    if precap["ordinary_recesses_below_view_cap"] <= _MAX_PRECAP_RECESSES:
        candidates = _precap_recess_trial(candidates, omitted_recesses, depths, alignments, camera, checkpoint, precap)
    else:
        precap["unavailable"] = "too_many_pre_cap_recesses"
    precap["matching_ns"] = perf_counter_ns() - start
    if diagnostics is not None:
        diagnostics["by_view"] = by_view
        if profile == "ranked":
            diagnostics["precap_recess_support"] = precap
    return sorted(candidates, key=_proposal_order)


_VISIBLE = "verified_visible_native_surface"
_BLOCKED = "blocked_by_other_scene_geometry"
_COMMON = frozenset({0, 25, -25})
_KINDS = ("localized_outline_turn", "local_recess_of_visible_surface")
_DETECTION_ARC_DEGREES = 90
_MAX_OPPOSING_ROWS = 32
_MAX_SECTION_TRIANGLES = 32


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


class _SurfaceSupport:
    """Bounded edge-midpoint path upper bounds on the current ordered mesh."""

    MAX_NODES_PER_ADDRESS = 1536
    MAX_NODES = 65_536

    def __init__(self, world, triangles, limit, check):
        self.world = world
        self.triangles = triangles
        self.limit = limit
        self.check = check
        self.twins = None
        self.adjacent = {}
        self.valid_triangles = {}
        self.midpoints = {}
        self.paths = {}
        self.counts = Counter(dict.fromkeys((
            "index_builds", "index_edges", "index_ns", "index_array_bytes", "index_work_array_bytes",
            "adjacency_queries", "adjacency_cache_hits", "adjacency_edges_visited", "adjacency_ns",
            "local_comparisons", "euclidean_point_pairs", "eligible_point_pairs", "tested_point_pairs",
            "path_queries", "path_cache_hits", "path_nodes", "path_limits_reached",
            "path_search_ns", "comparison_ns"), 0))

    def metrics(self):
        return {**self.counts,
                "adjacency_cache_rows": len(self.adjacent),
                "triangle_validity_cache_rows": len(self.valid_triangles),
                "edge_midpoint_cache_rows": len(self.midpoints),
                "path_cache_rows": len(self.paths),
                "path_cache_edge_distances": sum(len(paths) for paths in self.paths.values()),
                "cache_container_bytes": sum(getsizeof(cache) for cache in (
                    self.adjacent, self.valid_triangles, self.midpoints, self.paths))
                    + sum(getsizeof(row) for cache in (self.adjacent, self.midpoints, self.paths)
                          for row in cache.values()),
                "path_nodes_per_address_limit": self.MAX_NODES_PER_ADDRESS,
                "total_path_node_limit": self.MAX_NODES}

    def _index(self):
        start = perf_counter_ns()
        faces = self.triangles
        source = faces.reshape(-1)
        target = np.roll(faces, -1, axis=1).reshape(-1)
        left = np.minimum(source, target).astype(np.uint64)
        right = np.maximum(source, target).astype(np.uint64)
        left <<= np.uint64(32)
        left |= right
        order = np.argsort(left)
        sorted_keys = left[order]
        consecutive = sorted_keys[1:] == sorted_keys[:-1]
        repeated = np.pad(consecutive, 1)
        lone_pairs = np.flatnonzero(repeated[1:-1] & ~repeated[:-2] & ~repeated[2:])
        a, b = order[lone_pairs], order[lone_pairs + 1]
        manifold = ((a // 3 != b // 3) & (source[a] != target[a]) &
                    (source[a] == target[b]) & (source[b] == target[a]))
        a, b = a[manifold], b[manifold]
        twins = np.full(len(source), -1, np.int32)
        twins[a], twins[b] = b, a
        self.twins = twins
        self.counts.update(index_builds=1, index_edges=len(twins), index_ns=perf_counter_ns()-start,
                           index_array_bytes=twins.nbytes,
                           index_work_array_bytes=sum(x.nbytes for x in (target, left, right, order, sorted_keys,
                                                                         consecutive, repeated, lone_pairs,
                                                                         a, b, manifold, twins)))
        self.check()

    def _triangle_valid(self, triangle):
        valid = self.valid_triangles.get(triangle)
        if valid is None:
            a, b, c = self.world[self.triangles[triangle]]
            ux, uy, uz = b-a
            vx, vy, vz = c-a
            cross = (uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx)
            valid = bool(any(cross) and all(map(isfinite, cross)))
            self.valid_triangles[triangle] = valid
        return valid

    def _edges(self, triangle):
        self.counts["adjacency_queries"] += 1
        previous = self.adjacent.get(triangle)
        if previous is not None:
            self.counts["adjacency_cache_hits"] += 1
            return previous
        start = perf_counter_ns()
        result = []
        if self._triangle_valid(triangle):
            for slot in range(3 * triangle, 3 * triangle + 3):
                self.counts["adjacency_edges_visited"] += 1
                twin = int(self.twins[slot])
                if twin != -1 and self._triangle_valid(twin // 3):
                    other = self.triangles[twin // 3]
                    # A reversed duplicate face can otherwise masquerade as a second side.
                    if self.triangles[triangle, (slot % 3 + 2) % 3] == other[(twin % 3 + 2) % 3]:
                        continue
                    canonical = min(slot, twin)
                    if canonical not in self.midpoints:
                        a = self.triangles[triangle, slot % 3]
                        b = self.triangles[triangle, (slot % 3 + 1) % 3]
                        self.midpoints[canonical] = tuple(self.world[a] * .5 + self.world[b] * .5)
                    result.append(canonical)
        edges = tuple(result)
        self.adjacent[triangle] = edges
        self.counts["adjacency_ns"] += perf_counter_ns() - start
        return edges

    def _distances(self, witness, *, predecessors=None):
        self.counts["path_queries"] += 1
        address = (witness["yaw"], *witness["pixel_rc"])
        retained = self.paths.get(address) if predecessors is None else None
        if retained is not None:
            self.counts["path_cache_hits"] += 1
            return retained
        start = perf_counter_ns()
        remaining = min(self.MAX_NODES_PER_ADDRESS, self.MAX_NODES - self.counts["path_nodes"])
        if remaining <= 0:
            self.counts["path_limits_reached"] += 1
            return {}
        if self.twins is None:
            self._index()
        origin = witness["xyz_world"]
        scheduled = {edge: dist(origin, self.midpoints[edge]) for edge in self._edges(witness["triangle"])}
        heap = [(distance, edge) for edge, distance in scheduled.items() if distance <= self.limit]
        heap.sort()
        scanned = {}
        while heap and len(scanned) < remaining:
            distance, edge = heappop(heap)
            if edge in scanned:
                continue
            scanned[edge] = distance
            if len(scanned) % 128 == 0:
                self.check()
            twin = int(self.twins[edge])
            for triangle in (edge // 3, twin // 3):
                for nxt in self._edges(triangle):
                    if nxt == edge or nxt in scanned:
                        continue
                    estimate = distance + dist(self.midpoints[edge], self.midpoints[nxt])
                    if estimate <= self.limit and estimate < scheduled.get(nxt, float("inf")):
                        scheduled[nxt] = estimate
                        heappush(heap, (estimate, nxt))
                        if predecessors is not None:
                            predecessors[nxt] = edge
        self.counts["path_nodes"] += len(scanned)
        self.counts["path_limits_reached"] += bool(heap)
        self.counts["path_search_ns"] += perf_counter_ns() - start
        if predecessors is None:
            self.paths[address] = scanned
        else:
            # Counts container payload only. Python objects referenced by these
            # structures and allocator overhead are not included.
            self.counts["outline_path_containers_peak_bytes"] = max(
                self.counts["outline_path_containers_peak_bytes"],
                sum(getsizeof(container) for container in (scheduled, heap, scanned, predecessors)))
        return scanned

    def outline_path(self, a, b):
        """Return a path certificate using only original oppositely oriented shared edges."""
        if a["triangle"] == b["triangle"]:
            return {"world_length": dist(a["xyz_world"], b["xyz_world"]), "shared_edges": []}
        predecessors = {}
        before = self.counts["path_limits_reached"]
        reached = self._distances(a, predecessors=predecessors)
        if self.counts["path_limits_reached"] != before:
            return None
        best = min(((reached[edge] + dist(b["xyz_world"], self.midpoints[edge]), edge)
                    for edge in self._edges(b["triangle"]) if edge in reached), default=None)
        if best is None or best[0] > self.limit:
            return None
        length, edge = best
        edges = []
        while edge is not None:
            edges.append([edge, int(self.twins[edge])])
            edge = predecessors.get(edge)
        return {"world_length": length, "shared_edges": edges[::-1]}

    def _short_path(self, a, b):
        if a["triangle"] == b["triangle"]:
            # The caller already proved the direct segment fits the distance budget.
            return True
        if self.triangles is None:
            return False
        reached = self._distances(a)
        if not reached:
            return False
        return any(edge in reached and reached[edge] + dist(b["xyz_world"], self.midpoints[edge]) <= self.limit
                   for edge in self._edges(b["triangle"]))

    def compare(self, left, right):
        start = perf_counter_ns()
        self.counts["local_comparisons"] += 1
        need_left, need_right = len(left) // 2 + 1, len(right) // 2 + 1
        first = np.asarray([w["xyz_world"] for w in left])
        second = np.asarray([w["xyz_world"] for w in right])
        distances = np.sum((first[:, None, :] - second[None, :, :]) ** 2, axis=2)
        possible = distances <= self.limit ** 2
        self.counts["euclidean_point_pairs"] += possible.size
        self.counts["eligible_point_pairs"] += int(np.count_nonzero(possible))
        covered_left, covered_right = set(), set()
        distance_sufficient = (np.count_nonzero(possible.any(axis=1)) >= need_left
                               and np.count_nonzero(possible.any(axis=0)) >= need_right)
        if distance_sufficient:
            for a, options in enumerate(possible):
                for b in np.flatnonzero(options):
                    if a in covered_left and b in covered_right:
                        continue
                    self.counts["tested_point_pairs"] += 1
                    if self._short_path(left[a], right[b]):
                        covered_left.add(a)
                        covered_right.add(int(b))
                    if len(covered_left) >= need_left and len(covered_right) >= need_right:
                        break
                if len(covered_left) >= need_left and len(covered_right) >= need_right:
                    break
        self.counts["comparison_ns"] += perf_counter_ns() - start
        return len(covered_left), len(covered_right), distance_sufficient


def _recess_detections(group, primary, surface):
    signal = primary["proposal"]
    comparisons = []
    compatible = [primary]
    direct = _unique(primary["direct"])
    for item in group:
        proposal = item["proposal"]
        if (proposal["yaw"] == signal["yaw"]
                or any(proposal[key] != signal[key] for key in ("kind", "sign"))):
            continue
        samples = _unique(item["direct"])
        left, right, possible = surface.compare(direct, samples)
        supported = 2 * left > len(direct) and 2 * right > len(samples)
        comparisons.append({"yaw": proposal["yaw"], "row": proposal["row"], "column": proposal["column"],
                            "triangle": samples[0]["triangle"], "sample_count": len(samples),
                            "representative_covered": left, "proposal_covered": right,
                            "distance_majorities_possible": bool(possible), "supported": supported})
        if supported:
            compatible.append(item)
    yaws = sorted({item["proposal"]["yaw"] for item in compatible}, key=ANGLES.index)
    best = (signal["yaw"],)
    for start in yaws:
        arc = tuple(yaw for yaw in yaws if (yaw - start) % 360 <= _DETECTION_ARC_DEGREES)
        if signal["yaw"] in arc and len(arc) > len(best):
            best = arc
    votes = [item for item in compatible if item["proposal"]["yaw"] in best]
    audit = {"representative_triangle": direct[0]["triangle"], "representative_sample_count": len(direct),
             "comparisons": comparisons}
    return best, votes, audit


def _common_view_witnesses(votes, source_identity):
    # The producer already verified these first hits against the registered
    # cameras and current full scene. A nearby hit in another view only counts
    # here if it also re-observes the anchor's current ordered triangle.
    def current(witness):
        return (witness["status"] == _VISIBLE
                and (source_identity is None
                     or (witness.get("source_object_id"), witness.get("source_uid")) == source_identity))

    result = {}
    for item in votes:
        for witness in item["direct"]:
            yaw = witness["yaw"]
            if yaw in _COMMON and current(witness):
                result.setdefault(yaw, {"witness": witness})
    for item in votes:
        anchor = item["direct"][0]
        if not current(anchor):
            continue
        for witness in item["alternate"]:
            yaw = witness["yaw"]
            if (yaw in _COMMON and yaw not in result and current(witness)
                    and witness["triangle"] == anchor["triangle"] and witness["vertices"] == anchor["vertices"]):
                result[yaw] = {"witness": witness, "direct_anchor": anchor}
    return result


def _summarize(group, height, surface, source_identity):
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
    support_audit = None
    common_view_witnesses = {}
    if main["kind"] == _KINDS[1]:
        independent, votes, support_audit = _recess_detections(group, primary, surface)
        common_view_witnesses = _common_view_witnesses(votes, source_identity)
        score = max(item["proposal"]["score"] for item in votes)
        contributing_views = {w["yaw"] for item in votes for w in item["direct"] + item["alternate"]
                              if w["status"] == _VISIBLE}
    else:
        independent = _independent_detections(group, primary, height)
        score = max(item["proposal"]["score"] for item in group)
        contributing_views = angle_counts
    priority = (int(multi), int(common_count >= 3), len(independent), score + .002 * min(3, len(contributing_views)))
    return {
        **{k: v for k, v in main.items() if k not in ("grid_samples", "_nomination_source")},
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
        "_nomination_source": _nomination_source(main),
        "_independent_detection_yaws": list(independent),
        "_surface_support": support_audit,
        "_common_view_witnesses": common_view_witnesses,
        "_footprint": [w["xyz_world"] for w in _unique(visible + alternate)],
    }


def _recess_priority_barrier(row):
    if row.get("kind") != _KINDS[1] or row.get("sign") != "behind_wider_local_surface":
        return "other_surface_signal"
    if row.get("status") != "suggested_review" or row.get("artistic_defect_confirmed") is not False:
        return "not_a_review_suggestion"
    if tuple(row.get("_priority", ())[:2]) != (1, 1):
        return "insufficient_current_view_addresses"
    checks = row.get("checks", {})
    if checks.get("blocked_addresses") != 0 or checks.get("partly_obstructed") is not False:
        return "obstructed_or_unverified_visibility"
    common = _COMMON.intersection(row.get("_independent_detection_yaws", ()))
    if len(common) < 2:
        return "insufficient_independent_common_detections"
    support = row.get("_surface_support") or {}
    if not any(comparison.get("supported") is True and comparison.get("yaw") in common
               for comparison in support.get("comparisons", ())):
        return "no_corroborating_surface_comparison"
    for metric in (row.get("amount_world"), row.get("mirror_local_contrast_world")):
        if type(metric) not in (int, float) or not isfinite(metric) or metric <= 0:
            return "unusable_physical_measurement"
    if not row.get("_common_view_witnesses"):
        return "no_verified_common_view_coverage"
    return None


def _order_recess_run(details, start, stop):
    run = details[start:stop]
    metrics = [(row["amount_world"], row["mirror_local_contrast_world"]) for row in run]
    coverage = [frozenset(row["_common_view_witnesses"]) for row in run]
    dominators = [set() for _ in run]
    for i, (depth, contrast) in enumerate(metrics):
        for j in range(i + 1, len(metrics)):
            other_depth, other_contrast = metrics[j]
            if (depth, contrast) == (other_depth, other_contrast):
                continue
            if depth >= other_depth and contrast >= other_contrast:
                dominators[j].add(i)
            elif other_depth >= depth and other_contrast >= contrast:
                dominators[i].add(j)
    pending = list(range(len(metrics)))
    ordered = []
    while pending:
        # To move forward, a detail must cover every earlier pending detail.
        # Comparing only to a proposed neighbor can jump an uncovered detail.
        required = set()
        eligible = []
        for i in pending:
            if required <= coverage[i]:
                eligible.append(i)
            required.update(coverage[i])
        eligible_set = set(eligible)
        first = next(i for i in eligible if dominators[i].isdisjoint(eligible_set))
        pending.remove(first)
        ordered.append(start + first)
    n = len(metrics)
    return ordered, n * (n - 1) // 2


def _select_public(details, height, *, audit=None):
    started = perf_counter_ns()
    barriers = [_recess_priority_barrier(row) for row in details]
    ordered = []
    comparison_count = 0
    start = 0
    for i, reason in enumerate([*barriers, "end"]):
        if reason is None:
            continue
        if i > start:
            run, compared = _order_recess_run(details, start, i)
            ordered.extend(run)
            comparison_count += compared
        if i < len(details):
            ordered.append(i)
        start = i + 1
    if audit is not None:
        audit.update(comparison_count=comparison_count, ordering_ns=perf_counter_ns() - started,
                     ordered_detail_ordinals=[i + 1 for i in ordered])

    public = []
    suppressed = {}
    # Keep the existing spatial suppression and four-region limit after ordering.
    for i in ordered:
        duplicate = next((chosen for chosen in public if _repeated_public_area(details[i], details[chosen], height)), None)
        if duplicate is not None:
            suppressed[i] = duplicate
            continue
        public.append(i)
        if len(public) == MAX_PUBLIC_REGIONS:
            break
    if audit is not None:
        audit["issued_detail_ordinals"] = [i + 1 for i in public]
        audit["details"] = [
            {"detail_ordinal": i + 1, "ordering_barrier": reason,
             "common_view_witnesses": [row["_common_view_witnesses"][yaw] for yaw in ANGLES
                                       if yaw in row.get("_common_view_witnesses", {})],
             **({"duplicate_of_detail_ordinal": suppressed[i] + 1} if i in suppressed else {})}
            for i, (row, reason) in enumerate(zip(details, barriers, strict=True))
        ]
    return [details[i] for i in public]


class _OutlineContinuity:
    """Current short paths and conservative component separation for issued outlines."""

    MAX_VERTICES = 150_000
    MAX_TRIANGLES = 250_000

    def __init__(self, surface, source_identity):
        self.surface = surface
        self.source_identity = source_identity
        self.step = surface.limit / 6
        self.coordinates = None
        self.parents = None
        self.work = Counter(dict.fromkeys(("component_vertices", "coincident_vertex_rows",
                                           "component_faces", "component_edges", "component_ns",
                                           "component_array_bytes", "component_parent_bytes",
                                           "component_work_array_bytes", "component_work_list_bytes"), 0))

    def _root(self, vertex):
        while self.parents[vertex] >= 0:
            parent = self.parents[vertex]
            if self.parents[parent] >= 0:
                self.parents[vertex] = self.parents[parent]
            vertex = parent
        return vertex

    def _join(self, left, right):
        a, b = self._root(left), self._root(right)
        if a == b:
            return
        if self.parents[b] < self.parents[a]:
            a, b = b, a
        self.parents[a] += self.parents[b]
        self.parents[b] = a

    def _components(self):
        start = perf_counter_ns()
        self.surface.check()
        world, faces = self.surface.world, self.surface.triangles
        # Connect even at a shared vertex, including exact coordinate duplicates.
        # This can only withhold a separation certificate at contact or a seam.
        # It never supplies an edge for a continuous-surface path.
        positions, self.coordinates = np.unique(world, axis=0, return_inverse=True)
        self.parents = [-1] * len(positions)
        chunk_rows = 1024
        work_array_bytes = work_list_bytes = 0
        for i in range(0, len(faces), chunk_rows):
            self.surface.check()
            indices = self.coordinates[faces[i:i + chunk_rows]]
            triples = indices.tolist()
            work_array_bytes = max(work_array_bytes, indices.nbytes)
            # Conservative size of the lists and three Python integers per row.
            work_list_bytes = max(work_list_bytes, getsizeof(triples) + len(triples) *
                                  (getsizeof(triples[0]) + 3 * getsizeof(0)))
            for a, b, c in triples:
                self._join(a, b)
                self._join(a, c)
        self.work.update(component_vertices=len(world), coincident_vertex_rows=len(world) - len(positions),
                         component_faces=len(faces), component_edges=2 * len(faces),
                         component_ns=perf_counter_ns() - start,
                         component_array_bytes=self.coordinates.nbytes,
                         component_parent_bytes=getsizeof(self.parents) + len(self.parents) * getsizeof(0),
                         component_work_array_bytes=positions.nbytes + work_array_bytes,
                         component_work_list_bytes=work_list_bytes)

    def _source_point(self, sample):
        identity = sample.get("source_object_id"), sample.get("source_uid")
        row = sample.get("triangle")
        if (sample["status"] != _VISIBLE or (self.source_identity is not None and identity != self.source_identity)
                or type(row) is not int or not 0 <= row < len(self.surface.triangles)):
            return None
        indices = self.surface.triangles[row]
        if indices.tolist() != sample.get("vertices") or not self.surface._triangle_valid(row):
            return None
        barycentric = np.asarray(sample.get("barycentric"))
        witness = np.asarray(sample.get("xyz_world"))
        if (barycentric.shape != (3,) or witness.shape != (3,) or not np.isfinite(barycentric).all()
                or not np.isfinite(witness).all() or np.min(barycentric) <= 0
                or abs(barycentric.sum() - 1) > 1e-12):
            return None
        vertices = self.surface.world[indices]
        point = (barycentric @ vertices).tolist()
        if dist(witness, point) > self.step * .01:
            return None
        return point, vertices

    def _component_pair(self, samples, vertices):
        # Require positive clearance between the two witnessed faces as well as
        # the point jump. Contact or overlapping bounds supply no split proof.
        left, right = vertices
        clearance = float(np.max(np.maximum(left.min(axis=0) - right.max(axis=0),
                                           right.min(axis=0) - left.max(axis=0))))
        if clearance <= self.step:
            return None
        if self.coordinates is None:
            self._components()
        roots = tuple(sorted(self._root(int(self.coordinates[self.surface.triangles[w["triangle"], 0]]))
                             for w in samples))
        return (roots, clearance) if roots[0] != roots[1] else None

    def classify(self, group, detail):
        pairs = {}
        counts = Counter()
        directions = _COMMON.intersection(detail["_independent_detection_yaws"])
        for item in group:
            proposal = item["proposal"]
            yaw = proposal["yaw"]
            if (yaw not in directions or proposal["kind"] != _KINDS[0] or proposal["sign"] != detail["sign"]):
                continue
            # A nomination samples a single outside outline. A pair must stay
            # on that nomination, with neighboring original rows in its view.
            addresses = set(map(tuple, proposal["grid_samples"][:7]))
            own = sorted((hit for hit in item["direct"] if hit["yaw"] == yaw
                          and tuple(hit["pixel_rc"]) in addresses), key=lambda hit: hit["pixel_rc"])
            for a, b in zip(own, own[1:]):
                if b["pixel_rc"][0] == a["pixel_rc"][0] + 1:
                    key = yaw, *a["pixel_rc"], *b["pixel_rc"]
                    pairs.setdefault(key, ([yaw, proposal["row"], proposal["column"]], (a, b)))

        separated = {}
        nearby = []
        for proposal, samples in pairs.values():
            self.surface.check()
            left, right = (self._source_point(sample) for sample in samples)
            if left is None or right is None:
                counts["unbound_pairs"] += 1
                continue
            points, vertices = zip(left, right)
            jump = dist(*points)
            receipt = {"nomination_yaw_row_column": proposal, "endpoints": list(samples),
                       "reconstructed_points_world": list(points), "point_gap_world": jump}
            if jump <= self.surface.limit:
                nearby.append(receipt)
                continue
            split = self._component_pair(samples, vertices)
            if split is None:
                counts["long_or_contact_unresolved"] += 1
                continue
            roots, clearance = split
            counts["separated_pairs"] += 1
            separated.setdefault(roots, {}).setdefault(
                proposal[0], {**receipt, "component_roots": list(roots),
                              "face_axis_clearance_world": clearance})

        for proof in separated.values():
            if len(proof) >= 2:
                return {"classification": "separated_outline", "pairs_considered": len(pairs),
                        "pair_counts": dict(counts), "certificates": list(proof.values())}
        if separated:
            return {"classification": "unknown", "reason": "unconfirmed_component_jump",
                    "pairs_considered": len(pairs), "pair_counts": dict(counts),
                    "certificates": [row for proof in separated.values() for row in proof.values()]}

        continuous = {}
        before = self.surface.counts["path_limits_reached"]
        reason = "insufficient_directions"
        for receipt in nearby:
            yaw = receipt["nomination_yaw_row_column"][0]
            if yaw in continuous:
                continue
            a, b = ({**witness, "xyz_world": point} for witness, point in zip(
                receipt["endpoints"], receipt["reconstructed_points_world"], strict=True))
            counts["short_path_queries"] += 1
            path = self.surface.outline_path(a, b)
            if self.surface.counts["path_limits_reached"] != before:
                reason = "path_budget_exhausted"
                break
            if path is not None:
                continuous[yaw] = {**receipt, "path": path}
        result = {"pairs_considered": len(pairs), "pair_counts": dict(counts), "certificates": list(continuous.values())}
        if len(continuous) >= 2 and reason != "path_budget_exhausted":
            return {**result, "classification": "continuous_outline"}
        return {**result, "classification": "unknown", "reason": reason}


def _order_public_outlines(public, details, outline_groups, surface, source_identity, audit):
    start = perf_counter_ns()
    ordinals = {id(row): i for i, row in enumerate(details, 1)}
    baseline = [ordinals[id(row)] for row in public]
    slots = [i for i, row in enumerate(public) if row["kind"] == _KINDS[0]]
    before_paths = surface.counts.copy()
    continuity = _OutlineContinuity(surface, source_identity)
    evidence, moves = {}, []
    if (len(slots) >= 2 and surface.world is not None and surface.triangles is not None
            and len(surface.world) <= continuity.MAX_VERTICES and len(surface.triangles) <= continuity.MAX_TRIANGLES):
        for i in slots:
            row = public[i]
            evidence[ordinals[id(row)]] = ({"classification": "unknown", "reason": "partly_obstructed"}
                                         if row["checks"]["partly_obstructed"]
                                         else continuity.classify(outline_groups[id(row)], row))
        # Unknown slots are barriers. Only invert a proved split/continuity pair
        # in adjacent outline slots, even if recess slots lie between them.
        for i, current in enumerate(slots[1:], 1):
            promoted = ordinals[id(public[current])]
            if evidence.get(promoted, {}).get("classification") != "continuous_outline":
                continue
            for previous in reversed(slots[:i]):
                passed = ordinals[id(public[previous])]
                if evidence.get(passed, {}).get("classification") != "separated_outline":
                    break
                moves.append({"promoted_detail": promoted, "passed_detail": passed,
                              "public_slots": [previous + 1, current + 1]})
                public[previous], public[current] = public[current], public[previous]
                current = previous
    audit.update(baseline_detail_ordinals=baseline, issued_detail_ordinals=[ordinals[id(row)] for row in public],
                 outline_slots=[i + 1 for i in slots], relations=moves, evidence=evidence,
                 world_scan_step=continuity.step, short_path_limit_world=surface.limit,
                 work={**continuity.work, "path_work": dict(surface.counts - before_paths),
                       "correspondence_rays": 0, "new_rasters": 0, "ordering_ns": perf_counter_ns() - start})


def _priority_order(summaries, details, public):
    retained = {id(row): ordinal for ordinal, row in enumerate(details, 1)}
    issued = {id(row): ordinal for ordinal, row in enumerate(public, 1)}
    return [
        {"kind": row["kind"], "yaw": row["yaw"], "row": row["row"], "column": row["column"],
         "nearby_independent_detection_yaws": row["_independent_detection_yaws"],
         "detail_ordinal": retained.get(id(row)), "first_reply_ordinal": issued.get(id(row)),
         "source": row["_nomination_source"],
         "score": row["_priority"][-1], "multiple_views_verified": bool(row["_priority"][0]),
         "common_view_addresses_verified": bool(row["_priority"][1]),
         **({"surface_support": row["_surface_support"]} if row["_surface_support"] is not None else {})}
        for row in summaries
    ]


def _continuation_first_hit(witness, cameras, world, triangles, polygons, identity, accuracy):
    yaw, address = witness.get("yaw"), witness.get("pixel_rc")
    triangle = witness.get("triangle")
    if (witness.get("status") != _VISIBLE
            or (witness.get("source_object_id"), witness.get("source_uid")) != identity
            or type(yaw) is not int or yaw not in cameras
            or type(address) is not list or len(address) != 2
            or type(triangle) is not int or not 0 <= triangle < len(triangles)
            or type(witness.get("polygon")) is not int or witness["polygon"] != polygons[triangle]):
        return False
    view = cameras[yaw]
    if any(type(i) is not int or not 0 <= i < limit
           for i, limit in zip(address, (view.height, view.width), strict=True)):
        return False
    indices = triangles[triangle]
    if indices.tolist() != witness.get("vertices") or not all(0 <= i < len(world) for i in indices):
        return False
    vertices = world[indices]
    barycentric, point = witness.get("barycentric"), witness.get("xyz_world")
    if any(type(row) is not list or len(row) != 3 or any(type(x) not in (int, float) for x in row)
           for row in (barycentric, point)):
        return False
    barycentric = np.asarray(barycentric, dtype=np.float64)
    point = np.asarray(point, dtype=np.float64)
    distance = witness.get("camera_ray_distance_world")
    if (not np.isfinite(vertices).all() or not np.isfinite(barycentric).all()
            or not np.isfinite(point).all() or barycentric.min() < -2e-5
            or abs(barycentric.sum() - 1.) > 1e-9
            or type(distance) not in (int, float) or not isfinite(distance) or distance <= 0.):
        return False
    origin, ray = view.ray(*address)
    return bool(np.linalg.norm(point - barycentric @ vertices) <= accuracy
                and np.linalg.norm(point - (origin + distance * ray)) <= accuracy)


def _horizontal_section(surface, triangle, z, epsilon):
    """Return the two open-edge intersections, indexed by original half-edge."""
    if not surface._triangle_valid(triangle):
        return {}
    vertices = surface.world[surface.triangles[triangle]]
    heights = vertices[:, 2] - z
    if not np.isfinite(heights).all() or np.any(abs(heights) <= epsilon):
        return {}
    section = {}
    for i in range(3):
        j = (i + 1) % 3
        a, b = heights[i], heights[j]
        if (a > 0.) != (b > 0.):
            section[3 * triangle + i] = vertices[i] + a / (a - b) * (vertices[j] - vertices[i])
    return section


def _opposing_section(surface, view, front, back, outward, accuracy):
    """Trace the actual row section between two opposite first-hit triangles."""
    row, column = front["pixel_rc"]
    start, _ = view.ray(row, column)
    right = view.right * outward
    near, far = front["triangle"], back["triangle"]
    if near == far:
        return None
    epsilon = max(1., abs(start).max()) * (32 * np.finfo(np.float64).eps)
    if epsilon > view.step * 1e-6:
        return None

    def lateral(point):
        return float((point - start) @ right)

    first = _horizontal_section(surface, near, start[2], epsilon)
    last = _horizontal_section(surface, far, start[2], epsilon)

    def endpoint(section, witness):
        if len(section) != 2:
            return None
        a, b = section.values()
        x, y = lateral(a), lateral(b)
        if min(x, y) >= -epsilon or max(x, y) <= epsilon:
            return None
        point = a + x / (x - y) * (b - a)
        return point if dist(point, witness["xyz_world"]) <= accuracy else None

    front_point, back_point = endpoint(first, front), endpoint(last, back)
    if front_point is None or back_point is None:
        return None
    separation = dist(front_point, back_point)
    if separation <= accuracy:
        return None
    limit = 2 * separation + 2 * view.step
    edge = next(edge for edge, point in first.items() if lateral(point) > epsilon)
    point = first[edge]
    length = dist(front_point, point)
    crossings, edges, triangles = [], [], [near]
    while len(triangles) < _MAX_SECTION_TRIANGLES:
        surface.check()
        if length > limit or not -epsilon <= lateral(point) <= view.step + epsilon:
            break
        twin = int(surface.twins[edge])
        if twin < 0 or min(edge, twin) not in surface._edges(triangles[-1]):
            break
        triangle = twin // 3
        if triangle in triangles:
            break
        triangles.append(triangle)
        crossings.append(point.tolist())
        edges.append([edge, twin])
        if triangle == far:
            length += dist(point, back_point)
            if length <= limit:
                return {"triangles": triangles, "shared_half_edges": edges,
                        "edge_crossings_world": crossings, "endpoint_world": [front_point.tolist(), back_point.tolist()],
                        "length_world": length, "endpoint_distance_world": separation}
            break
        section = _horizontal_section(surface, triangle, start[2], epsilon)
        if len(section) != 2 or twin not in section:
            break
        edge = next(slot for slot in section if slot != twin)
        following = section[edge]
        length += dist(point, following)
        point = following
    return None


def _opposing_yaw(yaw):
    return (yaw + 180) if yaw <= 0 else yaw - 180


def _opposing_view(front, back):
    return (front.yaw == _opposing_yaw(back.yaw)
            and (front.pivot, front.near, front.step, front.height, front.width)
            == (back.pivot, back.near, back.step, back.height, back.width)
            and np.array_equal(front.up, (0., 0., 1.)) and np.array_equal(front.up, back.up)
            and np.allclose(front.right, -back.right, atol=1e-14, rtol=0.)
            and np.allclose(front.back, -back.back, atol=1e-14, rtol=0.))


def _opposing_contour(blocked, published, receipts, cameras, depths, surface, current, accuracy,
                       *, supplement=None):
    """Use only direct first hits from this scan to link opposite outside edges."""
    audit = {"decision": "no_proven_opposite_contour", "path_attempts": 0, "paths": [],
             "qualified_detail_ordinals": [], "qualified_merged_ordinals": [],
             "retained_path_attempts": 0, "supplemental_path_attempts": 0, "path_cache_reuses": 0,
             "new_grid_rays": 0, "new_rasters": 0}
    if not blocked and supplement is None:
        audit["decision"] = "no_height_blocked_outline"
        return None, audit
    if depths is None or not all(
            yaw in depths and depths[yaw].shape == (view.height, view.width)
            for yaw, view in cameras.items()):
        audit["decision"] = "registered_depth_unavailable"
        return None, audit
    surface_before = surface.counts.copy()
    started = perf_counter_ns()
    try:
        checked = {}
        receipts_by_region = _opposing_receipt_index(receipts, current, surface.check)
        retained = _match_opposing_contour(blocked, published, receipts_by_region, cameras, depths,
                                           surface, accuracy, audit, checked, "retained")
        audit["retained_path_attempts"] = audit["path_attempts"]
        audit["retained_decision"] = audit["decision"] if blocked else "no_height_blocked_outline"
        if retained is not None or audit["decision"] != "no_proven_opposite_contour":
            return retained, audit
        candidates, examined = supplement() if supplement is not None else ([], [])
        audit["supplemental"] = examined
        if not candidates:
            if not blocked:
                audit["decision"] = "no_height_blocked_outline"
            return None, audit
        supplement_index_ready = surface.twins is not None
        additional = _match_opposing_contour(candidates, published, receipts_by_region, cameras, depths,
                                             surface, accuracy, audit, checked, "supplemental")
        audit["supplemental_path_attempts"] = audit["path_attempts"] - audit["retained_path_attempts"]
        audit["supplemental_index_reused"] = bool(supplement_index_ready and audit["supplemental_path_attempts"])
        return additional, audit
    finally:
        audit.update(work_ns=perf_counter_ns() - started,
                     edge_index_reused=bool(surface_before["index_builds"] and audit["path_attempts"]),
                     index_builds=surface.counts["index_builds"] - surface_before["index_builds"],
                     index_edges=surface.counts["index_edges"],
                     index_ns=surface.counts["index_ns"] - surface_before["index_ns"],
                     index_array_bytes=surface.counts["index_array_bytes"])


def _opposing_receipt_index(receipts, current, check):
    receipts_by_region = {}
    for region, witnesses in receipts:
        check()
        if region["kind"] != _KINDS[0] or region["status"] != "suggested_review":
            continue
        hits = {}
        for angle in region["_independent_detection_yaws"]:
            at_view = [w for w in current(witnesses, allowed_yaws=(angle,))]
            if len({w["pixel_rc"][0] for w in at_view}) >= 3:
                hits[angle] = {(w["pixel_rc"][0], w["pixel_rc"][1]): w for w in at_view}
        if len(hits) >= 2:
            receipts_by_region[id(region)] = (region, hits)
    return receipts_by_region


def _match_opposing_contour(blocked, published, receipts_by_region, cameras, depths,
                            surface, accuracy, audit, checked, pool):
    # Check the full subject row, not adjacency to the first gap. Each endpoint
    # is also independently proven to be the full scene's first surface by the
    # original sparse validation and must agree with this scan's retained depth.
    def outside(hit, outward):
        row, col = hit["pixel_rc"]
        strip = depths[hit["yaw"]][row]
        present = np.flatnonzero(np.isfinite(strip))
        return (not np.isnan(strip).any() and not np.isneginf(strip).any()
                and len(present) > 1 and col == present[-1 if outward > 0 else 0]
                and abs(strip[col] - hit["camera_ray_distance_world"]) <= accuracy)

    def independent(hits, angle):
        return angle in hits and any(
            0 < min((a - angle) % 360, (angle - a) % 360) <= _DETECTION_ARC_DEGREES
            for a in hits)

    published_addresses = {yaw: [w["pixel_rc"] for hits in published for w in hits if w["yaw"] == yaw]
                           for yaw in _COMMON}
    ordinal_key = "detail_ordinal" if pool == "retained" else "merged_ordinal"
    qualified = audit["qualified_detail_ordinals" if pool == "retained" else "qualified_merged_ordinals"]
    matched = None
    for ordinal, region, direct in blocked:
        if id(region) not in receipts_by_region:
            continue
        front_hits = receipts_by_region[id(region)][1]
        proven_by_rear = {}
        for yaw in ANGLES:
            back_yaw = _opposing_yaw(yaw)
            if (yaw not in _COMMON or not independent(front_hits, yaw) or back_yaw not in cameras
                    or not published_addresses[yaw] or not _opposing_view(cameras[yaw], cameras[back_yaw])):
                continue
            view = cameras[yaw]
            rear_groups = [(key, hits[back_yaw]) for key, (rear, hits) in receipts_by_region.items()
                           if rear is not region and rear["sign"] == region["sign"]
                           and independent(hits, back_yaw)]
            for (row, col), front in sorted(front_hits[yaw].items()):
                surface.check()
                if any(max(abs(row-r), abs(col-c)) <= 6 for r, c in published_addresses[yaw]):
                    continue
                address = row, view.width - 1 - col
                for rear_id, rear_rows in rear_groups:
                    back = rear_rows.get(address)
                    if back is None:
                        continue
                    key = yaw, row, col, front["triangle"], back["triangle"]
                    if key not in checked:
                        sides = [side for side in (-1, 1) if outside(front, side) and outside(back, -side)]
                        checked[key] = 0
                        if len(sides) != 1:
                            continue
                        audit["path_attempts"] += 1
                        attempt = audit["path_attempts"]
                        if surface.twins is None:
                            surface._index()
                        result = _opposing_section(surface, view, front, back, sides[0], accuracy)
                        checked[key] = attempt if result is not None else -attempt
                        audit["paths"].append({"pool": pool, ordinal_key: ordinal, "front_yaw": yaw, "back_yaw": back_yaw,
                            "row": row, "front_column": col, "back_column": address[1],
                            "front_triangle": front["triangle"], "back_triangle": back["triangle"],
                            "outer_side": sides[0], "proved": result is not None, **(result or {})})
                        if audit["path_attempts"] >= _MAX_OPPOSING_ROWS:
                            audit["decision"] = "row_attempt_limit"
                            return None
                    elif checked[key]:
                        audit["path_cache_reuses"] += 1
                    if checked[key] > 0:
                        proven_by_rear.setdefault((rear_id, yaw), {})[(yaw, row, col)] = checked[key]
        for proven in proven_by_rear.values():
            rows = sorted({row for _, row, _ in proven})
            anchor = next((hit for hit in direct if (hit["yaw"], *hit["pixel_rc"]) in proven), None)
            if len(rows) < 3 or anchor is None:
                continue
            qualified.append(ordinal)
            if matched is not None:
                audit["decision"] = "multiple_proven_regions"
                return None
            # Keep the existing front addresses and use a certified endpoint
            # among them as the close-up anchor.
            matched = ordinal, region, _unique([anchor, *direct])
            selected_rows = rows
            selected_attempts = sorted(set(proven.values()))
            break
    if matched is not None:
        audit.update(decision="adopted", selected_pool=pool, selected_rows=selected_rows,
                     selected_path_attempts=selected_attempts, **{"selected_" + ordinal_key: matched[0]})
    return matched


def prepare_continuation(details, public, cameras, height, world, triangles, polygons, source_identity,
                         check=lambda: None, *, opposing_depths=None, outline_receipts=(), surface=None,
                         merged_summaries=()):
    """Keep one further suggestion supported by this scan."""
    audit = {"retained_details_examined": 0, "addresses_checked": 0, "details": []}
    common = [cameras[yaw] for yaw in ANGLES if yaw in _COMMON and yaw in cameras]
    audit["common_height_grid"] = False
    if len(common) != len(_COMMON) or not public:
        return None, audit
    view = common[0]
    grid = view.height, view.pivot[2], view.step
    if (not isfinite(view.pivot[2]) or not isfinite(view.step) or view.step <= 0.
            or any((other.height, other.pivot[2], other.step) != grid for other in common)):
        return None, audit
    audit["common_height_grid"] = True
    accuracy = max(height * 2e-5, 1e-7)

    def current(rows, *, allowed_yaws=_COMMON):
        hits = []
        for witness in rows:
            if witness["yaw"] not in allowed_yaws:
                continue
            check()
            audit["addresses_checked"] += 1
            if _continuation_first_hit(witness, cameras, world, triangles, polygons, source_identity, accuracy):
                hits.append(witness)
        return _unique(hits)

    published = [current(region["witnesses"]) for region in public]
    if not all(published):
        audit["published_height_rows_available"] = False
        return None, audit
    published_rows = {row["pixel_rc"][0] for hits in published for row in hits}
    audit["published_height_rows"] = sorted(published_rows)
    published_ids = {id(region) for region in public}

    def eligible(region, row):
        check()
        if id(region) in published_ids:
            row["decision"] = "issued"
        elif any(_repeated_public_area(region, previous, height) for previous in public):
            row["decision"] = "spatial_duplicate"
        elif region["status"] != "suggested_review" or region["checks"]["partly_obstructed"]:
            row["decision"] = "visibility_unresolved"
        else:
            direct = current(region["witnesses"])
            counts = Counter(witness["yaw"] for witness in direct)
            directions = [yaw for yaw in ANGLES if yaw in region["_independent_detection_yaws"] and counts[yaw] >= 3]
            row["valid_direct_addresses_by_yaw"] = dict(counts)
            row["qualified_independent_yaws"] = directions
            if len(directions) >= 2:
                gap = min(abs(hit["pixel_rc"][0] - height_row)
                          for hit in direct for height_row in published_rows)
                row["nearest_issued_row_gap"] = gap
                row["decision"] = "supported" if gap > 6 else "height_already_covered"
                return direct, gap
            row["decision"] = "independent_direct_addresses_insufficient"
        return None, None

    best, best_gap = None, 6
    height_blocked_outlines = []
    for ordinal, region in enumerate(details[:MAX_DETAILS], 1):
        audit["retained_details_examined"] += 1
        row = {"detail_ordinal": ordinal}
        audit["details"].append(row)
        direct, gap = eligible(region, row)
        if direct is None:
            continue
        if gap > best_gap:
            best, best_gap = (ordinal, region, direct), gap
        if gap <= 6 and region["kind"] == _KINDS[0]:
            height_blocked_outlines.append((ordinal, region, direct))

    def supplement():
        retained = {id(region) for region in details}
        per_kind = Counter()
        retained_count = 0
        skipped, candidates = [], []
        for ordinal, region in enumerate(merged_summaries, 1):
            check()
            if id(region) in retained:
                per_kind[region["kind"]] += 1
                retained_count += 1
                continue
            if region["kind"] != _KINDS[0]:
                continue
            if retained_count == MAX_DETAILS:
                reason = "total_detail_limit"
            elif per_kind[region["kind"]] == MAX_DETAILS // 2:
                reason = "per_kind_detail_limit"
            else:
                continue
            row = {"merged_ordinal": ordinal, "drop_reason": reason}
            skipped.append(row)
            direct, gap = eligible(region, row)
            if direct is not None and gap <= 6:
                candidates.append((ordinal, region, direct))
        return candidates, skipped

    selected_key = {}
    if opposing_depths is not None:
        opposing, proof = _opposing_contour(
            height_blocked_outlines, published, outline_receipts, cameras, opposing_depths,
            surface or _SurfaceSupport(world, triangles, 6 * height / HEIGHT_PIXELS, check), current, accuracy,
            supplement=supplement if merged_summaries and len(merged_summaries) > len(details) else None)
        audit["opposing_contour"] = proof
        if opposing is not None:
            best = opposing
            if proof["selected_pool"] == "supplemental":
                selected = next(row for row in proof["supplemental"] if row["merged_ordinal"] == best[0])
                selected_key = {"selected_pool": "supplemental", "selected_merged_ordinal": best[0],
                                "selected_drop_reason": selected["drop_reason"]}
                best_gap = selected["nearest_issued_row_gap"]
            else:
                best_gap = audit["details"][best[0] - 1]["nearest_issued_row_gap"]
    if best is None:
        return None, audit

    ordinal, region, direct = best
    # Alternates do not vote. Keep proven first hits as addresses without
    # claiming that two directions observed the same material.
    hits = _unique(direct + current(region["same_surface_other_views"]))
    counts = Counter(witness["yaw"] for witness in hits)
    checks = {**region["checks"],
              "native_visible_samples": len(hits),
              "visible_yaw_degrees": sorted(counts, key=ANGLES.index),
              "actual_sample_count_by_view": {str(k): v for k, v in counts.items()},
              "direct_sample_count_by_view": {str(k): v for k, v in
                                              Counter(witness["yaw"] for witness in direct).items()}}
    audit.update(selected_key or {"selected_detail_ordinal": ordinal}, nearest_issued_row_gap=best_gap,
                 retained_addresses=[[hit["yaw"], *hit["pixel_rc"], hit["triangle"]] for hit in hits])
    return {**{key: value for key, value in region.items() if not key.startswith("_")},
            "checks": checks, "witnesses": hits, "same_surface_other_views": [], "unavailable_samples": [],
            "interpretation": "Current first-surface samples support a further review suggestion. "
                              "Material correspondence between views requires close-up evidence."}, audit


def exchange_first_look_outline(summaries, details, public, additional, audit, check=lambda: None):
    """Use the existing unique supplemental proof to exchange two same-scan regions."""
    if additional is None or audit.get("selected_pool") != "supplemental" or len(public) != 4:
        return public, additional
    proof = audit["opposing_contour"]
    ordinal = audit["selected_merged_ordinal"]
    if (proof["decision"] != "adopted" or proof["selected_pool"] != "supplemental"
            or proof["selected_merged_ordinal"] != ordinal
            or proof["qualified_merged_ordinals"] != [ordinal] or proof["qualified_detail_ordinals"]
            or proof["retained_decision"] not in ("no_proven_opposite_contour", "no_height_blocked_outline")
            or proof["path_attempts"] >= _MAX_OPPOSING_ROWS
            or len(set(proof["selected_rows"])) < 3):
        return public, additional
    first, second = public[:2]
    if {first["kind"], second["kind"]} != set(_KINDS):
        return public, additional
    position = 0 if first["kind"] == _KINDS[0] else 1
    recess = public[1 - position]
    directions = set(recess["_independent_detection_yaws"])
    support = recess["_surface_support"] or {}
    if (recess["status"] != "suggested_review" or len(directions) < 2
            or not any(row["supported"] and row["yaw"] in directions for row in support.get("comparisons", ()))):
        return public, additional
    displaced = public[position]
    promoted = summaries[ordinal - 1]
    if (any(promoted is row for row in details) or any(promoted is row for row in public)
            or additional["kind"] != displaced["kind"] or not displaced["witnesses"]):
        return public, additional
    check()
    defer = {key: value for key, value in displaced.items() if not key.startswith("_")}
    issued = public.copy()
    issued[position] = additional
    merged = {id(row): number for number, row in enumerate(summaries, 1)}
    retained = {id(row): number for number, row in enumerate(details, 1)}
    before = [merged[id(row)] for row in public]
    after = before.copy()
    after[position] = ordinal

    def anchor(region):
        witness = region["witnesses"][0]
        return {key: witness[key] for key in ("yaw", "pixel_rc", "triangle", "polygon",
                                             "source_object_id", "source_uid")}

    promoted_anchor, displaced_anchor = anchor(additional), anchor(defer)
    if any(promoted_anchor[key] != displaced_anchor[key] for key in ("source_object_id", "source_uid")):
        return public, additional
    displaced_detail = retained[id(displaced)]
    audit["first_look_exchange"] = {
        "original_first_four_merged_ordinals": before,
        "issued_first_four_merged_ordinals": after,
        "first_reply_ordinal": position + 1,
        "promoted_merged_ordinal": ordinal,
        "promoted_detail_ordinal": None,
        "promoted_drop_reason": audit.pop("selected_drop_reason"),
        "displaced_merged_ordinal": before[position],
        "displaced_detail_ordinal": displaced_detail,
        "recess_merged_ordinal": merged[id(recess)],
        "recess_detail_ordinal": retained[id(recess)],
        "promoted_anchor": promoted_anchor,
        "displaced_anchor": displaced_anchor,
    }
    del audit["selected_merged_ordinal"], audit["nearest_issued_row_gap"]
    audit.update(selected_pool="displaced_first_look", selected_detail_ordinal=displaced_detail,
                 retained_addresses=[[hit["yaw"], *hit["pixel_rc"], hit["triangle"]] for hit in
                                     defer["witnesses"] + defer["same_surface_other_views"]])
    return issued, defer


def select(candidates, cameras, height, verify, checkpoint=None, *, world=None, triangles=None,
           source_identity=None, continuation_polygons=None, continuation_depths=None):
    """Validate fixed-grid nominations and order at most four retained regions.

    The live producer supplies its current source identity. The offline
    verifier instead operates on one explicitly supplied source mesh.
    """
    if len(candidates) > len(ANGLES) * MAX_RAW_REGIONS_PER_VIEW:
        raise ValueError("contour_raw_nomination_budget_exceeded")
    check = checkpoint or (lambda: None)
    seen = {}
    limits = Counter()
    unresolved = []
    proposals = []
    groups = []
    peak_work = Counter({f"{source}_{stage}": 0 for source in (_ORDINARY, "peak")
                         for stage in ("nominated", "examined", "verified", "verification_probes")})
    orders = {}
    for item in candidates:
        source = _nomination_source(item)
        peak_work[f"{'peak' if source == _LOCAL_PEAK else source}_nominated"] += 1
        orders[id(item)] = [item["yaw"], item["kind"], item["row"], item["column"], source, None, "over_budget"]
    added = [row for row in candidates if row.get(_PRECAP_TRIAL)]
    ordinary = [row for row in candidates if not row.get(_PRECAP_TRIAL)]
    scheduled = _quota(ordinary, MAX_VERIFICATION_TRIALS, LOCAL_PEAK_VERIFICATION_RESERVE)
    if added:
        last_recess = next((index for index in range(len(scheduled) - 1, -1, -1)
                            if _ordinary_recess(scheduled[index])), None)
        if len(added) != 1 or last_recess is None or not _ordinary_recess(added[0]):
            raise ValueError("contour_pre_cap_recess_schedule_invalid")
        scheduled[last_recess] = added[0]
    for examined, item in enumerate(scheduled, start=1):
        check()
        yaw = item["yaw"]
        source = "peak" if _nomination_source(item) == _LOCAL_PEAK else _ORDINARY
        previous_ray_count = len(seen)
        peak_work[f"{source}_examined"] += 1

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
            peak_work[f"{source}_verified"] += 1
        orders[id(item)][5:] = [examined, "verified" if verified is not None else
                                "obstructed" if blocked else "insufficient"]
        peak_work[f"{source}_verification_probes"] += len(seen) - previous_ray_count
    for item in proposals:
        group = [item]
        overlaps = [old for old in groups if any(_region_matches(row, item, height) for row in old)]
        for old in overlaps:
            if all(_merge(group, row, height) for row in old):
                group.extend(old)
                groups[:] = [existing for existing in groups if existing is not old]
        groups.append(group)
    surface = _SurfaceSupport(world, triangles, 6 * height / HEIGHT_PIXELS, check)
    summaries = []
    outline_groups = {}
    for group in groups:
        summary = _summarize(group, height, surface, source_identity)
        summaries.append(summary)
        if summary["kind"] == _KINDS[0]:
            outline_groups[id(summary)] = group
    summaries.sort(key=lambda row: row["_priority"], reverse=True)
    per_kind = Counter()
    details = []
    for row in summaries:
        if len(details) == MAX_DETAILS:
            break
        if per_kind[row["kind"]] == MAX_DETAILS // 2:
            continue
        per_kind[row["kind"]] += 1
        details.append(row)
    public_recess_priority = {}
    public = _select_public(details, height, audit=public_recess_priority)
    public_outline_continuity = {}
    _order_public_outlines(public, details, outline_groups, surface, source_identity, public_outline_continuity)
    priority_order = _priority_order(summaries, details, public)
    continuation = {}
    if continuation_polygons is not None:
        started = perf_counter_ns()
        receipts = ((summary, _unique(w for item in outline_groups[id(summary)]
                                         if item["proposal"]["sign"] == summary["sign"] for w in item["direct"]))
                    for summary in summaries if id(summary) in outline_groups)
        additional, audit = prepare_continuation(details, public, cameras, height, world, triangles,
                                                 continuation_polygons, source_identity, check,
                                                 opposing_depths=continuation_depths,
                                                 outline_receipts=receipts, surface=surface,
                                                 merged_summaries=summaries)
        public, additional = exchange_first_look_outline(summaries, details, public, additional, audit, check)
        exchange = audit.get("first_look_exchange")
        if exchange is not None:
            position = exchange["first_reply_ordinal"]
            priority_order[exchange["displaced_merged_ordinal"] - 1]["first_reply_ordinal"] = None
            priority_order[exchange["promoted_merged_ordinal"] - 1]["first_reply_ordinal"] = position
        continuation = {"_pending_continuation": additional,
                        "_continuation_work": {**audit, "prepare_ns": perf_counter_ns() - started}}
    for row in details:
        del row["_priority"]
        del row["_nomination_source"]
        del row["_independent_detection_yaws"]
        del row["_surface_support"]
        del row["_common_view_witnesses"]
        del row["_footprint"]
    return {
        "candidates": public,
        **continuation,
        "details": details,
        "_priority_order": priority_order,
        "_surface_support_work": {**surface.metrics(), "public_recess_priority": public_recess_priority,
                                  "public_outline_continuity": public_outline_continuity},
        "_local_peak_work": dict(peak_work),
        "_local_peak_order": list(orders.values()),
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

