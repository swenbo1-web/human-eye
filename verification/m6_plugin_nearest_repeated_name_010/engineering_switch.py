"""Recover the same-session switch control using supported static local objects."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import shutil
import traceback
from time import perf_counter_ns as now


DRIVER = Path(__file__).resolve().with_name("engineering.py")
spec = importlib.util.spec_from_file_location("_m6_010_original", DRIVER)
e = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e)
check, need, pin, read, save = e.check, e.need, e.pin, e.read, e.save


def switch():
    started = now()
    recovered = e.RAW / "switch_recovery_001"
    recovered.mkdir()
    plan = read(e.RAW / "FREEZE.json")
    need(check(plan["driver"]) == DRIVER, "wrong engineering freeze")
    x1, x2 = (plan["switch"][key] for key in ("X1", "X2"))
    installations = {arm: e.eng.install(path)
                     for arm, path in (("A", e.BASE_PINS), ("B", e.CANDIDATE))}
    e.prior.RAW, e.prior.CYCLE = e.RAW, e.CYCLE
    gui, support = e.prior.awake_gui(plan["switch"])
    output = {"status": "fail", "lanes": {},
              "initial_linked_source_refusal": pin(e.RAW/"comparison_001/scene_identity/RESULT.json"),
              "recovery_driver": pin(Path(__file__)), "new_model_turns": 0}

    def lane(arm):
        def act(client, catalog, calls, path, host):
            query = e.arguments(e.FOCAL, repeated=arm == "B")
            original = read(path / "BEFORE.json")
            copy = host.workspace / "scene_switch_X2.blend"
            shutil.copyfile(check(x2["asset"]), copy)
            need(pin(copy)["sha256"] == x2["asset"]["sha256"], "X2 copy drift")
            for label in ("before_switch", "after_switch", "ambient_duplicate"):
                e.dispatch(client, catalog, [e.request(label, query, expected=True)], calls, path, label.upper())
                if label == "before_switch":
                    e.gui_command(host, path, "SWITCHED_SCENE", f"""
import bpy
base = bpy.context.scene
for obj in base.objects:
    obj.name = "HE010 old " + obj.name
with bpy.data.libraries.load({str(copy)!r}, link=False) as (data_from, data_to):
    data_to.objects = data_from.objects
scene = bpy.data.scenes.new("HE010 independent current X2")
scene.unit_settings.scale_length = base.unit_settings.scale_length
scene.frame_set(base.frame_current, subframe=base.frame_subframe)
for obj in data_to.objects:
    assert obj.library is None
    scene.collection.objects.link(obj)
bpy.context.window.scene = scene
bpy.context.view_layer.update()
{e.SCENE_REPORT}
""")
                    new = e.prior.snapshot(host, "SWITCHED_GEOMETRY", path, x2)
                    need(new["scene"] != original["scene"] and new["geometry"][e.FOCAL]["instance"]
                         != original["geometry"][e.FOCAL]["instance"], "fixture did not switch to a distinct object")
                elif label == "after_switch":
                    duplicate = e.gui_command(host, path, "DUPLICATE_SCENE", f"""
import bpy
with bpy.data.libraries.load({str(copy)!r}, link=True) as (data_from, data_to):
    assert {e.FOCAL!r} in data_from.objects
    data_to.objects = [{e.FOCAL!r}]
bpy.context.scene.collection.objects.link(data_to.objects[0])
bpy.context.view_layer.update()
{e.SCENE_REPORT}
""")
                    matches = [r for r in duplicate["objects"] if r[0] == e.FOCAL]
                    need(len(matches) == 2 and len({r[2] for r in matches}) == len({r[3] for r in matches}) == 2,
                         "duplicate control requires two distinct current names in active scope")
            e.gui_command(host, path, "ORIGINAL_RESTORED", f"""
import bpy
scene = bpy.context.scene
new_objects = tuple(scene.objects)
base = bpy.data.scenes[{original['scene']!r}]
bpy.context.window.scene = base
bpy.data.scenes.remove(scene)
for obj in new_objects:
    bpy.data.objects.remove(obj, do_unlink=True)
for obj in base.objects:
    assert obj.name.startswith("HE010 old ")
    obj.name = obj.name.removeprefix("HE010 old ")
bpy.context.view_layer.update()
{e.SCENE_REPORT}
""")
            check(x2["asset"])
            need(pin(copy)["sha256"] == x2["asset"]["sha256"], "X2 source copy changed")

        return e.lane(recovered / arm, arm, installations[arm], x1, gui, support, act,
                      lambda host, label, path: e.prior.snapshot(host, label, path, x1))

    try:
        a, b = [lane(arm) for arm in "AB"]
        for arm, record in (("A", a), ("B", b)):
            output["lanes"][arm] = pin(recovered / arm / "RESULT.json")
            need(record["status"] == "pass", f"scene switch lane failed: {arm}")
            abody = {}
            for loaded, label in ((x1, "before_switch"), (x2, "after_switch")):
                event = e.read_count(record, label, 1, 1)["observation"]
                rec = e.wire(record, label)
                oracle = {**loaded, "truth": {**loaded, "unknown_names": [],
                                               "best_known_all": loaded["nearest_all"]}}
                facts = e.prior.correct(rec, oracle, installations[arm])
                body = e.eng.body(rec)
                need(event["session_id"] == e.arguments(e.FOCAL)["session_id"]
                     and event["engine_invoked"] and not event["task_work"]["result_cache_hit"],
                     "same-session read did not execute on current source")
                abody[label] = {"facts": facts, "binding": body["binding"], "native_read_count": 1}
            need(abody["before_switch"]["binding"]["scene_revision"] != abody["after_switch"]["binding"]["scene_revision"],
                 "scene revision remained stale")
            e.eng.reject(e.wire(record, "ambient_duplicate"), "acquisition_selector_ambiguous")
            e.read_count(record, "ambient_duplicate", 1, 0)
            abody["ambient_duplicate"] = {"actual_host_capture_count": 1, "solver_stage_count": 0}
            output.setdefault("measured", {})[arm] = abody
        for label in ("before_switch", "after_switch", "ambient_duplicate"):
            need(e.prior.semantic(e.wire(a, label)) == e.prior.semantic(e.wire(b, label)),
                 f"full scene control semantics changed: {label}")
        output["status"] = "pass"
    except Exception:
        output["error"] = traceback.format_exc()
    output["elapsed_ns"] = now()-started
    print(save(recovered / "RESULT.json", output))
    return output["status"] == "pass"


if __name__ == "__main__":
    raise SystemExit(0 if switch() else 1)
