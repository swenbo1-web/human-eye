"""Private, read-only scope and amplitude study for one trusted restoration pair.

This module never attaches to Blender or exports a displacement command. The
owner supplies the intended historical registration and a separate scope.
The result is a property of the measured snapshot only.
"""
from dataclasses import asdict
import json
import math
import time

import numpy as np

from ._strip_geometry import Unproved, require
from .current_point_handoff import _Reject
from .reference_footprint import (Scope, choose_seed, footprint, pair_delta,
                                  projected_extent, visible_faces)
from .reference_snapshot import INVALID, Surface, VIEWS, digest, open_snapshot
from .reference_residual import assess_residual
from .registered_strip import _load_side, _read
from .surface_reference import ReferenceIntent

BASE = dict(schema="m6.registered_surface_study.v1", read_only=True, writes=0,
            geometry_edit_authorized=False, trial_authorized=False,
            evidence="snapshot_only", health="unknown", candidate=None)
MAX_BEND_DEG = 8.


def _previous(registration, intent, scope, current, live):
    """Resolve a trusted owner registration. No RPC paths or caller-selected files."""
    require(type(intent) is ReferenceIntent and intent.correspondence == "same_index_from_owned_copy"
            and intent.semantic_target == current.source["object_name"]
            and intent.provenance == scope.pair_sha256, "unconfirmed_reference_intent")
    meta = json.loads(_read(registration))
    require(meta["schema"] == "m4.reference_registration.v1", "wrong_registration")
    info = json.loads(_read(meta["input"]))
    require(info["case"] == meta["case"] and info["pair"]["sha256"] == intent.provenance,
            "wrong_pair")
    pair = json.loads(_read(info["pair"]))["cases"]["registered"]["sources"]
    sources = info["sources"]
    require(set(pair) == set(sources) == set(meta["capture"]) == {"current", "historical"}
            and current.source == sources["current"], "different_current")
    closed = json.loads(_read(meta["closed"]))
    require(closed["returncode"] == 0 and b"Blender quit" in _read(closed["log"], 4194304),
            "unclosed_capture")
    data, records = {}, {}
    for kind, source in sources.items():
        require(all(source[k] == pair[kind][k] for k in source if k != "views")
                and source["views"] == {k: pair[kind]["views"][k] for k in VIEWS},
                "modified_registration")
        records[kind] = json.loads(_read(meta["capture"][kind]))
        data[kind] = _load_side(source, info["files"][kind], records[kind], closed)
    now = records["current"]
    require(all(now[k] == live["binding"][k] for k in
                ("arrays", "materials", "edges", "object_matrix", "frame", "object_name", "cameras"))
            and all(now[k] == records["historical"][k] for k in ("materials", "edges", "object_matrix")),
            "different_capture")
    mesh, cameras = data["historical"]
    return Surface(mesh, sources["historical"], cameras)


def _normals(triangles):
    a, b, c = triangles.transpose(1, 0, 2)
    cross = np.cross(b-a, c-a)
    lengths = np.linalg.norm(cross, axis=1)
    require(np.all(lengths > 1e-18), "degenerate_surface")
    return cross/lengths[:, None], lengths*.5


def _bend(n, pairs):
    left, right = n[pairs.T]
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(left, right), axis=1),
                                 np.sum(left*right, axis=1)))


def _rms_mm(areas, corners):
    # Integral of a linear field squared over each historical triangle.
    m2 = (np.square(corners.sum(axis=1)) + np.square(corners).sum(axis=1))/12
    return float(np.sqrt(np.average(m2, weights=areas)))


