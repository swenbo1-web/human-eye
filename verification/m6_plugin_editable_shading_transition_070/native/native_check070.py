"""Inspect actual Blender styling, follow-up edit, and stock operator states."""

import addon_utils
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np


ADDON = "human_eye_local_shading_control"
EXPRESSION = "Review · Distant expression"
GROUP = "Review · Distant displace"
DISPLACE = "Review · 1 mm displace"


def file_sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def put(path, data):
    with Path(path).open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")


def reset(obj):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    if obj.mode != "OBJECT":
        assert bpy.ops.object.mode_set(mode="OBJECT") == {"FINISHED"}


def same_arrays(before, after, fields):
    return all(np.array_equal(before[key], after[key]) for key in fields)


def side_only(helper, before, after, loops):
    outside = np.ones(len(before["raw"]), dtype=bool)
    outside[loops] = False
    changes = np.any(before["normals"][outside] != after["normals"][outside], axis=1)
    raw = np.any(before["raw"][outside] != after["raw"][outside], axis=1)
    assert before["static_sha256"] == after["static_sha256"]
    assert same_arrays(before, after, ("points", "loops", "triangles", "triangle_loops", "polygon_map"))
    assert not changes.any() and not raw.any()
    assert np.array_equal(before["base_raw"][outside], after["base_raw"][outside])
    return {"coordinate_topology_weights_uv_edges_and_material_exact": True,
            "outside_corners": int(outside.sum()), "encoded_outside_changes": int(raw.sum()),
            "evaluated_outside_changes": int(changes.sum()),
            "effective_inside_changes": int(np.any(before["normals"][loops] != after["normals"][loops], axis=1).sum())}


def control(enable, expected="FINISHED"):
    result = bpy.ops.object.human_eye_local_shading(enable=enable)
    assert result == {expected}, (result, expected)


def as_fields(signature):
    return {name: signature[name] for name in ("state_sha256", "static_sha256", "shape_key_sha256")}


def author_edits(obj, helper, vertex, outside_row):
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    key = obj.shape_key_add(name=EXPRESSION, from_mix=False)
    assert key.name == EXPRESSION
    key.relative_key = obj.data.shape_keys.reference_key
    scene = bpy.context.scene
    matrix = np.asarray(obj.matrix_world, dtype=float)[:3,:3]
    local = np.linalg.solve(matrix, [.001 / scene.unit_settings.scale_length, 0., 0.])
    key.data[vertex].co = np.array(key.relative_key.data[vertex].co) + local
    key.value = 0.
    group = obj.vertex_groups.new(name=GROUP)
    group.add([vertex],1.0,"REPLACE")
    displace = obj.modifiers.new(DISPLACE, "DISPLACE")
    displace.vertex_group, displace.direction, displace.strength, displace.mid_level = group.name, "X", .001, 0.
    displace.show_viewport = displace.show_render = False
    obj.modifiers.move(len(obj.modifiers) - 1, 0)
    raw = helper._raw(obj.data)
    chosen = raw[outside_row].astype(int)
    chosen[0] += -11 if chosen[0] > 32756 else 11
    helper._set_rows(obj.data, [outside_row], [chosen])
    return key, displace, tuple(map(int, chosen))


def edit_state(obj, helper, key, displace, key_on, displace_on):
    key.value = float(key_on)
    displace.show_viewport = displace.show_render = displace_on
    obj.data.update()
    return helper.snapshot(obj, allow_deform=True)


def motions(obj, states, index):
    transform = np.asarray(obj.matrix_world, dtype=float)[:3,:3]
    scale = bpy.context.scene.unit_settings.scale_length * 1000
    out = {}
    for label in ("expression", "displace", "combined"):
        delta = (states[label]["points"] - states["plain"]["points"]).astype(float) @ transform.T * scale
        changed = np.any(delta != 0, axis=1)
        out[label] = {"world_mm": float(np.linalg.norm(delta[index])), "actual_moved_points": int(changed.sum())}
    assert abs(out["expression"]["world_mm"] - 1.) < .002 and abs(out["displace"]["world_mm"] - 1.) < .002
    assert out["expression"]["actual_moved_points"] == out["displace"]["actual_moved_points"] == 1
    return out


def all_states(obj, helper, key, displace):
    return {label: edit_state(obj, helper, key, displace, first, second)
            for label,first,second in (("plain",False,False),("expression",True,False),
                                       ("displace",False,True),("combined",True,True))}


