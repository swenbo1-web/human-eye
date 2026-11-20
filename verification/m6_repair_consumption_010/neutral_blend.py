"""Resave an owned neutral copy and independently audit its actual reopen."""

import argparse
import json
from pathlib import Path
import runpy
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bpy

from blender_common import assert_loaded, execution_metadata, file_identity, get_target, output_path, scene_signature, write_json


FORBIDDEN_MARKERS = (
    b"horse_damage", b"horse_normal", b"face_damage", b"face_normal",
    b"horse_reference", b"face_reference", b"m6_render_transfer_009",
    b"scoring_input", b"evaluation_inputs", b"proposal_freeze",
)


def inspect_scene(job):
    target = get_target(job)
    assert_loaded(job)
    datablocks = {kind: len(getattr(bpy.data, kind))
                  for kind in ("libraries", "texts", "movieclips", "volumes", "cache_files", "images", "sounds")}
    paths = sorted(path.replace(chr(92), "/") for path in bpy.utils.blend_paths(absolute=False, packed=True, local=False))
    custom = {str(item.name): list(item.keys())
              for collection in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.scenes, bpy.data.worlds)
              for item in collection}
    metadata = dict(linked_or_external_blocks=datablocks, external_paths=paths,
        custom_properties=custom, render_filepaths=[scene.render.filepath.replace(chr(92), "/") for scene in bpy.data.scenes],
        object_names=sorted(obj.name for obj in bpy.data.objects),
        mesh_names=sorted(mesh.name for mesh in bpy.data.meshes), camera_names=sorted(x.name for x in bpy.data.cameras),
        linked_file_and_text_paths_checked=True)
    if any(datablocks.values()) or any(custom.values()) or metadata["object_names"] != ["surface"] or metadata["mesh_names"] != ["surface_data"] or metadata["camera_names"]:
        raise ValueError("unexpected_scene_dependency_or_named_block")
    if paths != [] and any(path not in ("//", "//render/") for path in paths):
        raise ValueError("unexpected_blend_external_path")
    return target, metadata


def resave(job, started, cpu):
    target, before_meta = inspect_scene(job)
    before = scene_signature(target)
    source = file_identity(job["current_blend"])
    out = output_path(job["output_blend"], require_new=True)
    for scene in bpy.data.scenes:
        scene.render.filepath = "//render/"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(out), check_existing=False, relative_remap=False, compress=False)
    after = scene_signature(target)
    if source != file_identity(job["current_blend"]) or after != before:
        raise ValueError("neutral_resave_changed_source_or_scene_fingerprint")
    write_json(job["receipt_path"], dict(status="saved_neutral", operation="resave_current",
        input_blend=source, output_blend=file_identity(out), original_metadata=before_meta,
        original_scene_signature=before["signature_sha256"], saved_scene_signature=after["signature_sha256"],
        execution=execution_metadata(__file__,started,cpu)))


def audit_read(job, started, cpu):
    _, metadata = inspect_scene(job)
    raw = Path(job["current_blend"]).read_bytes()
    if not raw.startswith(b"BLENDER"):
        raise ValueError("neutral_blend_must_be_uncompressed_for_metadata_scan")
    folded = raw.lower()
    forbidden = [value.decode("ascii") for value in FORBIDDEN_MARKERS if value in folded]
    if forbidden or metadata["render_filepaths"] != ["//render/"]:
        raise ValueError("neutral_reopen_contains_condition_or_path_metadata_"+str((forbidden, metadata["render_filepaths"])))
    # The inherited independent reader re-exports V0 and the scene from the actual loaded file.
    runpy.run_path(str(HERE/"blender_read.py"), run_name="__main__")
    write_json(job["neutral_audit_path"], dict(status="verified_actual_reopen",
        loaded_model=file_identity(job["current_blend"]), loaded_path_matches_requested_copy=True,
        raw_uncompressed_binary_scanned=True, condition_or_history_markers_found=forbidden,
        **metadata, execution=execution_metadata(__file__,started,cpu)))


def main():
    started, cpu = time.perf_counter(), time.process_time()
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True)
    job = json.loads(Path(parser.parse_args(sys.argv[sys.argv.index("--")+1:]).job).read_bytes())
    if job["mode"] == "resave":
        resave(job, started, cpu)
    elif job["mode"] == "audit_read":
        audit_read(job, started, cpu)
    else:
        raise ValueError("unknown_neutral_blend_worker_mode")


if __name__ == "__main__":
    main()
