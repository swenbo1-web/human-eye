"""Run the fixed named-pair, real edit and analytic nearest controls."""
from __future__ import annotations

import math
from pathlib import Path
import traceback

import run as live


FOCAL = "Target"
NAMED = "Near_008"
EDIT_X = 0.015625
T = 0.125
NEAR_T = T + 2 ** -26
CLOSER_T = 0.0625
OVER_LIMIT_FACES = 4097
TIE_NORMAL = ((-1.0, 1.0, 0.0), (1.0, -1.0, 0.0), (-1.0, 1.0, 1.0))


def observe(mode, names, *, facts=()):
    query = {"mode": mode, "objects": [{"name": name} for name in names]}
    if facts:
        query["requested_facts"] = list(facts)
    return {"name": "human_eye_scene_observe", "arguments": {
        "session_id": "m3-bvh-040", "include_image": False, "response_detail": "full", "query": query}}


DIRECT = observe("task", (FOCAL, NAMED), facts=("surface_proximity",))
TIE_QUERY = observe("surface_nearest", ("ControlTarget",))


def gui_qa(host, folder, name, source):
    reply = host.run(source)
    live.dump(folder / (name + "_RPC.json"), reply)
    live.require(reply["response"]["status"] == "success", name)
    return reply


def sealed_edit(host, folder):
    target = host.workspace / "edited_private_copy.blend"
    return gui_qa(host, folder, "EDIT", f"""
import bpy, json
obj = bpy.data.objects[{FOCAL!r}]
before = float(obj.location.x)
obj.location.x = before + {EDIT_X!r}
bpy.context.view_layer.update()
bpy.context.preferences.filepaths.save_version = 0
result = bpy.ops.wm.save_as_mainfile(filepath={str(target)!r}, copy=True, check_existing=False)
assert result == {{'FINISHED'}}
print(json.dumps(dict(name=obj.name, before=before, after=float(obj.location.x), path=bpy.data.filepath)))
""")


def emit_scene(host, folder):
    return gui_qa(host, folder, "TIE_FIXTURE", f"""
import bpy, json
scene = bpy.context.scene
for obj in list(scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
def add(name, shift, faces=1):
    seed = {TIE_NORMAL!r}
    coordinates = [point for i in range(faces) for point in seed]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(coordinates, [], [(3*i, 3*i+1, 3*i+2) for i in range(faces)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location.x = shift
    obj.location.y = shift
    return obj
add('ControlTarget', 0.0)
add('ControlMinus', {-T!r})
add('ControlPlus', {T!r})
add('ControlAdjacent', {NEAR_T!r})
bpy.context.view_layer.update()
print(json.dumps(sorted(o.name for o in scene.objects)))
""")


def emit_unknown(host, folder):
    return gui_qa(host, folder, "UNRESOLVED_FIXTURE", f"""
import bpy, json
scene = bpy.context.scene
original = {TIE_NORMAL!r}
seed = [(x, y, z+8.0) for x,y,z in original]
faces = {OVER_LIMIT_FACES!r}
coordinates = seed + [point for i in range(faces-1) for point in original]
mesh = bpy.data.meshes.new('ControlUndecided')
mesh.from_pydata(coordinates, [], [(3*i, 3*i+1, 3*i+2) for i in range(faces)])
mesh.update()
obj=bpy.data.objects.new('ControlUndecided', mesh)
scene.collection.objects.link(obj)
obj.location.x = obj.location.y = {CLOSER_T!r}
bpy.context.view_layer.update()
print(json.dumps(dict(faces=len(obj.data.polygons), closer_t=obj.location.x)))
""")


def query_both(cells, label, request):
    for record, client in cells.values():
        record["rows"].append(live.query(client, label, request))


def one(rec, name):
    return next(row for row in rec["rows"] if row["label"] == name)


def names(body):
    return sorted(row["name"] for row in body["best_known_objects"])


def surface(body):
    sf = body["facts"]["surface_proximity"]
    live.require(sf["status"] == "measured" and sf["value"]["distance_m"] is not None,
                 "named_pair_measured")
    return sf


