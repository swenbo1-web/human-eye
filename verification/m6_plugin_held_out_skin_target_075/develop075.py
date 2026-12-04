"""Learn and calibrate on the original Sumner/Popović development archive only."""
from hashlib import file_digest, sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from zipfile import ZipFile

from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location("surface_target", HERE.parents[1] / "human_eye_plugin" / "local_refine_surface_target.py")
solver = module_from_spec(spec)
spec.loader.exec_module(solver)
chart_grid, design, infer = solver.chart_grid, solver.design, solver.infer

DEVELOPMENT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-CAUSE-018/fixtures/face/SOURCE.json")
CAMERA = Path("D:/HumanEye/runs/M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/fixture_001/public/CURRENT.json")
REPEAT = .00035
REGISTRATIONS = [(0., 0., 0.), (-.0125, -.009, -2.), (.0125, .009, 2.),
                 (-.0125, .009, 2.), (.0125, -.009, -2.)]


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def meshes():
    archive = read(DEVELOPMENT)["archive"]
    path = Path(archive["path"])
    assert sha(path) == archive["sha256"]
    with ZipFile(path) as reader:
        for member in sorted(reader.namelist()):
            if not member.startswith("face-poses/face-") or not member.endswith(".obj"):
                continue
            vertices, faces = [], []
            with reader.open(member) as source:
                for line in source:
                    if line.startswith(b"v "):
                        vertices.append([float(a) for a in line.split()[1:4]])
                    elif line.startswith(b"f "):
                        faces.append([int(a.split(b"/")[0])-1 for a in line.split()[1:]])
            yield Path(member).stem, np.asarray(vertices) * .01, np.array(faces, dtype=np.int32)


def anchors(points, faces):
    camera = read(CAMERA)["cameras"]["front"]
    axes = np.array(camera["world_camera"], dtype=float)[:3]
    scale = camera["scale"] / camera["full_resolution"][0]
    tree = BVHTree.FromPolygons(points.tolist(), faces.tolist(), all_triangles=True)
    # Two outer canthi and two centrally visible lower eyelid positions,
    # marked on the pre-existing 073 Smile acquisition before any new holdout.
    marks = [(130, 578), (1325, 570), (330, 625), (1110, 625)]
    mapping = []
    for x, y in marks:
        origin = axes[:, 3] + scale * ((x-720) * axes[:, 0] - (y-720) * axes[:, 1])
        position, _, row, _ = tree.ray_cast(Vector(origin), Vector((0., 0., -1.)))
        if position is None:
            raise ValueError(f"Development anatomy marker {x},{y} has no source")
        p = np.array(position)
        triangle = points[faces[row]]
        weights = np.linalg.lstsq(np.vstack((triangle.T, np.ones(3))), np.r_[p, 1.], rcond=None)[0]
        mapping.append((int(row), faces[row], weights))
    return mapping


def orthographic(tree, chart, span, anchor, sign):
    depths = np.full(len(chart), np.nan)
    ids = np.full(len(chart), -1, dtype=np.int32)
    basis = np.array((sign, -1.))
    camera = Vector((sign * .5, 0., np.sqrt(.75)))
    down = Vector((0., 0., -1.))
    for i, xy in enumerate(anchor[:2] + chart * span * basis):
        hit, n, row, _ = tree.ray_cast(Vector((xy[0], xy[1], .5)), down)
        if hit is None or n.z <= .25:
            continue
        seen, oblique, row2, _ = tree.ray_cast(hit + .3 * camera, -camera)
        if seen is None or row2 != row or oblique.dot(camera) <= .25 or (hit - seen).length > span * REPEAT * .15:
            continue
        depths[i] = hit[2] / span
        ids[i] = row
    return depths, ids


def variant(uv, du, dv, theta):
    radians = np.deg2rad(theta)
    c, s = np.cos(radians), np.sin(radians)
    pivot = np.array([0., .19])
    return (uv-pivot) @ np.array([[c, s], [-s, c]]) + pivot + np.array([du, dv])


