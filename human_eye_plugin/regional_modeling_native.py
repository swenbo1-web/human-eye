"""Validate current scene custody around one bounded native diagnosis."""

from time import perf_counter_ns

import bpy
import numpy as np


def _identity(scene, obj, native):
    base = obj.data
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    frame = native.frame_identity(scene)
    base_digest = native.arrays_digest(native.coordinates(base.vertices, "co", 3, np.float32),
                                       native.coordinates(base.loops, "vertex_index", 1, np.int32),
                                       native.coordinates(base.polygons, "material_index", 1, np.int32))
    evaluated_digest = native.arrays_digest(native.coordinates(evaluated.data.vertices, "co", 3, np.float32),
                                            np.asarray(evaluated.matrix_world, dtype=np.float64))
    return {"object": obj.name, "object_uid": str(obj.session_uid), "mesh_uid": str(base.session_uid),
            "frame": list(frame), "vertices": len(base.vertices), "polygons": len(base.polygons),
            "base_geometry_sha256": base_digest, "evaluated_geometry_sha256": evaluated_digest,
            "key_state_sha256": native.fingerprint(native.key_state(obj))}


def dispatch(spec):
    from . import local_refine_native as native

    start = perf_counter_ns()
    native.guard_deadline(spec)
    original, _ = native.isolated_file(spec)
    expected = spec["expected_input_sha256"]
    native.require(native.file_hash(original) == expected, "regional_modeling_input_file_changed")
    case = spec["case"]
    obj = bpy.context.scene.objects.get(case["object_name"])
    native.require(obj is not None and obj.type == "MESH" and obj.mode == "OBJECT",
                   "regional_modeling_configured_mesh_missing")
    before = _identity(bpy.context.scene, obj, native)
    if case["kind"] == "face":
        from .regional_face065 import diagnose
    elif case["kind"] == "face_observation":
        from .regional_face_observation import diagnose
    elif case["kind"] == "sock":
        from .regional_sock065 import diagnose
    elif case["kind"] == "fold":
        from .regional_fold065 import diagnose
    else:
        raise ValueError("regional_modeling_invalid_native_case")
    try:
        result = diagnose(spec)
    finally:
        native.require(_identity(bpy.context.scene, obj, native) == before,
                       "regional_modeling_read_did_not_restore_current_state")
    native.require(native.file_hash(original) == expected, "regional_modeling_input_file_changed")
    native.guard_deadline(spec)
    return {**result, "case_id": spec["case_id"], "native_binding": {**before, "input_sha256": expected},
            "read_only": True, "writes": 0, "native_wall_ns": perf_counter_ns() - start}
