"""Repeat the original physical foreground admission control without a trial."""
from __future__ import annotations

import argparse
from pathlib import Path
import traceback

import run051 as run

ORIGINAL = run.live.ORIGINAL_041 / "engineering/candidate_001/wind_front_subtle/REGISTERED_FIRST_LAYER.json"


def fixture_script(path, registration, evidence):
    midpoint = evidence["rays"]["panel_midpoint"]
    anchor = evidence["rays"]["anchor"]
    admission = {"path": str(path), "opaque": evidence["plate_world"], "midpoint": midpoint["starts"],
                 "anchor": anchor["starts"], "outward": midpoint["outward"], "face": registration["object_name"],
                 "reach": registration["visibility_ray"]["max_distance_world"]}
    return f"settings={admission!r}\n" + '''
from mathutils import Vector
import bpy
import json

s = bpy.context.scene
direction = -Vector(settings["outward"]).normalized()

def ray(where):
    hit, point, _, face, obj, _ = s.ray_cast(
        bpy.context.evaluated_depsgraph_get(), Vector(settings[where]), direction, distance=settings["reach"])
    return {"object": obj.original.name if hit else None, "polygon": int(face) if hit else None,
            "point": list(point) if hit else None}

before = {key: ray(key) for key in ("anchor", "midpoint")}
assert all(values["object"] == settings["face"] for values in before.values())
name = "051 isolated frozen narrow foreground"
assert name not in s.objects
mesh = bpy.data.meshes.new(name)
mesh.from_pydata(settings["opaque"], [], [(0,1,2,3)])
mesh.update()
obj = bpy.data.objects.new(name, mesh)
s.collection.objects.link(obj)
bpy.context.view_layer.update()
after = {key: ray(key) for key in ("anchor", "midpoint")}
assert after["anchor"] == before["anchor"]
assert after["midpoint"]["object"] == name
with open(settings["path"], "x", encoding="utf8") as proof:
    json.dump({"before": before, "after": after, "object": name, "vertices_world": settings["opaque"]}, proof, indent=2)
print("051_FROZEN_NARROW_FOREGROUND")
'''


def run_control(generation, source_path, commit):
    run.set_scope()
    began = run.now()
    source = run.live.select(source_path, commit)
    location = run.ROOT / "ordinary" / generation
    plan = location.with_name(generation + "_plan")
    row, registration, _ = run.live.sources(plan)
    evidence = run.read(ORIGINAL)
    report = {"status": "failed", "frozen_foreground": run.pin(ORIGINAL), "product": source}
    try:
        with run.live.owned(location, row, registration, source, dossier=run.DOSSIER) as info:
            info = run.configure_balance(location, info)
            fixture = location / "NATIVE_FOREGROUND.json"
            script = fixture_script(fixture, registration, evidence)
            result = run.live.product.BASE.gui_qa(info["owner"], "ORIGINAL_NARROW_FOREGROUND", script, location)
            run.need("051_FROZEN_NARROW_FOREGROUND" in result, "Actual original first-hit control did not verify")
            with run.live.product.repair.r1.client(location / "production", info["cfg"], source["identity"]) as rpc:
                run.live.catalog(rpc, location)
                client = run.Client(rpc, location, "production")
                scope = run.live.bind(client, info)["scope_ref"]
                before = run.live.native(info, "blocked_base", "before_plan", "base")
                reply, _ = client.refine("ORIGINAL_BLOCKED_PLAN", "plan_visible_lift", strength="light", scope_ref=scope)
                after = run.live.native(info, "blocked_base", "after_plan", "base")
                run.live.invariant(before, after)
                native = run.read(run.checked(after["state"]))
                run.need(reply["status"] == "no_repair" and reply["reason"] == "visible_support_independent_foreground"
                         and "plan_ref" not in reply and native["scope"]["ordinary_attempts"] == 0,
                         "Old physical blocker escaped ordinary no-write admission")
                report.update(status="physical_control_pass", receipt=run.live.call_proof(location, "ORIGINAL_BLOCKED_PLAN"),
                              native_before=before, native_after=after, actual_first_hit=run.pin(fixture),
                              preview_requests=0, trial_attempts=0)
        run.need(not list((location / "delivery").glob("*.blend*")), "Foreground control wrote a deliverable")
    except Exception:
        report.update(status="failed", error=traceback.format_exc())
        print(report["error"], flush=True)
    finally:
        location.mkdir(parents=True, exist_ok=True)
        report.update(wall_ns=run.now()-began, models=0, saves=0,
                      owner_exit=run.pin(location/"OWNER_EXIT.json") if (location/"OWNER_EXIT.json").exists() else None)
        run.put(location / "RESULT.json", report)
    return report["status"] == "physical_control_pass"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    raise SystemExit(0 if run_control(args.generation, args.source, args.commit) else 1)
