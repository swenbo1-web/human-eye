"""Run and verify the owned Blender steps for the single 012 repair pair."""

import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from background import run_job
from common import identity


OBJECT_NAME = "surface"


def artifact(path: Path) -> dict:
    """Return the absolute, verified-bytes identity used in phase records."""
    resolved = Path(path).resolve(strict=True)
    return dict(identity(resolved), path=str(resolved))


def _new_output(directory: Path, name: str) -> Path:
    directory = Path(directory).resolve()
    path = directory / name
    if not directory.is_relative_to(HERE) or not path.resolve().is_relative_to(HERE):
        raise ValueError("output_must_belong_to_012")
    if path.exists() or path.is_symlink():
        raise FileExistsError("012_output_exists_inspect_prior_attempt_" + str(path))
    return path


def _confirm_file(record: dict, path: Path) -> dict:
    actual = artifact(path)
    if record != actual:
        raise ValueError("worker_artifact_identity_mismatch_" + str(path))
    return actual


def _run(script: str, job: dict, tag: str) -> tuple[dict, dict]:
    if not isinstance(tag, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", tag):
        raise ValueError("invalid_012_job_tag")
    result = run_job(script, job, tag)
    folder = HERE / "private" / "jobs" / tag
    monitor = HERE / "private" / "processes" / ("b_" + tag + ".json")
    process = result["process"]
    receipt_path = folder / "receipt.json"
    receipt = result["receipt"]
    if (Path(result["receipt_path"]).resolve() != receipt_path
            or json.loads(receipt_path.read_bytes()) != receipt
            or process["status"] != "completed" or process["returncode"] != 0
            or json.loads(monitor.read_bytes()) != process):
        raise ValueError("unconfirmed_012_worker_completion_" + tag)
    if result["script"] != identity(HERE / script) or result["job"] != identity(folder / "job.json"):
        raise ValueError("012_job_or_worker_identity_changed_" + tag)
    _confirm_file(receipt["execution"]["script"], HERE / script)
    _confirm_file(receipt["execution"]["shared_helper"], HERE / "blender_common.py")
    worker_copy = artifact(folder / script)
    if worker_copy["sha256"] != result["script"]["sha256"]:
        raise ValueError("archived_worker_differs_from_executed_worker_" + tag)
    evidence = dict(receipt=artifact(receipt_path), run=artifact(folder / "run.json"),
                    job=artifact(folder / "job.json"), worker=worker_copy,
                    monitor=artifact(monitor), process=process, wall_s=result["wall_s"])
    return receipt, evidence


def build(seed: Path, original: Path, directory: Path, tag: str) -> dict:
    """Create an owned neutral Blender scene from a triangle seed."""
    output = _new_output(directory, "model.blend")
    packet = artifact(seed)
    source = artifact(original)
    receipt, evidence = _run("blender_build.py", dict(
        operation="create_baseline", object_name=OBJECT_NAME, base_npz=packet["path"],
        source_original=source["path"], output_blend=str(output)), tag)
    if (receipt["status"] != "saved" or receipt["operation"] != "create_baseline"
            or receipt["object_name"] != OBJECT_NAME or receipt["input_packet"] != packet
            or receipt["original_source"] != source or artifact(seed) != packet
            or artifact(original) != source):
        raise ValueError("012_initial_scene_build_binding_mismatch")
    return dict(evidence, blend=_confirm_file(receipt["output_blend"], output))


def read_blend(blend: Path, directory: Path, tag: str) -> dict:
    """Export mesh and scene from a fresh independent load of a saved file."""
    readback = _new_output(directory, "readback.npz")
    scene = _new_output(directory, "scene.json")
    source = artifact(blend)
    receipt, evidence = _run("blender_read.py", dict(
        current_blend=source["path"], object_name=OBJECT_NAME, expected_input_sha256=source["sha256"],
        readback_npz=str(readback), scene_signature_json=str(scene)), tag)
    if (receipt["status"] != "read_actual_saved_blend" or receipt["object_name"] != OBJECT_NAME
            or receipt["input_blend"] != source or receipt["input_unchanged"] is not True
            or receipt["writer_arrays_or_receipts_read"] is not False or artifact(blend) != source):
        raise ValueError("012_independent_saved_readback_binding_mismatch")
    return dict(evidence, blend=source, readback=_confirm_file(receipt["readback_npz"], readback),
                scene=_confirm_file(receipt["scene_signature_json"], scene))


def edit(blend: Path, payload: Path, allowed: Path, directory: Path, tag: str) -> dict:
    """Save one new file from a frozen input mesh and a sparse world-space payload."""
    output = _new_output(directory, "model.blend")
    source = artifact(blend)
    edit_payload = artifact(payload)
    allowed_ids = artifact(allowed)
    receipt, evidence = _run("blender_edit.py", dict(
        operation="edit", operation_id=tag, current_blend=source["path"], source_original=source["path"],
        expected_input_sha256=source["sha256"], object_name=OBJECT_NAME, output_blend=str(output),
        edit_payload=edit_payload["path"], allowed_ids_path=allowed_ids["path"]), tag)
    if (receipt["status"] != "saved" or receipt["operation"] != "sparse_edit_and_save"
            or receipt["operation_id"] != tag or receipt["input_blend"] != source
            or receipt["original_source_before"] != source or receipt["original_source_after"] != source
            or receipt["submitted_payload"] != edit_payload or artifact(blend) != source
            or artifact(payload) != edit_payload or artifact(allowed) != allowed_ids
            or receipt["native_outside_submitted_bitwise"] is not True
            or receipt["native_topology_preserved"] is not True
            or receipt["clamping_or_direction_substitution"] is not False
            or receipt["independent_readback_required"] is not True):
        raise ValueError("012_sparse_edit_receipt_binding_mismatch")
    return dict(evidence, blend=_confirm_file(receipt["output_blend"], output), input_blend=source,
                payload=edit_payload, allowed_ids=allowed_ids)


def render(blend: Path, views: list, directory: Path, tag: str) -> dict:
    """Render the two fixed camera frames directly from the saved Blender file."""
    frames = json.loads(json.dumps(views, allow_nan=False))
    if not isinstance(frames, list) or len(frames) != 2:
        raise ValueError("012_requires_two_frozen_views")
    names = [row["name"] for row in frames]
    if len(set(names)) != 2 or any(
            not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name)
            for name in names):
        raise ValueError("012_view_names_must_be_distinct_safe_names")
    output = _new_output(directory, "images")
    source = artifact(blend)
    receipt, evidence = _run("blender_render.py", dict(
        current_blend=source["path"], source_original=source["path"], object_name=OBJECT_NAME,
        output_dir=str(output), views=frames), tag)
    if (receipt["status"] != "rendered_actual_saved_full_character" or receipt["current_blend"] != source
            or receipt["source_original"] != source or receipt["scene_changes_saved"] is not False
            or receipt["geometry_scale"] != 1.0 or receipt["displacement_scale"] != 1.0
            or [row["specification"] for row in receipt["views"]] != frames or artifact(blend) != source):
        raise ValueError("012_saved_render_or_frozen_camera_binding_mismatch")
    delivered = [dict(row, name=name, image=_confirm_file(row["image"], output / (name + ".png")))
                 for name, row in zip(names, receipt["views"], strict=True)]
    hashes = {key: receipt[key] for key in ("vertices_world_sha256", "native_coordinates_sha256",
                                           "actual_loop_triangles_sha256")}
    return dict(evidence, blend=source, views=delivered, geometry_hashes=hashes)
