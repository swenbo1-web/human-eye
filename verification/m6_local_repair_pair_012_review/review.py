"""Recompute the Spot pair from Blender readbacks and original RGB frames."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def bound(root, record):
    path = (root / record["path"]).resolve()
    assert path.is_relative_to(root)
    data = path.read_bytes()
    assert len(data) == record["bytes"] and hashlib.sha256(data).hexdigest() == record["sha256"]
    return path


def saved_mesh(root, state):
    receipt = read(bound(root, state["receipt"]))
    assert receipt["status"] == "read_actual_saved_blend"
    assert receipt["input_unchanged"] and not receipt["writer_arrays_or_receipts_read"]
    for state_key, reader_key in (("blend", "input_blend"), ("readback", "readback_npz")):
        assert bound(root, state[state_key]) == bound(root, receipt[reader_key])
    with np.load(bound(root, state["readback"]), allow_pickle=False) as packet:
        return dict(packet)


def rgb(path):
    with Image.open(path) as image:
        assert image.size == (640, 640)
        return np.array(image.convert("RGB"), dtype=np.int16)


def rmse(delta, ids):
    return float(np.sqrt(np.mean(np.sum(delta[ids] ** 2, axis=1))))


def review(root):
    seal = read(root / "SEALED_PAIR.json")
    assessment = read(root / "ASSESSMENT.json")
    assert bound(root, assessment["seal"]) == root / "SEALED_PAIR.json"
    assert assessment["private_truth_opened_epoch"] > seal["epoch"]
    pixel_scores = {}
    for name, views in seal["ranking"]["per_view"].items():
        scores = []
        for view in views:
            reference = rgb(bound(root, view["reference"]))
            frame = rgb(bound(root, view["candidate"]))
            score = int(np.abs(frame - reference).sum())
            assert score == view["absolute_sum"] and reference.size == view["samples"]
            scores.append(score)
        pixel_scores[name] = scores
    normal_mesh = saved_mesh(root, read(bound(root, seal["private_truth_descriptor"])))
    initial = saved_mesh(root, seal["sources"]["initial"])
    truth = normal_mesh["vertices_world"]
    xyz = initial["vertices_world"]
    with np.load(bound(root, seal["public_packet"]), allow_pickle=False) as packet:
        np.testing.assert_array_equal(packet["vertices_world"], xyz)
        editable, region, edges = packet["I_ids"], packet["F_source_ids"], packet["local_edges"]
    ell = np.linalg.norm(xyz[edges[:, 0]] - xyz[edges[:, 1]], axis=1).mean()
    damage = np.flatnonzero(np.any(normal_mesh["vertices_local"] != initial["vertices_local"], axis=1))
    assert np.isin(damage, editable).all()
    healthy = np.setdiff1d(editable, damage)
    protected = np.setdiff1d(np.arange(len(xyz)), editable)
    frame = seal["public_frame"]
    radius = .8 * frame["kernel_R"]
    guess = editable[np.linalg.norm(xyz[editable, 1:] - frame["anchor_yz"], axis=1) < radius]
    rows = {}
    for label, state in seal["candidates"].items():
        mesh = saved_mesh(root, state)
        for key in ("matrix_world", "source_ids", "poly_offsets", "poly_vertices", "faces", "triangle_polygon_ids"):
            np.testing.assert_array_equal(mesh[key], initial[key])
        np.testing.assert_array_equal(mesh["vertices_local"][protected], initial["vertices_local"][protected])
        motion = mesh["vertices_world"] - xyz
        residual = mesh["vertices_world"] - truth
        changed = np.flatnonzero(np.any(mesh["vertices_local"] != initial["vertices_local"], axis=1))
        assert set(changed) == set(state["actual_changed_ids"])
        rows[label] = dict(
            editable_motion_RMS_over_ell=rmse(motion, editable) / ell,
            healthy_motion_RMS_over_ell=rmse(motion, healthy) / ell,
            damage_RMSE_reduction=1 - rmse(residual, damage) / rmse(xyz - truth, damage),
            region_RMSE_reduction=1 - rmse(residual, region) / rmse(xyz - truth, region),
            damage_SSE=float((residual[damage] ** 2).sum()), healthy_SSE=float((residual[healthy] ** 2).sum()),
            healthy_share_of_motion_energy=float((motion[healthy] ** 2).sum() / (motion[editable] ** 2).sum()),
            tp=len(np.intersect1d(changed, damage)), fp=len(np.intersect1d(changed, healthy)),
            fn=len(np.setdiff1d(damage, changed)),
        )
    extra_damage = rows["B"]["damage_SSE"] - rows["A"]["damage_SSE"]
    extra_healthy = rows["B"]["healthy_SSE"] - rows["A"]["healthy_SSE"]
    return dict(
        source_points=len(xyz), region=len(region), editable=len(editable), damage=len(damage), healthy=len(healthy),
        source_edge_length=float(ell), RGB_absolute_error=pixel_scores, candidates=rows,
        public_rule_location=dict(tp=len(np.intersect1d(guess, damage)), fp=len(np.setdiff1d(guess, damage)),
                                  fn=len(np.setdiff1d(damage, guess))),
        damage_share_of_extra_3D_SSE=extra_damage / (extra_damage + extra_healthy),
        healthy_share_of_extra_3D_SSE=extra_healthy / (extra_damage + extra_healthy),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.stage.resolve()), indent=2, allow_nan=False))