def conflicting_cases(obj, helper, plan):
    original = helper.snapshot(obj, allow_deform=True)
    row = plan["loops"][0]
    authored = original["base_raw"][row]
    newer = authored.astype(int)
    newer[1] += -3 if newer[1] > 32764 else 3
    helper._set_rows(obj.data, [row], [newer])
    changed = helper.signature(obj)
    control(False, "CANCELLED")
    assert helper.signature(obj) == changed
    helper._set_rows(obj.data, [row], [authored])
    same = helper.signature(obj)
    assert as_fields(same) == as_fields(original)
    alias = bpy.data.objects.new("Review · same mesh", obj.data)
    bpy.context.scene.collection.objects.link(alias)
    shared_refused = False
    try:
        control(False, "CANCELLED")
        assert obj.data == alias.data and np.array_equal(helper._raw(alias.data), original["base_raw"])
        shared_refused = True
    finally:
        bpy.data.objects.remove(alias, do_unlink=True)
    assert helper.signature(obj) == same
    # A true mesh topology change is destructive to this disposable readback only.
    vertices = len(obj.data.vertices)
    obj.data.vertices.add(1)
    assert len(obj.data.vertices) == vertices+1
    altered = helper._raw(obj.data)
    control(False, "CANCELLED")
    assert np.array_equal(helper._raw(obj.data), altered) and len(obj.data.vertices) == vertices+1
    return {"new_owned_corner_preserved": True, "linked_alias_preserved": shared_refused,
            "changed_native_topology_preserved": True, "topology_control_native_vertices": vertices+1}


