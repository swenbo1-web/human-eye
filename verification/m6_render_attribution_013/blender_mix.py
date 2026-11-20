"""Save an owned splice of frozen native coordinates without a world-space conversion."""

import argparse
import json
from pathlib import Path
import sys
import time

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from blender_common import (
    array_hash, assert_loaded, execution_metadata, file_identity, get_target,
    mesh_arrays, output_path, scene_signature, write_json,
)


TOPOLOGY = ("source_ids", "poly_offsets", "poly_vertices", "faces", "triangle_polygon_ids")
SCENE_FIELDS = ("signature_sha256", "other_objects_sha256", "target_materials_sha256",
                "scene_structure_sha256", "target_topology_sha256")


def mix(job):
    assert_loaded(job)
    source = file_identity(job["current_blend"])
    if source["sha256"] != job["expected_input_sha256"]:
        raise ValueError("013_base_blend_sha256_mismatch")
    packet = file_identity(job["expected_native_npz"])
    output = output_path(job["output_blend"], require_new=True)
    if output.suffix.lower() != ".blend":
        raise ValueError("013_owned_output_must_be_a_blend_file")

    target = get_target(job)
    if target.data.attributes.get("m6_source_id") is None:
        raise ValueError("013_base_mesh_requires_native_source_ids")
    before = mesh_arrays(target)
    before_scene = scene_signature(target)
    with np.load(packet["path"], allow_pickle=False) as expected:
        ids = expected["source_ids"]
        coordinates = expected["vertices_local"]
    if (ids.ndim != 1 or not len(ids) or not np.issubdtype(ids.dtype, np.integer)
            or not np.array_equal(ids, before["source_ids"])):
        raise ValueError("013_packet_ids_do_not_match_base_native_order")
    if (coordinates.dtype != np.float32 or coordinates.shape != (len(ids), 3)
            or not np.isfinite(coordinates).all()):
        raise ValueError("013_packet_requires_finite_native_float32_coordinates")

    target.data.vertices.foreach_set("co", np.ascontiguousarray(coordinates).reshape(-1))
    target.data.update()
    bpy.context.view_layer.update()
    after = mesh_arrays(target)
    after_scene = scene_signature(target)
    if after["vertices_local"].tobytes() != coordinates.tobytes():
        raise ValueError("013_native_coordinates_changed_during_assignment")
    for key in (*TOPOLOGY, "matrix_world"):
        if array_hash(before[key]) != array_hash(after[key]):
            raise ValueError("013_native_topology_or_matrix_changed_" + key)
    if any(before_scene[key] != after_scene[key] for key in SCENE_FIELDS):
        raise ValueError("013_scene_or_material_signature_changed")

    changed = np.any(before["vertices_local"].view(np.uint32) != coordinates.view(np.uint32), axis=1)
    bpy.context.preferences.filepaths.save_version = 0
    saved = bpy.ops.wm.save_as_mainfile(filepath=str(output), check_existing=False, relative_remap=False)
    if "FINISHED" not in saved or Path(bpy.data.filepath).resolve() != output:
        raise RuntimeError("013_owned_blend_save_not_confirmed")
    if file_identity(source["path"]) != source or file_identity(packet["path"]) != packet:
        raise ValueError("013_source_blend_or_native_packet_changed")

    return dict(
        status="saved", operation="native_coordinate_splice",
        input_blend=source, expected_native_npz=packet, output_blend=file_identity(output),
        object_name=target.name, source_id_count=len(ids), native_vertex_assignments=len(ids),
        actual_changed_source_ids=ids[changed].tolist(), actual_changed_source_id_count=int(changed.sum()),
        expected_native_coordinates_sha256=array_hash(coordinates),
        assigned_native_coordinates_sha256=array_hash(after["vertices_local"]),
        input_native_coordinates_sha256=array_hash(before["vertices_local"]),
        topology_sha256={key: array_hash(after[key]) for key in TOPOLOGY},
        matrix_world_sha256=array_hash(after["matrix_world"]),
        scene_fingerprints={key: after_scene[key] for key in SCENE_FIELDS},
        source_blend_unchanged=True, packet_unchanged=True, topology_and_matrix_preserved=True,
        scene_and_materials_preserved=True, assignment="direct local float32 coordinates in source ID order",
        independent_readback_required=True,
    )


def main():
    started, cpu = time.perf_counter(), time.process_time()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", required=True, type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    job = json.loads(args.job.read_bytes())
    receipt = output_path(job["receipt_path"], require_new=True)
    if receipt.suffix.lower() != ".json":
        raise ValueError("013_receipt_must_be_a_json_file")
    result = mix(job)
    result["execution"] = execution_metadata(__file__, started, cpu)
    write_json(receipt, result)
    print(json.dumps(dict(status=result["status"], operation=result["operation"],
                          output_blend=result["output_blend"]["path"])), flush=True)


if __name__ == "__main__":
    main()
