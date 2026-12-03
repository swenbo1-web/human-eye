"""Add one physical foreground witness in the isolated qualification scene."""
from pathlib import Path


def physical_script(registration, receipt):
    arguments={"registration":registration,"receipt":str(Path(receipt))}
    return "spec = "+repr(arguments)+"\n"+r"""
import bpy
import json
import math
from mathutils import Vector

reg=spec["registration"]
scene=bpy.context.scene
source=reg["object_name"]
expected_poly=reg["source_polygon"]
ray_record=reg["visibility_ray"]
origin=Vector(ray_record["origin_world"])
direction=Vector(ray_record["direction_world"]).normalized()
reach=float(ray_record["max_distance_world"])
point=Vector(reg["point_world"])
units=float(reg["units_m"])
gap=.003/units
radius=.00024/units
distance_to_point=(point-origin).dot(direction)
assert 0 < gap < distance_to_point < reach
def witness():
    deps=bpy.context.evaluated_depsgraph_get()
    hit,where,normal,poly,obj,matrix=scene.ray_cast(deps,origin,direction,distance=reach)
    return {"hit":bool(hit),"object":obj.original.name if hit else None,
            "polygon":int(poly) if hit else None,"position":list(where) if hit else None}
before=witness()
assert before["object"]==source and before["polygon"]==expected_poly
outer=-direction
basis=Vector((1,0,0)) if abs(outer.x)<.9 else Vector((0,1,0))
u=outer.cross(basis).normalized()
v=outer.cross(u).normalized()
centre=point+outer*gap
name="060 independent narrow foreground"
assert name not in scene.objects
vertices=[centre+radius*(u*math.cos(k*math.tau/12)+v*math.sin(k*math.tau/12)) for k in range(12)]
mesh=bpy.data.meshes.new(name)
mesh.from_pydata(vertices,[],[list(range(12))])
mesh.update()
blocker=bpy.data.objects.new(name,mesh)
scene.collection.objects.link(blocker)
bpy.context.view_layer.update()
after=witness()
assert after["object"]==name
with open(spec["receipt"],"x",encoding="utf8") as out:
    json.dump({"status":"pass","frame":[scene.frame_current,scene.frame_subframe],"object":source,
               "source_ray":ray_record,"source_native_triangle":reg["source_triangle"],"source_polygon":expected_poly,
               "first_before":before,"first_after":after,"foreg_only_on_disposable_scene":True,
               "temporary_mesh_name":name,"radius_mm":.24,"offset_toward_camera_mm":3.,
               "source_positions_or_keys_written":0,"saved_scene":False},out,indent=2)
print("060_FOREGROUND_FIRST_HIT_PROVEN")
"""