def _simulate(current, old, delta, moving, ids, exterior, sides, scope, deadline, report):
    available = abs(delta[moving])
    total = float(sum(available))
    peak = float(max(available))
    fraction = min(1., scope.peak_mm/peak, scope.total_mm/total)
    report["required_mm"] = dict(total=total, peak=peak)
    triangles = current.faces[ids]
    _, areas = _normals(old.world[triangles])
    all_ids = ids+exterior
    region_faces = current.faces[all_ids]
    local = {face:index for index, face in enumerate(all_ids)}
    pairs = np.array([(local[a], local[b]) for a,b in sides])
    original, _ = _normals(current.world[region_faces])
    start = _bend(original, pairs)
    report["comparison_area_mm2"] = float(areas.sum()*1e6)
    report["before_rms_mm"] = _rms_mm(areas, delta[triangles])
    rejected = report["rejected_scales"] = []
    for k in range(math.floor(64*fraction), 0, -1):
        require(time.perf_counter() < deadline, "budget_exceeded")
        t = k/64
        world = current.world.copy()
        world[moving] += t * (old.world[moving] - current.world[moving])
        normals, _ = _normals(world[region_faces])
        gain = _bend(normals, pairs)-start
        largest = int(np.argmax(gain))
        increase = max(0., float(gain[largest]))
        if np.any(np.sum(original*normals, axis=1) <= 0):
            rejected.append(dict(step=k, reason="normal_reversal"))
            continue
        if increase > MAX_BEND_DEG:
            rejected.append(dict(step=k, reason="excess_bend", increase_deg=increase))
            continue
        simulated = Surface(dict(current.mesh, world=world), current.source, current.cameras)
        # Check the actual proposed discrete level. Visibility failure is a stop.
        report["stage"] = "estimated_visibility"
        report["proof"]["estimated"] = visible_faces(simulated, ids, deadline)
        report["stage"] = "residual"
        residual = (simulated.front.depth-old.front.depth)*1000
        before = _rms_mm(areas, delta[triangles])
        after = _rms_mm(areas, residual[triangles])
        moved = np.linalg.norm(world[moving]-current.world[moving], axis=1)*1000
        require(after < before and moved.sum() <= scope.total_mm+1e-9
                and max(moved) <= scope.peak_mm+1e-9
                and np.all(np.abs(residual) <= np.abs(delta)+1e-9), "invalid_estimate")
        quality = assess_residual(before=delta, remaining=residual, moving=moving,
                                  faces=triangles, historical_areas_mm2=areas*1e6, scope=scope)
        return dict(type="fraction_of_registered_axial_difference", numerator=k, denominator=64,
                    reference_residual=quality,
                    fraction=t, peak_mm=float(max(moved)), total_mm=float(sum(moved)),
                    max_added_bend_deg=increase, edge_faces=list(sides[largest]),
                    orientation_retained=True, after_rms_mm=after, rms_reduction_mm=before-after,
                    max_remaining_mm=float(np.max(np.abs(residual[triangles]))),
                    geometry="analytical_estimate_only")
    raise Unproved("no_scale_within_limits")


def _study(current, old, points, scope, region, deadline, report):
    report["stage"] = "material_correspondence"
    scope.check(scope.pair_sha256, current, old, region)
    delta = pair_delta(current, old)
    report["stage"] = "measured_anchor"
    seed, anchors = choose_seed(current, old, points, delta, scope, report)
    report["stage"] = "material_boundary"
    moving, ids, exterior, sides = footprint(current, points, delta, scope, report, seed, anchors)
    report["stage"] = "selection_extent"
    projected_extent(current, ids, moving, scope, report)
    proof = report["proof"] = {}
    report["stage"] = "current_visibility"
    proof["current"] = visible_faces(current, ids, deadline)
    report["stage"] = "historical_visibility"
    proof["historical"] = visible_faces(old, ids, deadline)
    report["stage"] = "strength"
    return _simulate(current, old, delta, moving, ids, exterior, sides, scope, deadline, report)


def study_registered_surface(*, snapshot, registration, intent, scope, scope_sha256, deadline,
                             include_numbers=False):
    """Evaluate a private, explicitly scoped pair. No point is picked from historical data.

    A mathematical fraction is conditional on the owner's declared historical
    target and the given limits. It carries no saved state, usable ticket,
    surface-normal correction or Blender execution privileges.
    """
    report = {"stage":"owner_limits"}
    try:
        require(type(include_numbers) is bool, "invalid_numbers_option")
        require(type(scope) is Scope and digest(asdict(scope)) == scope_sha256, "missing_or_changed_scope")
        require(type(deadline) in (int, float) and math.isfinite(deadline)
                and time.perf_counter() < deadline, "budget_exceeded")
        report["stage"] = "current_snapshot"
        current, points = open_snapshot(**snapshot)
        report["stage"] = "historical_registration"
        old = _previous(registration, intent, scope, current, json.loads(snapshot["live"]))
        level = _study(current, old, points, scope, snapshot["region_xyxy_px"], deadline, report)
        if include_numbers:
            from .reference_numbers import _project_stations
            report["sample_projection"] = _project_stations(current, old, points, report, level, scope)
        require(time.perf_counter() < deadline, "budget_exceeded")
        report["stage"] = "complete"
        return dict(BASE, status="bounded_estimate", candidate=level, report=report,
                    source_scope_sha256=scope_sha256, binding_sha256=snapshot["binding_sha256"])
    except INVALID + (OSError,) as error:
        reason = str(error) if isinstance(error, (Unproved, _Reject)) else "unverified_pair"
        return dict(BASE, status="unknown", reason=reason, report=report)


def compact_study(result):
    """Summary without private hashes, geometry arrays, filenames or credentials."""
    report = result["report"]
    safe = {k: report[k] for k in ("stage", "stations", "anchor", "boundary_mm", "max_boundary_change_mm",
            "projected_mm2", "outside_mm2", "extent", "comparison_area_mm2", "before_rms_mm") if k in report}
    safe.update({k: len(report[k]) for k in ("vertices", "affected_faces", "fixed_boundary",
                         "outside_vertices", "extended_faces") if k in report})
    reference = "owner_designated_same_pose" if result["status"] == "bounded_estimate" else "unconfirmed"
    return dict(BASE, status=result["status"], reason=result.get("reason"), report=safe,
                candidate=result["candidate"], reference=reference,
                limitation="Mathematical comparison only. Outside projection and remaining differences are explicit.")