def run(job):
    cwd = Path(job["directory"])
    subject = bpy.context.scene.objects[job["subject"]]
    reset(subject)
    if job["mode"] == "inspect":
        spec = spec_from_file_location("read_only_shading_arrays", job["readonly_source"])
        helper = module_from_spec(spec)
        spec.loader.exec_module(helper)
    else:
        enabled = addon_utils.enable(ADDON, default_set=False)
        assert enabled is not None
        helper = enabled.shading
    configuration = job["registration"]
    vertex = job["next_edit_vertex"]
    loops = job["patch"]["permission"]["loops"]
    mode = job["mode"]
    start_path = Path(bpy.data.filepath).resolve(strict=True)
    assert file_sha(start_path) == job["input_sha256"]
    if mode == "prepare":
        directions = {row["loop"]: row["normal"] for row in job["patch"]["reference"]["directions"]}
        hard = set().union(*configuration["hard_regions"].values())
        baseline = helper.snapshot(subject)
        planned = helper.plan(subject, job["patch"]["triangle"], directions, configuration["transition_vertices"], hard,
                              [job["patch"]["material_slot"]], allowed_loops=loops, baseline=baseline, dose=job["dose"])
        assert planned["loops"] == loops
        layer = helper.install(subject, planned)
        assert not subject.modifiers
        applied = helper.verify(subject, baseline, planned)
        control(False)
        assert helper.verify(subject, baseline, planned, active=False)["status"] == "unchanged"
        control(True)
        assert helper.verify(subject, baseline, planned) == applied
        helper.remove(subject, layer)
        helper.install(subject, planned)
        assert helper.verify(subject, baseline, planned) == applied
        dst = cwd/"native_first.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(dst), relative_remap=False)
        data = {"plan": planned, "applied": applied, "path": str(dst), "persisted_sha256": file_sha(dst)}
    elif mode in ("author", "direct_control"):
        assert helper.is_stroke(subject) == (mode == "author")
        if mode == "author":
            assert not subject.modifiers and helper.stroke_info(subject)["enabled"] is True
            control(False)
            print("070 reopened first file, switched off", flush=True)
        raw = helper.snapshot(subject, allow_deform=True)
        outside_row = int(np.flatnonzero(raw["loops"] == vertex)[0])
        assert outside_row not in loops
        key, displacement, new_value = author_edits(subject, helper, vertex, outside_row)
        off = all_states(subject, helper, key, displacement)
        print("070 actual independent shape and Displace off states captured", flush=True)
        data = {"authored_distant_corner": outside_row, "authored_raw": new_value,
                "comparison": {label: as_fields(state) for label,state in off.items()},
                "motion_off": motions(subject, off, vertex)}
        if mode == "author":
            control(True)
            on = all_states(subject, helper, key, displacement)
            print("070 actual independent shape and Displace on states captured", flush=True)
            assert data["motion_off"] == motions(subject, on, vertex)
            data["motion_on"] = motions(subject, on, vertex)
            data["actual_preservation"] = {label: side_only(helper, off[label], on[label], loops) for label in off}
            control(False)
            assert as_fields(helper.signature(subject)) == as_fields(off["combined"])
            control(True)
            assert as_fields(helper.signature(subject)) == as_fields(on["combined"])
            dst = cwd/"continued_edit.blend"
            bpy.ops.wm.save_as_mainfile(filepath=str(dst), relative_remap=False)
            data.update(path=str(dst), persisted_sha256=file_sha(dst), roundtrip_exact=True,
                        selected=as_fields(on["combined"]), shape_key_storage=helper._shape_state(subject.data),
                        original_modifier_stack=[(m.name, m.type) for m in subject.modifiers])
    elif mode == "conflicts":
        assert helper.is_stroke(subject)
        data = conflicting_cases(subject, helper, {"loops": loops})
    elif mode == "inspect":
        loaded, _ = addon_utils.check(ADDON)
        assert not loaded and not hasattr(bpy.types, "DATA_PT_human_eye_local_shading")
        expected = json.loads(Path(job["authored"]).read_bytes())
        actual = as_fields(helper.signature(subject))
        assert actual == expected["selected"]
        keys = subject.data.shape_keys
        assert keys.key_blocks[EXPRESSION].value == 1.
        assert subject.modifiers[DISPLACE].show_viewport and subject.modifiers[DISPLACE].show_render
        data = {"native_fixed_effect_without_addon": True, "active_native_expression_and_displace": True,
                "file_start_automated_scripts_disabled": True, "persisted_selected": actual, "frame": bpy.context.scene.frame_current}
    elif mode in ("verify", "gui"):
        assert helper.is_stroke(subject) and helper.stroke_info(subject)["enabled"] is True
        expected = json.loads(Path(job["authored"]).read_bytes())
        base = json.loads(Path(job["comparison"]).read_bytes())
        key = subject.data.shape_keys.key_blocks[EXPRESSION]
        displace = subject.modifiers[DISPLACE]
        assert key.value == 1 and displace.show_viewport and displace.show_render
        assert as_fields(helper.signature(subject)) == expected["selected"]
        assert json.dumps(helper._shape_state(subject.data)) == json.dumps(expected["shape_key_storage"])
        assert [list(row) for row in [(m.name,m.type) for m in subject.modifiers]] == expected["original_modifier_stack"]
        direct = helper.snapshot(subject, allow_deform=True)
        control(False)
        off = all_states(subject, helper, key, displace)
        assert {label: as_fields(state) for label,state in off.items()} == base["comparison"] == expected["comparison"]
        control(True)
        on = all_states(subject, helper, key, displace)
        assert as_fields(helper.signature(subject)) == expected["selected"]
        assert as_fields(direct) == expected["selected"] and motions(subject, on, vertex) == motions(subject, off, vertex)
        assert np.array_equal(on["combined"]["base_raw"][expected["authored_distant_corner"]], expected["authored_raw"])
        data = {"cold_second_save_before_switch_matches_expected": True,
                "scriptless_editable_modifiers": len(subject.modifiers) == 1,
                "exact_same_edit_direct_controls": True, "motion_on_and_off": motions(subject, on, vertex),
                "actual_preservation": {label: side_only(helper, off[label], on[label], loops) for label in off},
                "user_corner_edit_preserved": True, "toggle_operator": "object.human_eye_local_shading",
                "panel_registered": bool(getattr(bpy.types, "DATA_PT_human_eye_local_shading", None)),
                "stock_gui_context": not bpy.app.background and bpy.context.window is not None,
                "object_data_context": [area.spaces.active.context for area in bpy.context.screen.areas
                                        if area.type == "PROPERTIES"] if bpy.context.screen else []}
    else:
        raise ValueError(mode)
    assert file_sha(start_path) == job["input_sha256"]
    put(cwd/f"{mode.upper()}_RESULT.json", {**data,"pid":os.getpid(),"input_intact":True,"native_mode":mode})


def main():
    raw = Path(sys.argv[sys.argv.index("--") + 1])
    job = json.loads(raw.read_bytes())
    if bpy.app.background:
        run(job)
        return

    def interactive():
        try:
            for area in bpy.context.screen.areas:
                if area.type == "PROPERTIES":
                    area.spaces.active.context = "DATA"
            run(job)
        except BaseException:
            import traceback
            (raw.parent/"GUI_FAILURE.txt").write_text(traceback.format_exc(), encoding="utf8")
        bpy.ops.wm.quit_blender()
        return None

    bpy.app.timers.register(interactive, first_interval=1.)


main()
