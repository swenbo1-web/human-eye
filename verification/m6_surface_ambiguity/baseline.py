"""Exercise the real M6 snapshot analysis on a newly generated patch.

No calls to a user session or a renderer. Uses the repository's analytic 114
fixture constructor to issue in-memory records, not historical test assets.
"""
from pathlib import Path
from fractions import Fraction
from types import SimpleNamespace
import json
import sys
import time
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1]), str(HERE.parent/"m6_reference_surface_114")]
from test_context import capture, mesh
from human_eye_plugin.reference_surface_plan import _study
from human_eye_plugin.reference_snapshot import Surface, open_snapshot
from human_eye_plugin.reference_footprint import Scope, visible_faces, pair_delta
from human_eye_plugin.reference_residual import assess_residual
from independent import score, triangle, path_check
from surface import Chart, solve, directional_caps
from path_bound import line, rational_path


def example():
    r = np.array([.4, .4, -.008])
    b = np.array([.2, .2, 0.])
    f = np.array([[0, 1, 2]])
    ref = assess_residual(before=r, remaining=r-b, moving=[0, 1], faces=f,
                          historical_areas_mm2=np.ones(1),
                          scope=SimpleNamespace(peak_mm=.6, total_mm=16., repeat_mm=.008))
    exact = triangle([Fraction(2, 5), Fraction(2, 5), -Fraction(1, 125)],
                     [Fraction(1, 5), Fraction(1, 5), Fraction(0)])
    assert exact == (Fraction(1, 255), Fraction(1, 255), Fraction(4, 5929))
    samples = {}
    for n in (4, 8, 16, 32, 64, 128):
        grid = np.array([(i, j, n-i-j) for i in range(n+1) for j in range(n-i+1)]) / n
        harms = abs(grid@(r-b))-abs(grid@r)
        samples[n] = dict(count=len(grid), detected=int(sum(harms > 1e-9)),
                          max_mm=float(harms.max()))
    return dict(original=ref, peak_mm=str(exact[1]), fraction=str(exact[2]), uniform_probe=samples)


def carriers():
    base = mesh(curve=1., subdivisions=20)
    modified = {k: a.copy() for k, a in base.items()}
    r2 = np.linalg.norm(base["world"][:, :2], axis=1)**2
    d = .93*np.maximum(0., 1-r2/.009**2)**2
    d[(d <= .021) & (r2 < .016**2)] = -.0075
    modified["world"][:, 2] -= d*.001
    old, _ = open_snapshot(**capture(base, source_id="b"))
    inputs = capture(modified)
    current, points = open_snapshot(**inputs)
    scope = Scope(pair_sha256="a"*64, current_sha256=current.source["source"]["sha256"],
                  historical_sha256=old.source["source"]["sha256"],
                  region=tuple(inputs["region_xyxy_px"]), licensed=tuple(np.flatnonzero(r2 < .012**2).tolist()),
                  held=(0, 20, 420, 440), radius_mm=12., peak_mm=.6, total_mm=16., repeat_mm=.021)
    return current, old, points, scope


def calculate():
    current, old, points, scope = carriers()
    baseline_world = current.world.copy()
    report = {}
    level = _study(current, old, points, scope, scope.region, time.perf_counter()+20, report)
    moving, ids = report["vertices"], report["affected_faces"]
    free = np.zeros(len(current.world), dtype=bool)
    free[moving] = True
    chart = Chart(current.world[:, :2]*1000, current.faces, free, peak=scope.peak_mm,
                  total=scope.total_mm)
    assert np.array_equal(np.flatnonzero(free[chart.faces].any(axis=1)), ids)
    faces = chart.faces[ids]
    d = pair_delta(current, old)
    corners = old.world[faces]*1000
    vec = np.cross(corners[:, 1]-corners[:, 0], corners[:, 2]-corners[:, 0])
    areas = np.linalg.norm(vec, axis=1)/2
    estimate = np.where(free, d*level["fraction"], 0.)
    cases = dict(original=estimate, uniform_strict=np.zeros_like(d),
                 exact=solve(chart, [d], direction=1),
                 slack_002=solve(chart, [d], direction=1, slack_mm=.002),
                 slack_004=solve(chart, [d], direction=1, slack_mm=.004))
    z = current.world[:, 2]*1000
    for t in (0., .002, .004, .008):
        cap = directional_caps(chart, d[None], 1, t)
        cases["ray_%03d" % round(t*1000)] = line(chart, z, cap)
    # A nonzero original global scale cannot eliminate this mixed-edge loss.
    rows = {}
    for name, steps in cases.items():
        world = current.world.copy()
        if name == "original":
            world[moving] += level["fraction"]*(old.world[moving]-world[moving])
        else:
            world[:, 2] += steps*.001
        proxy = Surface(dict(current.mesh, world=world), current.source, current.cameras)
        visible_faces(proxy, ids, time.perf_counter()+20)
        remaining = pair_delta(proxy, old)
        executed = d-remaining
        metric = assess_residual(before=d, remaining=remaining, moving=moving, faces=faces,
                                  historical_areas_mm2=areas, scope=scope)
        row = score(faces, areas, d, executed)
        check = path_check(chart, current.world[:, 2]*1000, executed)
        if row["face"] >= 0:
            row["face"] = int(ids[row["face"]])
        ok, count = rational_path(chart.xy, chart.faces, z, world[:, 2]*1000)
        assert ok
        rows[name] = dict(**row, **check, estimated_dual_visibility=True, certified_pairs=count,
                          excess_mm2=metric["remaining_excess_mm2"])
        assert check["peak_mm"] <= scope.peak_mm+1e-9 and check["total_mm"] <= scope.total_mm+1e-9
        assert not check["fixed_moves"] and check["added_deg"] < 8.
    assert abs(rows["original"]["rms_mm"]-level["after_rms_mm"]) < 1e-10
    assert 0 < rows["original"]["harm_mm"] < scope.repeat_mm
    assert rows["exact"]["harm_mm"] < 1e-9
    assert rows["exact"]["moved"] > 0
    assert np.array_equal(current.world, baseline_world)
    return dict(hand=example(), standard=dict(free=len(moving), fixed=len(report["fixed_boundary"]),
                face_count=len(ids), dual_visibility=sorted(report["proof"]),
                rms_before_mm=report["before_rms_mm"], area_mm2=float(areas.sum()),
                repeat_mm=scope.repeat_mm, opposite_mm=report["max_boundary_change_mm"],
                original=level), comparisons=rows)


if __name__ == "__main__":
    print(json.dumps(calculate(), sort_keys=True, indent=2, allow_nan=False))
