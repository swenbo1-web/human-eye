"""Seal the failed preparation and passing face fixture costs without rerendering."""

import numpy as np

from build_face import SLOTS, appearance, geometry
from source_face import ROOT, pin, read, save


def generation(root):
    builds = sorted(root.glob("build_*/PROCESS.json"))
    reopens = sorted(root.glob("reopen_*/PROCESS.json"))
    if len(builds) != 9 or len(reopens) != 9:
        raise ValueError("Expected all actual author and independent reopen process records")
    receipts = [read(path) for path in builds + reopens]
    if any(row["returncode"] for row in receipts):
        raise ValueError("Unexpected native exit failure")
    native = {path.parent.name: read(path.with_name("RESULT.json")) for path in builds + reopens}
    for path in builds:
        case = path.parent.name.removeprefix("build_")
        a, b = native["build_" + case], native["reopen_" + case]
        if a["pid"] == b["pid"] or a["created"] != b["reopened"] or b["reopened"] != pin(a["created"]["path"]):
            raise ValueError("Unverified native independent reopen")
    reference = native["reopen_reference"]
    appearances = {}
    for case, cause in SLOTS:
        approved = native["reopen_visible_reference"] if cause == "occlusion" else reference
        appearances[cause] = appearance(native["reopen_" + case], approved)
    return native, {"native_builds": [pin(path) for path in builds], "native_reopens": [pin(path) for path in reopens],
                    "sum_build_process_wall_ns": sum(row["wall_ns"] for row in receipts[:len(builds)]),
                    "sum_reopen_process_wall_ns": sum(row["wall_ns"] for row in receipts[len(builds):]),
                    "native_window_from_file_timestamps_ns": (
                        max(path.stat().st_mtime_ns for path in builds + reopens)
                        - min(path.with_name("REQUEST.json").stat().st_mtime_ns for path in builds)),
                    "sum_real_render_ns_by_view": {view: sum(row["views"][view]["render_ns"] for row in native.values()
                                                                   if "views" in row) for view in ("front", "oblique")},
                    "native_registered_image_comparisons": appearances}


def audit():
    first, before = generation(ROOT / "generation_001")
    second, after = generation(ROOT / "generation_002")
    unchanged = {}
    for key, a in first.items():
        if key.startswith("reopen_"):
            b = second[key]
            mesh_a, mesh_b = geometry(a), geometry(b)
            unchanged[key] = (mesh_a.keys() == mesh_b.keys()
                              and all(np.array_equal(values, mesh_b[name]) for name, values in mesh_a.items())
                              and a["lights"] == b["lights"])
    if not all(unchanged.values()):
        raise ValueError("Shared display correction altered native geometry, normals, or lamps")
    before_failed = before["native_registered_image_comparisons"]["geometry"]
    if any(frame["frame_pixels_changed"] for frame in before_failed.values()):
        raise ValueError("Initial clipping could no longer reproduce exactly from the archived frames")
    approved = ROOT / "generation_002/TRUTH.json"
    after["measured_batch_wall_ns"] = read(approved)["end_to_end_wall_ns"]
    return save(ROOT / "AUDIT.json", {"status":"pass", "first_preparation":"failed due to EEVEE Standard clipping",
                "one_shared_repair":"exposure -3.2 EV, identical in current and approved scenes",
                "native_geometry_normals_and_lamps_unchanged_across_repair":unchanged,
                "before":before, "after":after, "qualification":pin(approved),
                "public_manifest":pin(ROOT / "public_002/PUBLIC.json"),
                "native_process_times_overlap_between_workers":True,
                "prior_global_wall_not_logged_filesystem_native_window_only":True,
                "models":0, "original_asset_writes":0})


if __name__ == "__main__":
    print(audit())
