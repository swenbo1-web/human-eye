"""Read sealed 015 artifacts. Recompute geometry, pixels and fixed-field diagnostics."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def archive(path):
    with np.load(path, allow_pickle=False) as data:
        return {key: data[key] for key in data.files}


def check(actual, reported):
    np.testing.assert_allclose(actual, reported, rtol=2e-10, atol=2e-12)


def rgb_error(path, reference):
    with Image.open(path) as left, Image.open(reference) as right:
        a, b = [np.asarray(im.convert("RGB"), dtype=np.int16) for im in (left, right)]
        assert a.shape == b.shape == (640, 640, 3)
        return int(np.abs(a - b).sum())


def fold(vertices, triangles, edge):
    """Angle magnitude; the absolute change agrees with the signed convention here."""
    faces = triangles[np.isin(triangles, edge).sum(axis=1) == 2]
    assert len(faces) == 2
    cross = np.cross(vertices[faces[:, 1]] - vertices[faces[:, 0]],
                     vertices[faces[:, 2]] - vertices[faces[:, 0]])
    a, b = cross / np.linalg.norm(cross, axis=1)[:, None]
    return np.arctan2(np.linalg.norm(np.cross(a, b)), np.dot(a, b))


def fixed_field_diagnostics(root, current, target, final, support, editable, ell, triangles):
    fit = read(root / "SOLVE.json")["fit"]
    meta = fit["diagnostics"]
    basis = np.array(meta["pca"]["basis"])
    coords = (current - current[meta["center_source_id"]]) @ basis.T / ell
    t = np.clip((np.linalg.norm(coords[:, :2], axis=1) - 3) / 3, 0, 1)
    taper = 1 - t**3 * (10 - 15*t + 6*t*t)
    allowed = support if meta["diagnostic"] else editable

    def replay(parameters):
        x, y, sx, sy, amp = parameters[-5:]
        gaussian = amp * np.exp(-0.5 * (((coords[:, 0]-x)/sx)**2 + ((coords[:, 1]-y)/sy)**2))
        field = np.zeros_like(current)
        field[allowed] = (ell * taper[allowed] * gaussian[allowed])[:, None] * basis[2]
        return field

    # Reproduce the actual output before interpreting the recorded initial parameters.
    proposed = archive(root / "payload.npz")
    check(replay(fit["parameters"])[proposed["source_ids"]], proposed["displacements_world"])
    start = replay(fit["initial_parameters"])
    # Compare the two archived profiles fairly. For each, eliminate the ten
    # nuisance background coefficients by ordinary least squares on the same data.
    rows = np.array(meta["fit_source_ids"])
    x, y, z = coords[rows].T
    polynomial = np.column_stack([x**j * y**k for j in range(4) for k in range(4-j)])
    active = np.isin(rows, allowed) if meta["diagnostic"] else np.ones(len(rows), dtype=bool)

    def profiled_objective(parameters):
        cx, cy, sx, sy, amp = parameters[-5:]
        bump = amp * np.exp(-0.5*(((x-cx)/sx)**2 + ((y-cy)/sy)**2))
        data = z + bump * active
        background = polynomial @ np.linalg.lstsq(polynomial, data, rcond=None)[0]
        term = np.mean((background-data)**2)
        angle_change = fold(current + replay(parameters), triangles, [8, 118]) - fold(current, triangles, [8, 118])
        return float(term + fit["angular_weight"]*(angle_change/(np.pi/6))**2)

    final_objective = profiled_objective(fit["parameters"])
    check(final_objective, fit["objective"])
    needed = (target - current)[support]
    moved = (final - current)[support]
    initial_norm = np.linalg.norm(needed)
    scale = max(0., np.vdot(needed, moved) / np.vdot(moved, moved))
    corrected = np.linalg.norm(needed - scale * moved)
    direction = np.average(needed, axis=0)
    direction /= np.linalg.norm(direction)
    largest_needed = int(support[np.argmax(np.linalg.norm(needed, axis=1))])
    largest_output = int(support[np.argmax(np.linalg.norm(moved, axis=1))])
    return dict(center=int(meta["center_source_id"]), largest_needed=largest_needed,
                largest_output_on_support=largest_output,
                basis_angle_deg=float(np.degrees(np.arccos(np.clip(direction @ basis[2], -1, 1)))),
                profiled_public_objective_at_registered_start=profiled_objective(fit["initial_parameters"]),
                profiled_public_objective_at_solution=final_objective,
                best_nonnegative_scale=float(scale),
                best_support_RMSE_reduction_at_fixed_profile=float(1 - corrected / initial_norm),
                registered_start_support_RMSE_reduction=float(1 - np.linalg.norm(needed - start[support]) / initial_norm),
                registered_start_normal_editable_RMS_over_ell=float(np.sqrt(np.mean(np.sum(
                    start[np.setdiff1d(editable, support)]**2, axis=1))) / ell))


def verify(root):
    main = read(root / "RESULTS.json")
    diag = read(root / "DIAGNOSTIC_RESULTS.json")
    assert main["sealed_epoch"] < main["private_truth_opened_epoch"] < main["assessment_complete_epoch"]
    assert main["assessment_complete_epoch"] < diag["diagnostic_sealed_epoch"] < diag["private_truth_opened_epoch"]
    private = root / "private"
    clean = archive(private / "initial/normal/reopened/readback.npz")
    target = clean["vertices_world"]
    outcomes = {}
    for name, record in {**main["cells"], "diagnostic_B": diag["cell"]}.items():
        condition = "normal" if name.startswith("normal") else "damage"
        case = private / "public" / condition
        run = private / "runs" / name
        src = archive(private / "initial" / condition / "reopened/readback.npz")
        observed = archive(run / "reopened/readback.npz")
        template = archive(case / "geometry.npz")
        for key in ("faces", "matrix_world", "source_ids", "poly_offsets", "poly_vertices"):
            np.testing.assert_array_equal(clean[key], src[key])
            np.testing.assert_array_equal(src[key], observed[key])
        current, final = src["vertices_world"], observed["vertices_world"]
        np.testing.assert_array_equal(src["source_ids"], np.arange(len(current)))
        np.testing.assert_array_equal(src["matrix_world"], np.eye(4))
        np.testing.assert_array_equal(src["vertices_local"].astype(float), current)
        np.testing.assert_array_equal(observed["vertices_local"].astype(float), final)
        payload = archive(run / "payload.npz")
        rebuilt = src["vertices_local"].copy()
        ids = payload["source_ids"]
        rebuilt[ids] = (current[ids] + payload["displacements_world"]).astype(rebuilt.dtype)
        assert rebuilt.tobytes() == observed["vertices_local"].tobytes()
        S = np.flatnonzero(np.any(current != target, axis=1))
        F, I = template["F_source_ids"], template["I_ids"]
        U = np.setdiff1d(I, S)
        edges = template["local_edges"]
        ell = np.mean(np.linalg.norm(current[edges[:, 0]] - current[edges[:, 1]], axis=1))
        check(ell, record["ell"])
        moved = np.flatnonzero(np.any(current != final, axis=1))
        assert not len(np.setdiff1d(moved, I))
        assert len(np.intersect1d(moved, S)) == record["changed_support_points"]
        assert len(np.intersect1d(moved, U)) == record["changed_normal_editable_points"]
        lengths = np.linalg.norm(final[U] - current[U], axis=1) / ell
        normal_rms = np.sqrt(np.mean(lengths**2))
        check([normal_rms, np.percentile(lengths, 95), max(lengths)],
              [record["normal"]["normal_editable"][k+"_over_ell"] for k in ("rms", "p95", "maximum")])
        change_deg = np.degrees(abs(fold(final, src["faces"], [8, 118]) - fold(target, src["faces"], [8, 118])))
        check(change_deg, record["fold"]["marker"]["absolute_error_vs_clean_deg"])
        pixels = {}
        for item in record["image"]["per_view"]:
            view = item["role"]
            pixels[view] = rgb_error(run / "images/neutral" / (view+".png"), case / "reference" / (view+".png"))
            assert pixels[view] == item["absolute_sum"]
        out = dict(support=len(S), normal_editable=len(U), moved=len(moved), normal_RMS_over_ell=float(normal_rms),
                   marker_error_deg=float(change_deg), image_errors=pixels)
        if len(S):
            for domain, key in ((S, "support_3D_RMSE"), (F, "full_ROI_3D_RMSE")):
                gain = 1 - np.linalg.norm((final-target)[domain]) / np.linalg.norm((current-target)[domain])
                check(gain, record[key]["reduction_fraction"])
                out[key+"_reduction"] = float(gain)
            out["fixed_field"] = fixed_field_diagnostics(run, current, target, final, S, I, ell, src["faces"])
            passed = out["support_3D_RMSE_reduction"] >= .30 and out["full_ROI_3D_RMSE_reduction"] > 0 and normal_rms <= .014506080599458708
        else:
            passed = not len(moved)
        assert bool(passed) == record["contract_pass"]
        out["geometry_pass"] = bool(passed)
        outcomes[name] = out
    return outcomes


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sealed_directory", type=Path)
    print(json.dumps(verify(parser.parse_args().sealed_directory), ensure_ascii=False, indent=2, allow_nan=False))
