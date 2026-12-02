"""Independently reopen a real 032 two-layer save and rerender the current center decision."""
from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter_ns
import traceback

import numpy as np

from center_views032 import CASES, FREEZE, RUN, archive, checked, need, pin, read, write


def intake(args):
    family = read(FREEZE/"FROZEN.json")["cases"][args.case]
    reply = read(args.delivery)
    reply = reply.get("body", reply)
    reply = reply.get("reopen", reply)
    need(reply["status"] == "verified" and reply["verified"] is True and reply["saved"] is True,
         "A successful real delivery must have a Product independent readback")
    saved = reply["save_receipt"]
    disk = pin(saved["path"])
    readback = reply["verification"]["readback"]
    need(Path(disk["path"]).is_relative_to(RUN.resolve()) and saved["saved_sha256"] == disk["sha256"]
         and saved["bytes"] == disk["bytes"] and all(readback["checks"].values())
         and readback["pid"] != saved["saved_host_pid"],
         "Saved file and ordinary verification don't share independent custody")
    selected, final = archive.inverse_state(readback["object"], saved, read(checked(family["same_registration"])))
    source_031 = read(archive.RUN/"intake"/(args.case+".json"))
    source_digest = source_031["accepted_preview"]["base_geometry_sha256"]
    accepted_digest = family["accepted_geometry_sha256"]
    new_digest = saved["evaluated_geometry_sha256"]
    need(saved["base_geometry_sha256"] == source_digest and saved["selected_geometry_sha256"] == accepted_digest
         and saved["last_stroke"]["accepted_shape_key_coordinate_sha256"] == family["accepted_shape_key_coordinate_sha256"]
         and readback["last_stroke"]["geometry_by_weight"] == {"0/0": source_digest, "1/0": accepted_digest,
              "1/1": new_digest, "restored_1/1": new_digest},
         "Production save did not preserve the exact previously selected draft and real original")
    photos = {view: archive.photo_bundle(path, view, saved)
              for view, path in (("complete", args.complete), ("closeup", args.closeup)) if path is not None}
    need(list(photos) == family["required_views"], "Saved draft did not provide exactly the registered optical package")
    complete = photos["complete"]["body"]
    keys = ("preview_ref", "base_geometry_sha256", "evaluated_geometry_sha256", "render_appearance_sha256",
            "base_render_state_sha256", "preview_render_state_sha256", "camera_registration_sha256")
    need(all(photos[tag]["body"][k] == complete[k] for tag in photos for k in keys),
         "Near view and original view concern different current drafts")
    published = {role: item for bundle in photos.values() for role, item in bundle["images"].items()}
    need(all(Path(row["file"]["path"]).resolve().is_relative_to(RUN.resolve()) for row in published.values()),
         "Original photos must be from the current 032 experimental lane")
    sampling = {role: photos[view]["body"][name] for role, view, name in (
        ("target_angle", "complete", "regional_sampling"), ("closeup", "closeup", "closeup_sampling")) if view in photos}
    for sample in sampling.values():
        mark, = sample["marks"]
        for phase in ("before", "preview"):
            need(all(mark[phase][k] == v for k, v in family["native_marker"].items()),
                 "Publication did not use the one fixed native center marker")
    native = pin(args.native)
    need(Path(native["path"]).is_relative_to(RUN.resolve()), "The candidate arrays must come from this cycle's cold read")
    return {"case": args.case, "object": saved["object"], "accepted_layer": selected, "stroke_layer": final,
            "delivery": disk, "actual_delivery_verification": pin(args.delivery),
            "actual_operation_id": saved["operation_id"], "actual_preview_ref": saved["preview_ref"],
            "actual_saved_host_pid": saved["saved_host_pid"], "actual_product_reopen_pid": readback["pid"],
            "actual_geometry_sha256": {"source": source_digest, "accepted": accepted_digest, "preview": new_digest},
            "actual_appearance_sha256": complete["render_appearance_sha256"], "optics": family["visual"],
            "selected_key_sha256": saved["last_stroke"]["accepted_shape_key_coordinate_sha256"],
            "stroke_key_sha256": saved["shape_key_coordinate_sha256"],
            "other_shape_keys_sha256": saved["last_stroke"]["unchanged_shape_keys_sha256"],
            "connected_resources_sha256": saved["last_stroke"]["connected_resource_paths_sha256"],
            "assets030": {"source": source_031["original_inputs"]["arrays"],
                          "accepted": family["accepted_medium_native"], "preview": native},
            "publications": {tag: bundle["pin"] for tag, bundle in photos.items()},
            "published": published, "published_sampling": sampling,
            "worker": pin(archive.__file__), "product_modules": {tag: pin(args.product_src/"human_eye_plugin"/tag)
                                                                   for tag in archive.SOURCE_FILES},
            "roles": list(archive.FULL + (("closeup",) if args.closeup is not None else ()))}