def cells(rows, registration):
    grid = chart_grid()
    uv = grid["uv"]
    altered = [variant(uv, *shift) for shift in REGISTRATIONS]
    for name, vertices, faces in rows:
        landmarks = [weights @ vertices[ids] for _, ids, weights in registration]
        span = float(np.linalg.norm(landmarks[1] - landmarks[0]))
        tree = BVHTree.FromPolygons(vertices.tolist(), faces.tolist(), all_triangles=True)
        for side in (0, 1):
            here, other = landmarks[2+side], landmarks[3-side]
            sign = -1. if side == 0 else 1.
            depth, ids = orthographic(tree, uv, span, here, sign)
            peer = np.stack([orthographic(tree, value, span, other, -sign)[0] for value in altered])
            yield name, side, {**grid, "repeat_u": REPEAT, "current": depth, "valid": ids >= 0,
                                "source_ids": ids, "peer_variants": peer,
                                "peer_valid": np.isfinite(peer).all(axis=0)}


def features(packet):
    xy = packet["uv"]
    target = packet["target"]
    center = xy[target].mean(axis=0)
    extent = np.linalg.norm(xy[packet["fit_ring"] | packet["validation_ring"]] - center, axis=1).max()
    return design(xy, center, extent, 3)


def profile(packet):
    rows = infer(packet)["methods"]
    if "paired" not in rows:
        return None
    estimate, visible, _ = rows["paired"]
    use = visible & (packet["target"] | packet["fit_ring"] | packet["validation_ring"])
    shape = features(packet)[use]
    if len(shape) < 40:
        return None
    coeff, _, rank, _ = np.linalg.lstsq(shape, (packet["current"]-estimate)[use], rcond=None)
    return coeff if rank == 10 else None


def prior(rows):
    if len(rows) < 4:
        return None
    mean = np.mean(rows, axis=0)
    _, sizes, modes = np.linalg.svd(np.asarray(rows) - mean, full_matrices=False)
    widths = sizes[:2] / np.sqrt(len(rows) - 1)
    if widths.min() <= 1e-7:
        return None
    return {"mean": mean.tolist(), "modes": (modes[:2] * widths[:, None]).tolist()}


def record(path, value):
    with path.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def train(destination):
    start = perf_counter_ns()
    rows = list(meshes())
    selected = next(row for row in rows if row[0] == "face-08-smile")
    registration = anchors(*selected[1:])
    for _, _, topology in rows:
        assert all(np.array_equal(topology[r], ids) for r, ids, _ in registration)
    packets = list(cells(rows, registration))
    bank = [(pose, shape) for pose, _, packet in packets if (shape := profile(packet)) is not None]
    scores = []
    for pose, side, packet in packets:
        untouched_inference = infer(packet, prior([v for k, v in bank if k != pose]))
        result = {}
        for key, (height, visible, _) in untouched_inference["methods"].items():
            mask = visible & packet["target"]
            if mask.sum() < 12:
                continue
            errors = height[mask] - packet["current"][mask]
            result[key] = {"valid": int(mask.sum()), "hidden_rms_u": float(np.sqrt(np.mean(errors**2))),
                           "hidden_p90_u": float(np.quantile(np.abs(errors), .90))}
        scores.append({"held_pose": pose, "side": side, "sources": untouched_inference["geometry"], "models": result})
    bands = {}
    for method in ("ring", "paired", "modes"):
        recovered = [r["models"][method]["hidden_p90_u"] for r in scores if method in r["models"]]
        bands[method] = max(REPEAT, float(np.quantile(recovered, .90))) if len(recovered) >= 4 else 1.
    calibration = {"half_band_u": bands}
    trained = prior([v for _, v in bank])
    if trained is not None and bands["modes"] < 1.:
        calibration["prior"] = trained
    digest = sha256(json.dumps(calibration, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    record(destination / "CALIBRATION.json", {"calibration": calibration, "calibration_sha256": digest,
        "construction": "P90 of pose/side P90 absolute errors, with both sides of the held pose omitted from the prior.",
        "domain": "Development poses of one identity; not a guaranteed interval for a new character",
        "known_source": read(DEVELOPMENT)["archive"], "source_chart": {"sha256": sha(CAMERA), "path": str(CAMERA)},
        "matched_development_profiles": len(bank), "scores": scores,
        "native_landmarks": [{"triangle": row, "vertices": ids.tolist(), "barycentric": bary.tolist()}
                             for row, ids, bary in registration], "wall_ns": perf_counter_ns() - start})
    print(digest, bands, len(bank), flush=True)


if __name__ == "__main__":
    train(Path(sys.argv[sys.argv.index("--") + 1]))
