"""Index real Blender, ordinary transport and native phase receipts for 098."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np

from ordinary098 import ROOT, ensure, pin, put, read
from audit097 import collect


def capture_release_motion(pose_arrays):
    win = 49.6365966796875, 49.63671875
    with np.load(pose_arrays["archive"]["path"], allow_pickle=False) as native:
        times = native["frames"].tolist()
        matched = [frame for frame in times if frame - int(frame) in [i - int(i) for i in win]]
        if len(matched) != 2:
            return None
        start, finish = (times.index(mark) for mark in matched)
        head, tail = native["points"][[start, finish]].astype(np.float64)
        mat0, mat1 = native["matrices"][[start, finish]]
        offset = (tail @ mat1[:3, :3].T + mat1[:3, 3]) - (head @ mat0[:3, :3].T + mat0[:3, 3])
        lengths = np.linalg.norm(offset, axis=1)
        peak_vertex = int(np.argmax(lengths))
    step = matched[1] - matched[0]
    return {"frame_pair": matched, "duration_frames": step, "frame_rate": 30,
            "peak_native_vertex": peak_vertex, "maximum_step_world_mm": float(lengths[peak_vertex] * 1000),
            "maximum_speed_world_m_s": float(lengths[peak_vertex] * 30 / step)}


def replay(path):
    summary = collect(path)
    source = read(path)
    if source.get("measured_native_delta"):
        summary["measured_native_delta"] = source["measured_native_delta"]
        summary["readback"] = {key: source[key] for key in
                               ("readback_before", "readback_active", "readback_reverted")}
        summary["observed_release_step"] = {name: capture_release_motion(receipt)
                                            for name, receipt in summary["readback"].items()}
    if source.get("refused_native"):
        summary["refused_native"] = source["refused_native"]
    if summary.get("native_trial"):
        preview = next(row for row in reversed(summary["business"])
                       if row["op"] == "preview_garment_repair" and not row["error"])
        body = read(Path(preview["wire"]["path"]))["value"]
        summary["new_printed_fields"] = sorted(body)
        summary["true_preview_wall_ns"] = preview["elapsed_ns"]
        summary["unknown"] = {k: v for k, v in body.items() if k in ("reason", "uncertainty", "remaining_unknown",
                              "first_refusal", "failed_phase", "stopped_phase", "transition_evidence")}
        if "finite_source_samples" in body:
            actual_native = body.get("preview_readback", {})
            summary["finite_contact_readback"] = {
                "source_pose_count": len(body["finite_source_samples"]),
                "finite_dose_count": len(body.get("finite_dose_observations", [])),
                "actual_contact_brackets": body.get("native_contact_brackets"),
                "phase_pose_capture_ns": body.get("phase_pose_capture_ns"),
                "phase_finite_dose_ns": body.get("phase_finite_dose_ns"),
                "readback_count_before_stop": len(actual_native.get("samples", [])),
                "first_native_failure_pose": next((row for row in actual_native.get("samples", [])
                                                   if row.get("finite_relation", {}).get("passes") is False), None),
                "qualifying_motion_after_readback": body.get("native_transition_motion"),
            }
    return summary


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, default=ROOT / "engineering/ORDINARY_098.json")
    args = cli.parse_args()
    ensure(args.output.resolve().is_relative_to(ROOT / "engineering"), "Audit output escapes owned scope")
    results = [replay(path) for path in sorted((ROOT / "engineering").glob("*/*/RESULT.json"))]
    print(put(args.output, {"cycle": ROOT.name, "slots": results,
                           "preopen_failures": [pin(item) for item in (ROOT / "engineering").glob(
                               "*/PREOPEN_FAILURE.json")],
                           "actual_ordinary_business": sum(len(item["business"]) for item in results)}))
