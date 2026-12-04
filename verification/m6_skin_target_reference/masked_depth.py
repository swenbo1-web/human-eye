"""Hide the depth of two eye patches in turn, using real registered facial scans.

The input for an unseen pose contains the material IDs, chart (x,y) and ring depth.
The central depths and normals are withheld. One explicitly named oracle control
gets one true central depth; all methods are scored off that point and its faces.
"""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np


ROOT = Path("D:/HumanEye/runs")
OUT = Path(__file__).resolve().parent
SOURCE = ROOT / "M6-PLUGIN-EYE-CAUSE-018/fixtures/face/SOURCE.json"
PATCH_A = ROOT / "M6-PLUGIN-COARSE-EYE-CAUSE-071/shape/experiment_001/operator_geometry/native/CURRENT_ONLY.npz"
PATCH_B = ROOT / "M6-PLUGIN-EXPRESSION-GUIDED-SKIN-REPAIR-073/geometry/fixture_001/public/EDIT_SCOPE.json"
RIDGE_MM = .15


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def patches():
    with np.load(PATCH_A) as registered:
        a = (np.flatnonzero(registered["ring"]), np.flatnonzero(registered["aperture"]))
        assert np.allclose(registered["frame_axis"], np.eye(3))
    b = json.loads(PATCH_B.read_bytes())
    assert np.allclose(b["frame"], np.eye(3))
    return {
        "registered_071": a,
        "registered_073": (np.array(b["support"]), np.array(b["editable"])),
    }


def read_scans(sites):
    receipt = json.loads(SOURCE.read_bytes())["archive"]
    archive = Path(receipt["path"])
    assert digest(archive) == receipt["sha256"]
    names, points = [], []
    ref_faces = None
    with ZipFile(archive) as z:
        paths = sorted(p for p in z.namelist() if p.startswith("face-poses/face-") and p.endswith(".obj"))
        for path in paths:
            vertices, faces = [], []
            with z.open(path) as f:
                for raw in f:
                    if raw.startswith(b"v "):
                        vertices.append([float(x) for x in raw.split()[1:4]])
                    elif raw.startswith(b"f "):
                        faces.append([int(x.partition(b"/")[0])-1 for x in raw.split()[1:]])
            faces = np.array(faces, dtype=np.int32)
            if ref_faces is None:
                ref_faces = faces
            for ring, core in sites.values():
                relevant = np.r_[ring, core]
                touched = np.isin(ref_faces, relevant).any(axis=1)
                assert np.array_equal(touched, np.isin(faces, relevant).any(axis=1))
                assert np.array_equal(ref_faces[touched], faces[touched])
            names.append(Path(path).stem)
            points.append(np.array(vertices, dtype=float) * 10.)
    assert len(names) == len(set(names)) == 10
    return names, np.stack(points), ref_faces


def smooth_from_ring(observed, ring):
    xy = observed[:, :2]
    center = xy[ring].mean(axis=0)
    scale = np.linalg.norm(xy[ring] - center, axis=1).max()
    x, y = ((xy - center) / scale).T
    design = np.column_stack((np.ones(len(x)), x, y, x*x, x*y, y*y))
    fit, _, rank, _ = np.linalg.lstsq(design[ring], observed[ring, 2], rcond=None)
    assert rank == 6
    return design @ fit


def expression_estimate(observed, donors, ring):
    target_ring = observed[ring]
    assert np.isfinite(target_ring).all() and np.isnan(observed[~ring, 2]).all()
    pivot = target_ring.mean(0)
    aligned = []
    for source in donors:
        source_ring = source[ring]
        center = source_ring.mean(0)
        u, _, vt = np.linalg.svd((source_ring - center).T @ (target_ring - pivot))
        rotation = u @ np.diag([1, 1, np.sign(np.linalg.det(u @ vt))]) @ vt
        aligned.append((source - center) @ rotation[:, 2] + pivot[2])
    aligned = np.stack(aligned)
    mean = aligned.mean(0)
    _, singular, vt = np.linalg.svd((aligned - mean) / np.sqrt(len(aligned) - 1), full_matrices=False)
    modes = vt[:2].T * singular[:2]
    train = modes[ring]
    weights = np.linalg.solve(
        train.T @ train + len(target_ring) * RIDGE_MM**2 * np.eye(2),
        train.T @ (target_ring[:, 2] - mean[ring]),
    )
    return mean + modes @ np.clip(weights, -2, 2)


def predictors(xy, donors, ring, depths):
    observed = np.column_stack((xy, np.full(len(xy), np.nan)))
    observed[ring, 2] = depths
    return {
        "ring_quadratic": smooth_from_ring(observed, ring),
        "two_mode_other_poses": expression_estimate(observed, donors, ring),
    }


def add_one_reference(prediction, xy, ring, anchor, depth):
    # The added offset and its first derivative vanish before touching the nearest ring point.
    distances = np.linalg.norm(xy-xy[anchor],axis=1)
    radius = distances[ring].min()
    bump = np.maximum(0,1-(distances/radius)**2)**2
    constrained = prediction + (depth-prediction[anchor])*bump
    assert np.array_equal(constrained[ring], prediction[ring]) and np.isclose(constrained[anchor],depth)
    return constrained


