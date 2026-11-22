"""Verify the frozen release and record costs that are outside the nested Blender measurements."""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_context import CYCLE, HERE, PRIVATE, artifact, fresh, read, verify
from witness_rays import connected_components, np


def check_release():
    index_path = HERE / "INDEX.json"
    index = read(index_path)
    seal_path = PRIVATE / "SEALED.json"
    inventory_path = PRIVATE / "INVENTORY.json"
    if (index["sealed_sha256"] != artifact(seal_path)["sha256"]
            or index["inventory_sha256"] != artifact(inventory_path)["sha256"]):
        raise ValueError("release_digest_not_bound")
    sealed = read(seal_path)
    for ref in read(inventory_path)["members"]:
        verify(ref)
    for ref in index["local_outputs"]:
        verify(dict(ref, path=str(HERE / ref["path"])))
    bound = read(PRIVATE / "BOUND.json")
    packet = verify(bound["current_numeric_packet"])
    audit = read(verify(sealed["native_rays"]))
    start = time.perf_counter()
    with np.load(packet, allow_pickle=False) as data:
        faces, ids = (data[k] for k in ("faces", "source_ids"))
    parsed = time.perf_counter()
    vertices, triangles = connected_components(faces, ids)
    timed = time.perf_counter()
    for row in audit["components"]:
        group = row["component_min_source_id"]
        if (not np.array_equal(np.flatnonzero(triangles == group), row["native_triangle_rows"])
                or not np.array_equal(ids[vertices == group], row["native_source_vertex_ids"])):
            raise ValueError("independent_connected_component_replay_differs")
    validation = time.perf_counter() - timed
    frozen = read(PRIVATE / "FROZEN_MARKERS.json")
    for row in frozen["markers"]:
        previous = bound["prior_neighborhoods"][row["name"]][row["side"]]
        for role, field, radius in (("front","front_pixel","uncertainty_px"),
                                    ("angled","oblique_pixel","oblique_uncertainty_px")):
            old = previous[role]
            if np.linalg.norm(np.asarray(row[field])-old[:2])+row[radius] > old[2]+1e-12:
                raise ValueError("observation_disk_left_previous_window")
    verify(bound["source"])
    verify(bound["loaded_safe_v22_identity"])
    if (len(index["local_outputs"]) != 3 or sealed["accepted_pairs"] != 0
            or sealed["geometry_writes"] != 0 or list(PRIVATE.rglob("*.blend"))):
        raise ValueError("wrong_artifact_scope")
    prelaunch = read(PRIVATE / "render/PRELAUNCH_FAILURE.json")
    reasons = read(verify(sealed["costs"]["render"]["recovery_record"]))
    costs = dict(cycle_id=CYCLE, independent_connectivity_replay_wall_s=timed-parsed,
        replay_packet_load_wall_s=parsed-start, replay_group_identity_checks_wall_s=validation,
        first_connectivity_not_separately_instrumented=True, independent_replay_same_native_groups=True,
        prelaunch_recovery_shell_wall_s=prelaunch["observed_shell_wall_s"],
        prelaunch_Blender_processes=prelaunch["actual_Blender_launches"],
        initial_process_frames=reasons["first_process_rendered_frames"],
        recovery_process_frames=reasons["recovery_rendered_frames"],
        exact_initial_per_frame_timing_available=False,
        technical_note="First process produced its four frames before receipt failure. Re-verification did not render.")
    ref = fresh(PRIVATE / "COST_AUDIT.json", costs)
    index["cost_audit_sha256"] = ref["sha256"]
    p = HERE / "INDEX.pending.json"
    fresh(p,index)
    p.replace(index_path)
    print("020 release hashes, native component replay, uncertainty disks and no-write scope verified.")


if __name__ == "__main__":
    check_release()