def verify(args):
    started = perf_counter_ns()
    job = intake(args)
    out = args.output.resolve()
    need(out.is_relative_to(RUN.resolve()), "Cold artifacts must stay inside the exclusive current run")
    out.mkdir(parents=True, exist_ok=False)
    write(out/"INTAKE.json", job)
    launch_start = perf_counter_ns()
    records, processes = {}, {}
    for state in archive.STATES:
        try:
            records[state], processes[state] = archive.launch(job, state, out/state, args.blender.resolve(strict=True), args.timeout_s)
        except Exception:
            leaf = out/state
            processes[state] = {"state": state, "error": traceback.format_exc(),
                                "process": pin(leaf/"PROCESS.json") if (leaf/"PROCESS.json").is_file() else None}
    launch_end = perf_counter_ns()
    evidence = {"status": "failed", "intake": pin(out/"INTAKE.json"), "delivery": job["delivery"],
                "processes": processes, "state_readbacks": {state: pin(out/state/"REOPEN.json") for state in records}}
    try:
        need(set(records) == set(archive.STATES) and len({row["pid"] for row in records.values()}) == 3,
             "Each real saved state must be reproduced by its own Blender process")
        compare = {role+suffix: archive.compare_png(job["published"][role+suffix], picture)
                   for state, suffix in (("accepted", "_before"), ("preview", "_preview"))
                   for role, picture in records[state]["views"].items()}
        role = "closeup" if args.closeup is not None else "target_angle"
        a, b = (records[state]["native_sampling"][role]["marks"][0] for state in ("accepted", "preview"))
        motion = float(np.linalg.norm(np.asarray(b["full_xy"]) - a["full_xy"]))
        file_and_media_unchanged = job["delivery"] == pin(job["delivery"]["path"]) and all(
            pin(row["file"]["path"])["sha256"] == row["sha256"] for row in job["published"].values())
        evidence.update(status="verified" if motion >= 2 and file_and_media_unchanged
                        and all(row["color_encoding_exact"] for row in compare.values()) else "visual_or_custody_mismatch",
                        same_native_sampling={"role": role, "motion_px": motion, "accepted": a, "preview": b},
                        published_vs_reopened=compare, same_disk_and_original_pngs=file_and_media_unchanged,
                        immutable_unrepaired_source_views=records["source"]["views"])
    except Exception:
        evidence["comparison_error"] = traceback.format_exc()
    at = perf_counter_ns()
    evidence["wall_ns"] = {"intake": launch_start-started, "cold_blender": launch_end-launch_start,
                           "postprocessing": at-launch_end, "total_before_write": at-started}
    write(out/"RESULT.json", evidence)
    return evidence["status"]


def check_historical_pair(editor_complete, historical_complete, historical_review, frozen):
    """Cross-bind captured ordinary publications for two separate read/edit sessions."""
    cases = read(FREEZE/"FROZEN.json")["cases"]
    expected = cases["face"]
    primary = read(editor_complete)
    comparison = read(historical_complete)
    editor, reviewer = (body["body"] for body in (primary, comparison))
    report = read(historical_review)
    report = report.get("body", report.get("result", report))
    pins = reviewer["saved_state"]
    historical = report["transition_detection"]["binding"]
    lineage = historical["historical_trial"]
    need(reviewer["view_set"] == editor["view_set"] == "complete"
         and reviewer["preview_ref"] == "current" and editor["preview_ref"] != "current"
         and pins["review_only"] and report["read_only"]
         and historical["phase"] == "historical_trial_not_live_activation"
         and lineage["is_current_live_draft"] is False
         and lineage["preview_ref"] == editor["preview_ref"]
         and historical["evaluated_geometry_sha256"] == editor["evaluated_geometry_sha256"]
         and historical["selected_geometry_sha256"] == editor["base_geometry_sha256"] == expected["accepted_geometry_sha256"]
         and historical["approved_reference_sha256"] == expected["same_reference"]["sha256"],
         "The independent review is not the archived version of this exact editor draft")
    need(all(reviewer[key] == editor[key] for key in (
            "base_geometry_sha256", "evaluated_geometry_sha256", "render_appearance_sha256",
            "base_render_state_sha256", "preview_render_state_sha256", "camera_registration_sha256")),
         "The editor and read-only comparison disagree about native scene, optics, or coloration")
    need(pins["before_sha256"] == pin(checked(frozen["before"]))["sha256"]
         and pins["preview_sha256"] == pin(checked(frozen["preview"]))["sha256"],
         "Independent read-only perspective uses different saved snapshot bytes")
    primary_photos, secondary_photos = primary["images"], comparison["images"]
    roles = {role+"_"+state for role in archive.FULL for state in ("before", "preview")}
    need(set(primary_photos) == set(secondary_photos) == roles, "Full historical image roles differ")
    for role in roles:
        need(primary_photos[role]["camera"] == secondary_photos[role]["camera"]
             and primary_photos[role]["evaluated_geometry_sha256"] == secondary_photos[role]["evaluated_geometry_sha256"],
             "Historical view camera or native geometry differs from the actual editor photograph")
    photo_results = {role: archive.compare_png(primary_photos[role], secondary_photos[role]["file"]) for role in sorted(roles)}
    need(all(obs["color_encoding_exact"] for obs in photo_results.values()), "Archive PNG color encoding mismatch")
    return {"status": "verified_same_historical_draft", "editor": pin(editor_complete),
            "historical": pin(historical_complete), "review": pin(historical_review), "frozen_snapshot_files": frozen,
            "binding": historical, "original_png_comparison": photo_results,
            "scope": "The read-only gallery concerns the historical two-state snapshot. It does not open that editor's active draft."}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("case", choices=CASES)
    p.add_argument("--delivery", type=Path, required=True)
    p.add_argument("--complete", type=Path, required=True)
    p.add_argument("--closeup", type=Path)
    p.add_argument("--native", type=Path, required=True)
    p.add_argument("--product-src", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--blender", type=Path, default=archive.BLENDER)
    p.add_argument("--timeout-s", type=float, default=90.)
    args = p.parse_args()
    need(5 <= args.timeout_s <= 300, "Use a bounded deadline per independent Blender owner")
    raise SystemExit(0 if verify(args) == "verified" else 1)
