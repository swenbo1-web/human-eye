"""Test nearest native faces on fixed, dyadic triangles independently of the plugin."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from fractions import Fraction as Q
from pathlib import Path
from io import StringIO
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixtures033 import OUT, ROOT, checked, decode, pin, read, require, write


SCALE = Q(1, 128)  # source units are metres in the small standalone scene
TOLERANCE_MM = Q(2, 1000)
OBJECT = "QA 033 · two layers in one mesh"


def geometry(raised):
    # Four upward-facing native triangles share vertex 0. The second sheet's
    # independent native vertices belong to the very same object.
    face_points = [(0, 0, 0), (-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)]
    near_points = [(Q(-1, 2), Q(-1, 2), raised), (Q(1, 2), Q(-1, 2), raised), (0, Q(1, 2), raised)]
    vertices = [tuple(Q(v)*SCALE for v in xyz) for xyz in face_points+near_points]
    triangles = [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 1), (5, 6, 7)]
    return vertices, triangles


def cross2(a, b):
    return a[0]*b[1] - a[1]*b[0]


def sample(mesh, triangle, bary):
    return tuple(sum(w*mesh[v][axis] for w, v in zip(bary, triangle, strict=True)) for axis in range(3))


def exact_layers(mesh, triangles, point):
    rows = []
    for pid, tri in enumerate(triangles):
        p, q, r = [mesh[i] for i in tri]
        toward = (point[0]-p[0], point[1]-p[1])
        v = (q[0]-p[0], q[1]-p[1])
        w = (r[0]-p[0], r[1]-p[1])
        denominator = cross2(v, w)
        a, b = cross2(toward, w)/denominator, cross2(v, toward)/denominator
        bary = 1-a-b, a, b
        if min(bary) >= 0:
            height = sample(mesh, tri, bary)[2]
            rows.append({"source_polygon": pid, "member_ids": list(tri), "barycentric": [str(v) for v in bary],
                         "view_depth_offset_mm": (height-point[2])*1000})
    return sorted(rows, key=lambda row:(-row["view_depth_offset_mm"],row["source_polygon"]))


def to_record(case, raised, face, bary, intended):
    mesh, triangles = geometry(raised)
    target = sample(mesh, triangles[face], bary)
    layers = exact_layers(mesh, triangles, target)
    first = layers[0]["view_depth_offset_mm"]
    competing = [row for row in layers if row["source_polygon"] not in intended]
    if competing:
        gap = competing[0]["view_depth_offset_mm"]
        status = "same_object_foreground" if gap > TOLERANCE_MM else "layer_depth_unresolved"
    else:
        status = "visible_native_support"
    return {"case": case, "target_native_vertices": list(triangles[face]),
            "target_source_polygon": face, "target_barycentric": [str(s) for s in bary],
            "permitted_incident_polygons": intended, "target_world": [float(v) for v in target],
            "same_source_mesh": {"name": OBJECT, "vertices": [[float(v) for v in xyz] for xyz in mesh],
                                 "polygons": triangles},
            "nearest_set": [row["source_polygon"] for row in layers if row["view_depth_offset_mm"] == first],
            "exact_layers": [{**row,"view_depth_offset_mm": float(row["view_depth_offset_mm"]),
                              "exact_depth_fraction_mm":str(row["view_depth_offset_mm"])} for row in layers],
            "expected": status}


def controls():
    edge = (Q(1,4), Q(3,4), Q(0))
    origin = (Q(1), Q(0), Q(0))
    interior = (Q(1,2), Q(1,4), Q(1,4))
    results = [
        to_record("same_object_foreground_at_shared_vertex", Q(1,2), 0, origin, [0,1,2,3]),
        to_record("same_object_foreground_at_interior_face_coordinate", Q(1,2), 0, interior, [0]),
        to_record("same_object_foreground_exact_coplanar", Q(0), 0, origin, [0,1,2,3]),
        to_record("same_object_foreground_sub_tolerance", Q(1,4096), 0, origin, [0,1,2,3]),
        to_record("same_object_uncovered_shared_edge", Q(1,2), 0, edge, [0,3]),
        to_record("same_object_uncovered_face_interior", Q(1,2), 0, (Q(1,4), Q(3,8), Q(3,8)), [0]),
    ]
    expected = ["same_object_foreground", "same_object_foreground", "layer_depth_unresolved",
                "layer_depth_unresolved", "visible_native_support", "visible_native_support"]
    require([row["expected"] for row in results] == expected, "Frozen analytical geometry missed its intended cases")
    return results


def blender_code(rows=None):
    """Optional standalone actual Blender rays. Execute only inside a private test scene."""
    return "import bpy,json\nfrom mathutils import Vector\ncases="+repr(rows or controls())+"""