def same_identity(left, right, expected_change):
    a, b = left["result"]["binding"], right["result"]["binding"]
    live.require(a["document_epoch"] == b["document_epoch"]
                 and a["runtime_source_sha256"] == b["runtime_source_sha256"]
                 and (a["scene_fingerprint"] != b["scene_fingerprint"]) == expected_change,
                 "same_document_changed_geometry")
    live.require((a["directory_sha256"] != b["directory_sha256"]) == expected_change,
                 "directory_rebinding")


def g508_checks(cells, receipts, before, after):
    a, b = (cells[arm][0] for arm in ("A", "B"))
    checks = {}
    for label in ("nearest", "after_edit"):
        left, right = one(a, label), one(b, label)
        live.equal(live.semantic(left["result"]), live.semantic(right["result"]), label + "_A_B")
        checks[label] = {arm: {"coverage": one(cell, label)["result"]["coverage"],
                               "binding": one(cell, label)["result"]["binding"]}
                         for arm, cell in (("A", a), ("B", b))}
    for rec in (a, b):
        same_identity(one(rec, "nearest"), one(rec, "after_edit"), True)
        work = one(rec, "after_edit")["telemetry"]["work"]
        live.require(work and work["kernel_calls"] > 0 and not work.get("result_cache_hit"), "edit_true_recompute")
    initial_a, initial_b = (one(cell, "named") for cell in (a, b))
    edited_a, edited_b = (one(cell, "named_edited") for cell in (a, b))
    for left, right in ((initial_a, initial_b), (edited_a, edited_b)):
        live.equal(surface(left["result"]), surface(right["result"]), "named_pair_real_A_B")
    live.require(surface(initial_a["result"])["value"]["distance_m"] != surface(edited_a["result"])["value"]["distance_m"],
                 "named_edit_distance_differs")
    bind = initial_b["result"]["binding"]["objects"]
    named_id = next(row["object_id"] for row in bind if row.get("name") == NAMED)
    proof = one(b, "nearest")["telemetry"]["work"]["preproof"]
    live.require(named_id in {row["excluded_object_id"] for row in proof["certificates"]},
                 "named_target_was_certified")
    work_b = initial_b["telemetry"]["work"]
    live.require(work_b and work_b["surface_pair_count"] == 1 and not work_b.get("surface_pair_cache_hit"),
                 "named_B_real_new_measurement")
    live.require(receipts["edit_saved"]["bytes"] > 0, "private_persisted_copy")
    live.require(before["geometry"][FOCAL]["local_sha256"] == after["geometry"][FOCAL]["local_sha256"]
                 and before["geometry"][FOCAL]["world_sha256"] != after["geometry"][FOCAL]["world_sha256"],
                 "edit_native_world_only")
    geometry = lambda source: {name: row for name, row in source["geometry"].items() if name != FOCAL}
    live.equal(geometry(before), geometry(after), "edit_preserves_other_objects")
    checks["named"] = {arm: {step: {"business_ns": one(cell, step)["business_ns"],
                                   "work": one(cell, step)["telemetry"]["work"],
                                   "fact": surface(one(cell, step)["result"])}
                             for step in ("named", "named_edited")}
                       for arm, cell in (("A", a), ("B", b))}
    return checks


def analytic_checks(cells, ref):
    a, b = (cells[arm][0] for arm in ("A", "B"))
    checks = {}
    for label in ("tie", "unresolved"):
        x, y = (one(rec, label) for rec in (a, b))
        live.equal(live.semantic(x["result"]), live.semantic(y["result"]), "analytic_" + label)
        status, body = ("complete" if label == "tie" else "partial"), y["result"]
        live.require(body["status"] == status and names(body) == ["ControlMinus", "ControlPlus"],
                     "analytic_status_and_exact_ties")
        live.require(body["best_known_distance_m"] == math.sqrt(2 * T * T), "dyadic_exact_distance")
        cov = body["coverage"]
        expected_size = 3 if label == "tie" else 4
        live.require(cov["targets_excluding_focal"] == expected_size, "analytic_total")
        live.coverage(x)
        live.coverage(y)
        if label == "unresolved":
            live.require(cov["unresolved"] == 1 and body["distance_m"] is None
                         and body["nearest_objects"] is None, "unresolved_not_hidden")
            native = ref["after"]["geometry"]["ControlUndecided"]
            live.require(native["triangles"] == OVER_LIMIT_FACES and 2*CLOSER_T*CLOSER_T < 2*T*T,
                         "unresolved_can_beat")
        else:
            live.require(2*NEAR_T*NEAR_T > 2*T*T and cov["unresolved"] == 0, "adjacent_not_tie")
        checks[label] = {"A": x["result"], "B": y["result"]}
    return checks


