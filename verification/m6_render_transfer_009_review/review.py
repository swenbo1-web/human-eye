"""Recompute four saved-mesh and image outcomes from the fixed 009 artifacts."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image


COMMIT = "220ad2d7b28edbc31f516327570b7847d340fa36"
STAGE = "verification/m6_render_transfer_009"
CASES = ("horse_damage", "horse_normal", "face_damage", "face_normal")
VIEWS = ("forearm_side", "forearm_45", "forearm_front")


def read(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def rms(distances):
    return float(np.sqrt(np.mean(distances ** 2)))


def image(path):
    with Image.open(path) as source:
        assert source.size == (640, 640)
        return np.array(source.convert("RGB"), dtype=np.int16)


def validate_descriptor(row):
    raw = Path(row["path"]).read_bytes()
    assert (len(raw), sha(raw)) == (row["bytes"], row["sha256"])


def assess(root, name):
    prep = root / "private/preparation" / name
    case = root / "private/cases" / name
    final = case / "f/final/batch_attempts"
    packet = np.load(case / "input/current.npz")
    saved_before = np.load(prep / "c/read/00/readback.npz")
    reference = np.load(prep / "r/read/00/readback.npz")
    saved = np.load(final / "read00/readback.npz")
    payload = np.load(case / "solution/weighted_delta.npz")
    fields = np.load(case / "weights/fields.npz")
    fits = np.load(case / "solution/fit_arrays.npz")
    freeze = read(case / "PROPOSAL_FREEZE.json")
    receipt = read(final / "read00/receipt.json")
    for k in ("input_blend", "readback_npz"):
        validate_descriptor(receipt[k])
    render = read(final / "render00/receipt.json")
    assert render["current_blend"] == receipt["input_blend"]
    for k in ("vertices_local", "vertices_world"):
        np.testing.assert_array_equal(saved_before[k], packet[k])
    for k in ("source_ids", "faces", "matrix_world", "poly_offsets", "poly_vertices", "triangle_polygon_ids"):
        np.testing.assert_array_equal(saved_before[k], saved[k])
        np.testing.assert_array_equal(saved_before[k], reference[k])
    initial, target, actual = (p["vertices_world"] for p in (saved_before, reference, saved))
    support = np.flatnonzero(np.any(initial != target, axis=1))
    np.testing.assert_array_equal(support, np.load(prep / "target.npz")["support_ids"])
    F, I = packet["F_source_ids"], packet["I_ids"]
    edges = packet["local_edges"]
    ell = np.linalg.norm(initial[edges[:, 0]] - initial[edges[:, 1]], axis=1).mean()
    np.testing.assert_allclose(ell, freeze["ell"], rtol=1e-12, atol=0)
    ids, delta = payload["source_ids"], payload["displacements_world"]
    weights = fields["weights"]
    np.testing.assert_array_equal(delta, weights[ids, None] * freeze["displacement_vector_world"])
    if not len(support):
        np.testing.assert_array_equal(ids, [min(I)])
        np.testing.assert_array_equal(delta, 0)
        assert np.count_nonzero(weights) == 0
    trans = np.linalg.inv(packet["matrix_world"])
    local = saved_before["vertices_local"].copy()
    local[ids] = (initial[ids] + delta) @ trans[:3, :3].T + trans[:3, 3]
    np.testing.assert_array_equal(local, saved["vertices_local"])
    change = np.flatnonzero(np.any(local != saved_before["vertices_local"], axis=1))
    assert np.isin(change, I).all()
    error0 = np.linalg.norm(initial - target, axis=1)
    error1 = np.linalg.norm(actual - target, axis=1)
    misedit = np.linalg.norm(actual - initial, axis=1)[np.setdiff1d(I, support)]
    damage_gain = 1-rms(error1[support])/rms(error0[support]) if len(support) else None
    region_gain = 1-rms(error1[F])/rms(error0[F]) if rms(error0[F]) else None
    counts = [len(np.intersect1d(support, change)), len(np.setdiff1d(change, support)), len(np.setdiff1d(support, change))]
    sums, local_sq, local_abs = {}, [0, 0], [0, 0]
    for i, view in enumerate(VIEWS):
        ref = image(prep / "r/render/00/images" / (view + ".png"))
        masks = fits["sampled_pixel_mask"]
        values = []
        for j, folder in enumerate([prep / "c/render/00/images", final / "render00/images"]):
            err = image(folder / (view + ".png")) - ref
            values.append(int(np.abs(err).sum()))
            if i < 2:
                patch = err[masks[i]].astype(np.int64)
                local_sq[j] += int(np.sum(patch ** 2))
                local_abs[j] += int(np.abs(patch).sum())
        sums[view] = values
    if len(support):
        assert damage_gain >= .30 and region_gain > 0 and rms(misedit)/ell <= .014506080599458708
    else:
        assert not len(change) and all(pair == [0, 0] for pair in sums.values())
    evaluation = read(case / "EVALUATION.json")
    tech = evaluation["technical"]["checks"]
    assert len(tech) == 22 and all(v is True for v in tech.values())
    return dict(TP_FP_FN=counts, support_gain=damage_gain, region_gain=region_gain,
                normal_RMS_over_ell=rms(misedit)/ell, normal_p95_over_ell=float(np.quantile(misedit,.95)/ell),
                normal_max_over_ell=float(max(misedit)/ell), image_RGB_L1=sums,
                fit_mask_actual_squared_RGB_error=local_sq, fit_mask_actual_absolute_RGB_error=local_abs,
                fit_mask_RGB_samples=int(fits["sampled_pixel_mask"].sum()*3), author_technical_checks=len(tech))


def review(repo):
    root = repo / STAGE
    git = ["git", "-C", str(repo)]
    paths = subprocess.check_output(git + ["ls-tree", "-r", "--name-only", COMMIT, "--", STAGE]).decode().splitlines()
    for path in paths:
        assert (repo / path).read_bytes() == subprocess.check_output(git + ["show", COMMIT + ":" + path])
    manifest = (root / "MANIFEST.json").read_bytes()
    rows = json.loads(manifest)["files"]
    assert len(set(row["path"] for row in rows)) == len(rows)
    for row in rows:
        raw = (root / row["path"]).read_bytes()
        assert (len(raw), sha(raw)) == (row["bytes"], row["sha256"])
    return dict(commit=COMMIT, git_files=len(paths), local_members=len(rows),
                local_bytes=sum(row["bytes"] for row in rows), manifest_sha256=sha(manifest),
                cases={name: assess(root, name) for name in CASES})


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1]).resolve()), indent=2, allow_nan=False))
