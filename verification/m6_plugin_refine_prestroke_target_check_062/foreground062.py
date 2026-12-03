"""Create a real opaque test foreground for one non-binding marked point, without saving."""
from pathlib import Path


MARKER = 37849


def native_script(registration, visual, points, output):
    args = {"registration": registration, "visual": visual, "points": points, "output": str(Path(output)),
            "blocked_triangle": MARKER}
    return "spec = " + repr(args) + "\n" + r"""
import bpy, json, math, os
from mathutils import Vector

scene = bpy.context.scene
subject = scene.objects[spec["registration"]["object_name"]]
geometry = subject.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
geometry.calc_loop_triangles()
positions = {}
for row in spec["points"]:
    tri = geometry.loop_triangles[row["triangle"]]
    positions[row["triangle"]] = (int(tri.polygon_index), sum(((subject.matrix_world @ geometry.vertices[i].co) * weight
        for i, weight in zip(tri.vertices, row["barycentric"])), Vector((0.,0.,0.))))

def ray(origin, direction, distance):
    hit, pos, n, face, owner, matrix = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), origin, direction, distance=distance)
    return {"hit":bool(hit), "object":owner.original.name if hit else None, "polygon":int(face) if hit else None,
            "point":list(pos) if hit else None,"origin":list(origin),"direction":list(direction)}

registered = spec["registration"]["visibility_ray"]
views = {name: Vector(spec["visual"]["views"][name]["back"]).normalized() for name in ("front","target_angle")}

def dynamic_rays():
    out = {str(k): {name: ray(p + axis*3.,-axis,6.) for name, axis in views.items()} for k, (_,p) in positions.items()}
    out["binding_ray"] = ray(Vector(registered["origin_world"]),Vector(registered["direction_world"]).normalized(),registered["max_distance_world"])
    return out

before=dynamic_rays()
assert all(q["object"]==subject.name and q["polygon"]==positions[int(triangle)][0] for triangle,obj in before.items()
           if triangle!="binding_ray" for q in obj.values()), "Unverifiable initial visible marker"
assert before["binding_ray"]["object"]==subject.name and before["binding_ray"]["polygon"]==spec["registration"]["source_polygon"]
blocked=spec["blocked_triangle"]
assert blocked!=spec["registration"]["source_triangle"]
point=positions[blocked][1]
front=views["front"]
u=front.cross(Vector((0,1,0))).normalized()
v=front.cross(u).normalized()
gap=.003/spec["registration"]["units_m"]
radius=.00024/spec["registration"]["units_m"]
center=point+front*gap
disc="062 independent narrow foreground"
assert disc not in scene.objects
mesh=bpy.data.meshes.new(disc)
corners=[center+radius*(math.cos(math.tau*k/12)*u+math.sin(math.tau*k/12)*v) for k in range(12)]
mesh.from_pydata(corners,[],[list(range(12))])
mesh.update()
obj=bpy.data.objects.new(disc,mesh)
scene.collection.objects.link(obj)
bpy.context.view_layer.update()
after=dynamic_rays()
assert after[str(blocked)]["front"]["object"]==disc, "No foreign first layer at the frozen non-center point"
assert after["binding_ray"]==before["binding_ray"], "Binding itself is not covered by this control"
assert all(q==after[triangle][view] for triangle, obj in before.items() if triangle!="binding_ray" for view,q in obj.items()
           if triangle!=str(blocked) or view!="front"), "Foreground affected a second source-ray witness"
with open(spec["output"],"x",encoding="utf-8") as out:
    json.dump({"status":"pass","first_hit_before":before,"first_hit_with_foreground":after,"affected_triangle":blocked,
               "affected_camera":"front","binding_triangle":spec["registration"]["source_triangle"],
               "disposable_test_object":disc,"radius_mm":.24,"displacement_mm":3.,"pid":os.getpid(),
               "frame":[scene.frame_current,scene.frame_subframe],"input":bpy.data.filepath,"saved":False},out,indent=2)
print("062_PHYSICAL_DISTINCT_MARK_READY")
"""