scene=bpy.context.scene
results=[]
for spec in cases:
    src=spec["same_source_mesh"]
    m=bpy.data.meshes.new(src["name"])
    m.from_pydata(src["vertices"],[],src["polygons"])
    m.update()
    o=bpy.data.objects.new(src["name"],m)
    scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    xyz=Vector(spec["target_world"])
    hit,p,n,index,owner,_=scene.ray_cast(bpy.context.evaluated_depsgraph_get(),
        xyz+Vector((0,0,.5)),Vector((0,0,-1)),distance=.500002)
    results.append({"case":spec["case"], "actual_hit_same_object":bool(hit and owner.original==o),
        "actual_polygon":int(index) if hit else None,"depth_offset_mm":float((p.z-xyz.z)*1000) if hit else None,
        "expected_nearest_candidates":spec["nearest_set"],
        "matching_first_geometry":bool(hit and owner.original==o and index in spec["nearest_set"]),
        "single_hit_cannot_resolve_ties":spec["expected"]=="layer_depth_unresolved"})
    bpy.data.objects.remove(o,do_unlink=True)
    bpy.data.meshes.remove(m)
    bpy.context.view_layer.update()
print("TOY_033="+json.dumps(results,ensure_ascii=False))
"""


def actual_worker(request):
    import bpy

    require(bpy.app.background and not bpy.data.filepath, "Standalone needs an empty factory-owned startup")
    config = read(request)
    frozen = read(checked(config["numerical"]))
    bpy.context.window.scene = bpy.data.scenes.new("Owned 033 standalone rays")
    witnessed = StringIO()
    with redirect_stdout(witnessed):
        exec(compile(blender_code(frozen["cases"]), "<033 owned standalone scene>", "exec"), {})
    outcome = decode(witnessed.getvalue(),"TOY_033=")
    require(not bpy.context.scene.objects, "Independent toy left an object in its temporary scene")
    write(request.parent/"BLENDER_RAYS.json", {"pid":os.getpid(),"blender":bpy.app.version_string,
          "status":"captured_without_edits_or_saved_scene","cases":outcome})


def actual_run(destination, blender):
    destination = destination.resolve()
    require(destination.is_relative_to(ROOT.resolve()), "Actual ray experiment must stay in the private run")
    destination.mkdir(parents=True,exist_ok=False)
    begin = perf_counter_ns()
    write(destination/"REQUEST.json", {"numerical":pin(OUT/"NUMERICAL_RAYS.json")})
    filename = destination/"REQUEST.json"
    command = [str(blender),"--background","--factory-startup","--disable-autoexec","-t","2",
              "--python-exit-code","69","--python",str(Path(__file__).resolve()),"--",str(filename)]
    env={key:value for key,value in os.environ.items() if not key.upper().startswith(("PYTHON","BLENDER_","BLENDERMCP_"))}
    with TemporaryDirectory(prefix="private_",dir=destination) as login:
        for key in ("APPDATA","LOCALAPPDATA","TEMP","TMP","BLENDER_USER_CONFIG","BLENDER_USER_SCRIPTS",
                    "BLENDER_USER_DATAFILES","BLENDER_USER_EXTENSIONS"):
            env[key]=login
        with (destination/"BLENDER.log").open("xb") as stream:
            runner=subprocess.Popen(command,cwd=destination,env=env,stdin=subprocess.DEVNULL,
                 stdout=stream,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            try:
                code=runner.wait(timeout=25)
            except subprocess.TimeoutExpired:
                runner.kill()
                code=runner.wait(timeout=5)
    record={"pid":runner.pid,"exit_code":code,"argv":command,"profile_removed":not Path(login).exists(),
            "reaped":runner.poll() is not None,"total_ns":perf_counter_ns()-begin,
            "request":pin(filename),"log":pin(destination/"BLENDER.log")}
    write(destination/"PROCESS.json",record)
    observed=destination/"BLENDER_RAYS.json"
    if code!=0 or not observed.is_file():
        return False
    report=read(observed)
    require(report["pid"]==runner.pid and record["profile_removed"] and record["reaped"],
            "Standalone native process ownership differs")
    captured=[r["matching_first_geometry"] for r in report["cases"]]
    write(destination/"RESULT.json",{"status":"pass" if all(captured) else "observed_ray_mismatch",
          "exact_prediction":pin(OUT/"NUMERICAL_RAYS.json"),"actual_blender":pin(observed),
          "native_samples":len(captured),"matched":sum(captured),"model_sessions":0,"assets_written":0})
    return all(captured)


if __name__ == "__main__":
    if "--" in sys.argv:
        file, = sys.argv[sys.argv.index("--")+1:]
        actual_worker(Path(file).resolve(strict=True))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--output", type=Path, default=ROOT/"fixtures_001"/"NUMERICAL_RAYS.json")
        parser.add_argument("--actual",type=Path,help="New evidence directory for explicitly scheduled empty background Blender")
        parser.add_argument("--blender",type=Path,default=Path("D:/Tools/blender5.2/blender.exe"))
        args = parser.parse_args()
        if args.actual is not None:
            raise SystemExit(0 if actual_run(args.actual,args.blender.resolve(strict=True)) else 1)
        write(args.output, {"status": "analytical_only", "cases": controls(), "scaled_millimetres": True,
                           "depth_tolerance_mm": float(TOLERANCE_MM),
                           "scope": "Exact dyadic standalone triangles compare front depth and source polygon independently. Raw Blender callback remains separate."})
