"""Check public messages in a fresh 011 run and compare three archived repair candidates."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

import numpy as np


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check_run(root):
    report = read(root / "PREFLIGHT.json")
    assert report["status"] == "pass" and all(report["checks"].values())
    packet = (root / "fixture/input.npz").read_bytes()
    checks = {}
    for cell in ("x02", "x03"):
        session = root / "sessions" / cell
        case = root / "consumer_cases" / cell
        bridge = root / "stdio" / (cell + "_bridge")
        state = read(session / "session.json")
        spec = read(session / "spec.json")
        assert state["initial_npz"] == state["current_npz"] == spec["initial_npz"] == str(session / "input.npz")
        assert packet == (session / "input.npz").read_bytes() == (case / "input.npz").read_bytes()
        assert state["version"] == 0 and state["pending"] is None and state["operations"] == []
        assert read(bridge / "tool_01/REQUEST.json")["name"] == "state"
        assert read(bridge / "BRIDGE_RESULT.json")["suggestion_runs"] == []
        msg = read(bridge / "tool_02/RESPONSE.json")
        rows = read(bridge / "tool_02/COMPLETE_RESULT.json")["images"]
        assert not msg["isError"] and len(rows) == len(msg["content"]) - 1 == 4
        for row, block in zip(rows, msg["content"][1:]):
            raw = base64.b64decode(block["data"], validate=True)
            assert block["type"] == "image" and block["mimeType"] == "image/png"
            assert raw == (root / "fixture/images" / (row["role"] + ".png")).read_bytes()
            assert sha(raw) == row["sha256"]
        checks[cell] = dict(first_version=state["version"], image_blocks=len(rows), packet_sha256=sha(packet))
    for cell in ("x01", "x04"):
        tool = root / "stdio" / (cell + "_bridge") / "tool_01"
        assert read(tool / "RESPONSE.json")["isError"]
        checks[cell] = read(tool / "PRIVATE_ERROR.json")["message"]
        assert checks[cell] == "session_state_artifact_outside_cell"
    jobs = [read(path) for path in (root / "processes").glob("b_*.json")]
    assert len(jobs) == 7 and all(job["returncode"] == 0 for job in jobs)
    return dict(checks=checks, preflight_passed=report["passed"], preflight_total=report["total"],
                receipt_sha256=sha((root / "PREFLIGHT.json").read_bytes()), wall_s=report["wall_s"],
                blender_processes=len(jobs), blender_sum_wall_s=sum(job["full_process_wall_s"] for job in jobs))


def archived_face_probe(verification):
    """Rank only nonzero candidates by observable strain and movement. Labels are kept out of scoring."""
    stage = verification / "m6_repair_consumption_010/private"
    prior = verification / "m6_render_transfer_009/private/cases/face_damage/f/final"
    packet = np.load(stage / "consumer_cases/c05/input.npz", allow_pickle=False)
    xyz = packet["vertices_world"]
    ids = packet["I_ids"]
    triangles = packet["faces"]
    pairs = np.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    edges = np.unique(np.sort(pairs, axis=1), axis=0)
    edges = edges[np.isin(edges, ids).any(axis=1)]
    start, end = edges.T
    lengths = np.linalg.norm(xyz[end] - xyz[start], axis=1)
    tolerance = 64 * np.finfo(float).eps * np.linalg.norm(np.ptp(xyz, axis=0))
    usable = lengths > tolerance
    roi_edges = packet["local_edges"]
    ell = np.linalg.norm(xyz[roi_edges[:, 0]] - xyz[roi_edges[:, 1]], axis=1).mean()
    candidates = {"009": prior / "batch_attempts/read00/readback.npz",
                  "P": stage / "sessions/c05/versions/001/independent00/readback.npz",
                  "N": stage / "sessions/c06/versions/001/independent00/readback.npz"}
    rows = {}
    for name, path in candidates.items():
        with np.load(path, allow_pickle=False) as outcome:
            edited = outcome["vertices_world"]
            np.testing.assert_array_equal(outcome["source_ids"], packet["source_ids"])
            np.testing.assert_array_equal(outcome["faces"], triangles)
        new_lengths = np.linalg.norm(edited[end] - edited[start], axis=1)
        relative_strain = np.abs(new_lengths[usable] - lengths[usable]) / lengths[usable]
        move_rms = np.sqrt(np.mean(np.sum((edited[ids] - xyz[ids]) ** 2, axis=1)))
        rows[name] = dict(candidate_sha256=sha(path.read_bytes()), p95_abs_edge_strain=np.quantile(relative_strain, .95),
                          rms_motion_over_ell=move_rms / ell)
    return dict(incident_edges=len(edges), usable_edges=int(usable.sum()), editable=len(ids), candidates=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("verification", type=Path)
    parser.add_argument("fresh_receipt_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(dict(fresh_run=check_run(args.fresh_receipt_dir.resolve()),
                          face_development_probe=archived_face_probe(args.verification.resolve())),
                     ensure_ascii=False, indent=2, allow_nan=False))