def evaluate(gold, estimate, triangles, core, point, cv):
    xyz = gold.copy()
    xyz[:,2] = estimate
    old,new = gold[triangles],xyz[triangles]
    orig_cross = np.cross(old[:,1]-old[:,0],old[:,2]-old[:,0])
    pred_cross = np.cross(new[:,1]-new[:,0],new[:,2]-new[:,0])
    area = np.linalg.norm(orig_cross,axis=1)/2
    angle = np.degrees(np.arctan2(np.linalg.norm(np.cross(orig_cross,pred_cross),axis=1),
                                 np.einsum("ij,ij->i",orig_cross,pred_cross)))
    error = (estimate-gold[:,2])[triangles]
    integral = (error.sum(1)**2 + (error**2).sum(1))/12
    scored_points = core.copy()
    scored_points[point] = False
    vertex_errors = abs(estimate[scored_points]-gold[scored_points,2])
    return {"off_mark_area_rms_mm":float(np.sqrt(np.average(integral,weights=area))),
            "off_mark_mean_normal_error_deg":float(np.average(angle,weights=area)),
            "off_mark_p90_depth_error_mm":float(np.quantile(vertex_errors,.90)),
            "held_ring_p90_mm":cv,
            "fraction_points_within_held_ring_p90":float(np.mean(vertex_errors<=cv)) if cv is not None else None}


def run():
    sites = patches()
    names, scans, faces = read_scans(sites)
    rows = []
    for site,(ring_ids,core_ids) in sites.items():
        ids = np.unique(np.r_[ring_ids,core_ids])
        ring = np.isin(ids,ring_ids)
        core = np.isin(ids,core_ids)
        assert not (core&ring).any()
        local = scans[:,ids,:]
        inside = np.isin(faces,core_ids).all(1)
        in_patch = np.searchsorted(ids, faces[inside])
        for j,name in enumerate(names):
            truth = local[j]
            others = np.delete(local,j,axis=0)
            xy = truth[:,:2].copy()
            anchor = np.flatnonzero(core)[np.argmin(np.linalg.norm(xy[core]-xy[core].mean(0),axis=1))]
            triangles = in_patch[(in_patch!=anchor).all(axis=1)]
            assert len(triangles) > 0
            origin = xy[ring].mean(0)
            sector = (xy[:,0]>=origin[0]).astype(int) + 2*(xy[:,1]>=origin[1])
            ring_errors = {"ring_quadratic":[], "two_mode_other_poses":[]}
            for q in range(4):
                held = ring & (sector==q)
                training = ring & ~held
                assert held.any()
                fit = predictors(xy,others,training,truth[training,2])
                for method,pred in fit.items():
                    ring_errors[method].extend(abs(pred[held]-truth[held,2]))
            estimates = predictors(xy,others,ring,truth[ring,2])
            # Hypothetical independent design evidence, revealed only in this comparison.
            estimates["two_modes_plus_one_true_depth"] = add_one_reference(
                estimates["two_mode_other_poses"],xy,ring,anchor,truth[anchor,2])
            scores = {}
            for method,pred in estimates.items():
                cv = float(np.quantile(ring_errors[method],.9)) if method in ring_errors else None
                scores[method] = evaluate(truth,pred,triangles,core,anchor,cv)
            rows.append({"site":site, "held_expression":name,"reference_expressions":len(others),
                         "exposed_ring_points":int(ring.sum()), "hidden_core_points":int(core.sum()),
                         "oracle_material_point":int(ids[anchor]), "off_mark_scored_triangles":len(triangles),
                         "result":scores})
    summary = {}
    for method in rows[0]["result"]:
        cases = [row["result"][method] for row in rows]
        rms = np.array([c["off_mark_area_rms_mm"] for c in cases])
        normal = [c["off_mark_mean_normal_error_deg"] for c in cases]
        ring_coverage = [c["fraction_points_within_held_ring_p90"] for c in cases]
        summary[method] = {
            "min_median_max_rms_mm": [float(x) for x in np.quantile(rms, [0, .5, 1])],
            "rms_within_prior_case_.15_mm": int(np.sum(rms <= .15)),
            "median_mean_normal_error_deg": float(np.median(normal)),
            "cells_with_at_least_90pct_points_in_ring_band":
                sum(fraction >= .90 for fraction in ring_coverage) if all(f is not None for f in ring_coverage) else None,
        }
    output = {"source":json.loads(SOURCE.read_bytes())["archive"], "registration_sha256":[digest(PATCH_A),digest(PATCH_B)],
              "unit":"millimetres", "same_subject":True, "site_overlap_control_vertices":len(set(sites["registered_071"][1])&set(sites["registered_073"][1])),
              "known_inputs":"fixed material identities, target chart x,y, and measured ring depth; other complete poses exclude the target. Raw source cm converted to mm.",
              "significance":"Descriptive single-character, overlapping-material development checks, not independent character trials or calibrated uncertainty.",
              "oracle":"One correct inner depth only in explicit conditional comparison. All algorithms scored on the same faces excluding that point and touching faces.",
              "summary":summary,"cells":rows}
    (OUT/"MASKED_DEPTH.json").write_text(json.dumps(output,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(summary))


if __name__=="__main__":
    run()