def run_case(folder, plan, apis, window, kind):
    family = "G508"
    case = plan["cases"][family]
    folder.mkdir()
    host = None
    cells = {}
    receipts = {}
    rec = {"kind": kind, "cells": {}, "errors": [], "started_ns": live.NOW()}
    try:
        host = apis[1].Owned(folder / "native", case["asset"], plan["support"], window)
        before = live.copy_snapshot(host, folder, "BEFORE", case, apis)
        if kind == "analytic":
            emit_scene(host, folder)
            live.copy_snapshot(host, folder, "TIE_NATIVE", case, apis, match=False)
        for name in ("A", "B"):
            cell, client = live.new_cell(folder / name, name, family, plan, host, apis)
            cells[name] = (cell, client)
            live.start(cell, client, family, apis[2])
        if kind == "analytic":
            query_both(cells, "tie", TIE_QUERY)
            emit_unknown(host, folder)
            after = live.copy_snapshot(host, folder, "UNRESOLVED_NATIVE", case, apis, match=False)
            query_both(cells, "unresolved", TIE_QUERY)
        else:
            query_both(cells, "nearest", case["request"])
            query_both(cells, "named", DIRECT)
            sealed_edit(host, folder)
            receipts["edit_saved"] = live.pin(host.workspace / "edited_private_copy.blend")
            after = live.copy_snapshot(host, folder, "EDITED_NATIVE", case, apis, match=False)
            query_both(cells, "after_edit", case["request"])
            query_both(cells, "named_edited", DIRECT)
        for cell, client in cells.values():
            client.mark("last_business_decode")
            cell["product_after"] = apis[2].transport.counters(client.server_pid)
    except BaseException:
        rec["errors"].append(traceback.format_exc())
    finally:
        for name, (cell, client) in cells.items():
            try:
                live.finish(cell, client, apis[4])
            except BaseException:
                cell["errors"].append(traceback.format_exc())
                rec["errors"].extend(cell["errors"])
            cell["valid"] = not cell["errors"] and bool(cell["rows"])
            rec["cells"][name] = live.dump(folder / name / "CELL.json", cell)
        if host is not None:
            try:
                live.host_close(host, rec)
            except BaseException:
                rec["errors"].append(traceback.format_exc())
    if not rec["errors"]:
        try:
            rec["validation"] = (analytic_checks(cells, {"after": after}) if kind == "analytic"
                                 else g508_checks(cells, receipts, before, after))
        except BaseException:
            rec["errors"].append(traceback.format_exc())
    rec.update(valid=not rec["errors"], ended_ns=live.NOW(), artifacts=receipts)
    return {**rec, "receipt": live.dump(folder / "CONTROL.json", rec)}


def controls(window, generation):
    plan, apis = live.current(), live.api()
    folder = live.RAW / generation
    folder.mkdir()
    live.dump(folder / "WINDOW.json", window)
    rows = {kind: run_case(folder / kind, plan, apis, window, kind)
            for kind in ("actual_edit_and_named", "analytic")}
    result = {"status": "pass" if all(row["valid"] for row in rows.values()) else "failed",
              "controls": rows, "plan": live.pin(live.PLAN),
              "control_fixture_analytic_distances_squared_m2": {
                  "tie": 2*T*T, "adjacent": 2*NEAR_T*NEAR_T, "unresolved": 2*CLOSER_T*CLOSER_T},
              "performance_sample": False}
    print(live.dump(folder / "RESULTS.json", result), flush=True)

