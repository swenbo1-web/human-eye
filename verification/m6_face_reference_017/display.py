"""Render the post-freeze full-face reference and produce the anonymous presentation."""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime import (CYCLE, HERE, NINE, PRIVATE, SHARED, arrays, artifact, finish_images, fresh,
                     measure, np, read, require, run_blender)
from study import ASSIGNMENT, CANDIDATES, PLAN, REGISTERED_NORMAL, archive_index, check_plan, verify_old
from presentation import build_presentation


def full_frame(initial, output, spec):
    receipt, action = run_blender("render", initial, output / "job",
        dict(output_dir=str(output / "raw"), views=[spec]))
    if receipt["current_blend"] != initial or receipt["scene_changes_saved"]:
        raise ValueError("display_workpiece_or_native_read_only_protocol_changed")
    rows, _ = finish_images(receipt["views"], [dict(role=spec["name"])], output / "neutral")
    return rows[0], action


def guide_box(packet, frame, padding):
    points = packet["vertices_world"][np.isin(packet["source_ids"], packet["F_source_ids"])]
    camera = frame["camera"]
    coords = points @ np.asarray(camera["world_to_image_affine_2_by_3"]).T + camera["world_to_image_offset"]
    w, h = camera["specification"]["resolution"]
    left, top = np.clip(np.floor(coords.min(axis=0)) - padding, 0, [w - 1, h - 1]).astype(int)
    right, bottom = np.clip(np.ceil(coords.max(axis=0)) + padding, [left + 1, top + 1], [w, h]).astype(int)
    return [int(x) for x in (left, top, right, bottom)]


def assemble():
    plan = read(PLAN)
    check_plan(plan)
    assignment = read(ASSIGNMENT)
    candidates = read(CANDIDATES)
    if (not candidates["complete"] or candidates["assignment_sha256"] != plan["assignment_sha256"]
            or candidates["registered_plan"] != artifact(PLAN)):
        raise ValueError("cannot_open_display_reference_before_two_candidate_seals")
    ends = {method: read(require(record["endpoint"])) for method, record in candidates["candidate_records"].items()}
    for record in ends.values():
        if record["status"] != "saved_reopened_and_rendered":
            raise ValueError("both_native_endpoints_required_before_display_reference")
        for name in ("model", "readback", "scene"):
            require(record[name])
        for image in record["images"]:
            require(image["image"])
    shared = read(SHARED / "INPUT.json")
    output = PRIVATE / "shared_display"
    timings = {}
    with measure(timings, "shared_full_face_reference_and_before"):
        start = time.perf_counter()
        source = NINE / REGISTERED_NORMAL
        archived = archive_index(NINE)[REGISTERED_NORMAL]
        verify_old(NINE, REGISTERED_NORMAL, archived)
        if archived["sha256"] != "d584532514c847fcad7dbaa56254f9544bbaa683c0a10a6480cad83bde014f43":
            raise ValueError("wrong_preexisting_same_pose_reference")
        spec = shared["views"][-1]
        reference, r_step = full_frame(artifact(source), output / "reference", spec)
        before, b_step = full_frame(shared["initial"], output / "before", spec)
        common_rows = [reference, before] + [end["images"][-1] for end in ends.values()]
        if not all(row["camera"] == reference["camera"] for row in common_rows):
            raise ValueError("full_face_camera_differed_between_columns")
        shared_ready = time.perf_counter()
    with measure(timings, "anonymous_panels_guide_and_model_copies"):
        packet = arrays(require(shared["public_packet"]))
        box = guide_box(packet, before, plan["guide"]["padding_pixels"])
        descriptor = dict(cycle_id=CYCLE, full_face_role="face_front", fitting_roles=["view1", "view2"],
            panels=dict(reference=shared["reference"] + [reference], before=shared["before"] + [before],
                        **{index: ends[method]["images"] for index, method in assignment["numbers"].items()}),
            crops=shared["crop"], guide=dict(bbox=box), local_scale=plan["crop"]["scale"],
            models={index: ends[method]["model"] for index, method in assignment["numbers"].items()},
            output_dir=str(PRIVATE / "review"))
        fresh(output / "PRESENTATION_INPUT.json", descriptor)
        receipt = build_presentation(descriptor)
    fresh(output / "DISPLAY.json", dict(status="anonymous_artifacts_written", candidate_seal=artifact(CANDIDATES),
        source_009=archived, runtime_controller=artifact(Path(__file__)), shared_full_face_launches=2,
        shared_full_face_frames=2, shared_counter_elapsed_s=shared_ready-start,
        masked_guide_only_on_separate_picture=True, native_render_actions=[r_step, b_step],
        presentation=receipt, timings=timings, crop=shared["crop"], guide_bbox=box))
    print(json.dumps(dict(status="anonymous_artifacts_written")))


if __name__ == "__main__":
    assemble()
