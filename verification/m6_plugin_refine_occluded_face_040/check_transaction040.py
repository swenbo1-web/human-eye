"""Inject only endpoint outcomes to exercise the production ordinary preview transaction."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.modules.setdefault("bpy", ModuleType("bpy"))
mathutils = sys.modules.setdefault("mathutils", ModuleType("mathutils"))
mathutils.Vector = mathutils.Matrix = tuple

from human_eye_plugin import local_refine_native as native


class KeyCoordinates:
    def __init__(self, points):
        self.points = points.copy()

    def __len__(self):
        return len(self.points)

    def foreach_get(self, member, flat):
        assert member == "co"
        flat[:] = self.points.ravel()

    def foreach_set(self, member, flat):
        assert member == "co"
        self.points[:] = flat.reshape(-1, 3)


class Object:
    name = name_full = "Skin"

    def __init__(self, points):
        self.points = points
        self.active_shape_key_index = 0
        self.data = SimpleNamespace(shape_keys=None)
        self.writes = 0

    def shape_key_add(self, *, name, from_mix):
        assert from_mix is False
        if self.data.shape_keys is None:
            self.data.shape_keys = SimpleNamespace(key_blocks=[])
        block = SimpleNamespace(name=name, data=KeyCoordinates(self.points),
                                value=0., mute=False, vertex_group="", slider_min=0., slider_max=1.)
        self.data.shape_keys.key_blocks.append(block)
        block.relative_key = self.data.shape_keys.key_blocks[0]
        return block

    def shape_key_remove(self, key):
        self.data.shape_keys.key_blocks.remove(key)
        if not self.data.shape_keys.key_blocks:
            self.data.shape_keys = None


def mesh(obj):
    positions = obj.points if obj.data.shape_keys is None else obj.data.shape_keys.key_blocks[-1].data.points
    faces = np.array([[0, 1, 2]], dtype=np.int32)
    return native.Mesh(positions.copy(), obj.points.copy(), faces, faces.copy(), np.zeros(1, np.int32),
                       np.array([[0., 0., 1.]]*3, dtype=np.float32), None, np.eye(4))


def capture(obj):
    live = mesh(obj)
    return {"meshes": {("object", obj.name): {
        "points": live.points.astype(np.float64), "triangles": live.faces, "loops": live.loops,
        "polygons": live.polygons, "matrix": live.matrix,
    }}, "wall_ns": 0}


def state():
    obj = Object(np.array([[0, 0, 0], [.004, 0, 0], [0, .004, 0]], dtype=np.float32))
    original = mesh(obj)
    scope = {"session": "test", "ref": "scope", "goal": "lift_dent", "active": None,
             "key": None, "basis_owned": False, "active_index_before": 0, "dirty": False,
             "obj_name": obj.name, "original": original, "before_contact": capture(obj),
             "radius": .007, "metres": 1., "direction": np.array([0., 0., 1.]),
             "weights": np.array([1., 0., 0.]), "edges": np.array([[0, 1], [0, 2]]),
             "lengths": np.array([.004, .004]), "review": None}
    spec = {"deadline_ns": perf_counter_ns() + 30_000_000_000,
            "scope_ref": "scope", "edit": "lift_dent", "strength": "subtle",
            "trial_limits": {"strengths": ["subtle", "light"], "attempts": 3},
            "registration": {"source_triangle": 0, "frame": [0, 0.],
                             "visibility_ray": {"origin_world": [0, 0, 1],
                                                "direction_world": [0, 0, -1],
                                                "max_distance_world": 2.}},
            }
    return obj, scope, spec


def coordinates_identity(obj):
    blocks = [] if obj.data.shape_keys is None else obj.data.shape_keys.key_blocks
    return [{"name": key.name, "weight": key.value, "relative_to": key.relative_key.name,
             "digest": sha256(key.data.points.tobytes()).hexdigest()} for key in blocks]


def an_attempt(obj, scope, spec, answers):
    endpoint_calls, captures = [], []

    def proof(snapshot, subject, moving, **kw):
        assert subject == ("object", obj.name) and moving.tolist() == [True, False, False]
        assert kw["origin"] == [0, 0, 1] and np.array_equal(kw["direction"], (0, 0, -1))
        kw["guard"]()
        endpoint_calls.append(snapshot["meshes"][subject]["points"].tolist())
        return {"status": answers[len(endpoint_calls)-1], "reason": "injected_test_only"}

    def read_capture():
        captures.append(True)
        return capture(obj)

    def checked_context(s, target, request, **kwargs):
        if kwargs.get("check_deadline", True):
            native.guard_deadline(request)
        read = mesh(target)
        expected = s["original"].geometry() if s["active"] is None else s["evaluated"]
        assert read.geometry() == expected
        assert not s["dirty"] and target.active_shape_key_index == s["active_index_before"]
        if s["key"] is not None:
            assert s["key"] == target.data.shape_keys.key_blocks[-1]
            assert s["key"].value == 1.
            assert native.arrays_digest(s["key"].data.points) == s["write_digest"]
        return read

    def write(target_scope, target, action):
        assert target_scope is scope
        target.writes += 1
        action()

    with ExitStack() as stack:
        for patcher in (patch.object(native.occlusion, "check", proof), patch.object(native, "mesh_read", mesh),
                        patch.object(native, "mutation_update", write),
                        patch.object(native, "verify_unchanged_context", checked_context),
                        patch.object(native, "capture_contact", read_capture)):
            stack.enter_context(patcher)
        result = native.preview(spec, scope, obj)
    return result, endpoint_calls, len(captures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    obj, scope, spec = state()
    result, poses, captures = an_attempt(obj, scope, spec, ("occluded",))
    assert result["status"] == "no_repair" and not result["transiently_written"]
    assert obj.writes == captures == 0 and not coordinates_identity(obj)
    output = {"pre_write_occlusion": {"receipt": result, "setter_calls": obj.writes,
                                      "capture_calls": captures, "endpoint_points": poses}}
    obj, scope, spec = state()
    result, poses, captures = an_attempt(obj, scope, spec, ("clear", "occluded"))
    assert result["transiently_written"] and result["selected_draft_restored_exactly"]
    assert result["status"] == "no_repair" and scope["active"] is None
    assert obj.writes == 2 and captures == 1 and not coordinates_identity(obj)
    assert mesh(obj).geometry() == scope["original"].geometry() and obj.active_shape_key_index == 0
    output["post_write_unselected_rollback"] = {"receipt": result, "setter_calls": obj.writes,
                                                "capture_calls": captures, "endpoint_points": poses}
    obj, scope, spec = state()
    accepted, _, _ = an_attempt(obj, scope, spec, ("clear", "clear"))
    assert accepted["status"] == "previewed"
    scope["review"] = ("prior review", scope["active"], {"status":"pass"})
    prior = {"native": coordinates_identity(obj), "preview_ref": scope["active"],
             "review": scope["review"], "proof": scope["deformation_visibility"],
             "geometry": mesh(obj).geometry(), "key_pointer": scope["key"]}
    obj.writes = 0
    result, poses, captures = an_attempt(obj, scope, {**spec,"strength":"light"}, ("clear", "unknown"))
    assert result["status"] == "no_repair" and result["transiently_written"]
    assert result["existing_preview_ref"] == prior["preview_ref"] == scope["active"]
    assert scope["key"] is prior["key_pointer"] and scope["review"] == prior["review"]
    assert scope["deformation_visibility"] == prior["proof"]
    assert coordinates_identity(obj) == prior["native"] and mesh(obj).geometry() == prior["geometry"]
    assert obj.writes == 2 and captures == 1 and not scope["dirty"] and obj.active_shape_key_index == 0
    assert scope["bounded_trial_attempts"] == 2
    output["post_write_selected_rollback"] = {"receipt": result, "setter_calls": obj.writes,
                                              "capture_calls": captures, "endpoint_points": poses,
                                              "unchanged_key_coordinates_and_weights": prior["native"],
                                              "review_and_visibility_proof_still_bound": True}
    packet = {"status":"pass", "scope":"injected endpoint outcomes and simulated native key storage; production transaction, no Blender",
              "checks": output}
    if args.out:
        with args.out.open("x", encoding="utf8") as handle:
            json.dump(packet, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    print(len(output), "native transaction branches exercised")


if __name__ == "__main__":
    main()
