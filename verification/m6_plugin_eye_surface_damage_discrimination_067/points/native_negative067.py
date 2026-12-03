"""Prepare real negative-case viewport geometry in one owned Blender."""

from collections import Counter
import json

import bpy
from mathutils import Matrix


def run(mode, view, name, polygon_index, xy):
    scene = bpy.context.scene
    obj = scene.objects[name]
    dep = bpy.context.evaluated_depsgraph_get()
    matrix, scale = Matrix(view["matrix"]), view["scale"]
    right, up, back = matrix.to_3x3().col[:]
    origin = matrix.translation + right * ((xy[0] - .5) * scale) + up * ((.5 - xy[1]) * scale)

    if mode == "edge":
        subject = obj.evaluated_get(dep)
        mesh = subject.data
        mesh.calc_loop_triangles()
        polygons = [polygon_index, *[p.index for p in mesh.polygons if p.index != polygon_index and len(p.vertices) == 4]]
        choices = {}
        for triangle in mesh.loop_triangles:
            choices.setdefault(triangle.polygon_index, []).append(tuple(triangle.vertices))
        result = None
        for polygon in polygons:
            triangles = choices[polygon]
            tuples = (tuple(sorted((tri[i], tri[(i+1)%3]))) for tri in triangles for i in range(3))
            for edge, count in Counter(tuples).items():
                if count != 2:
                    continue
                midpoint = subject.matrix_world @ ((mesh.vertices[edge[0]].co + mesh.vertices[edge[1]].co) * .5)
                local = matrix.inverted() @ midpoint
                point = [.5 + local.x/scale, .5 - local.y/scale]
                if min(point) < 0. or max(point) >= 1.:
                    continue
                ray = matrix.translation + right * ((point[0] - .5) * scale) + up * ((.5 - point[1]) * scale)
                hit, actual, _, index, seen, _ = scene.ray_cast(dep, ray, -back, distance=20)
                delta_mm = (midpoint-actual).length * scene.unit_settings.scale_length * 1000
                if hit and seen.original == obj and index == polygon and delta_mm < .0005:
                    result = {"xy": point, "edge": edge, "ray_polygon": polygon, "error_mm": delta_mm}
                    break
            if result is not None:
                break
        if result is None:
            raise ValueError("No original visible interior native diagonal was demonstrated")
    elif mode == "foreground":
        hit, surface, _, _, seen, _ = scene.ray_cast(dep, origin, -back, distance=20)
        if not hit or seen.original != obj:
            raise ValueError("The intended foreground control does not start on the source skin")
        unit = scene.unit_settings.scale_length
        center = surface + back * (.001 / unit)
        side = .0005 / unit
        corners = [center + side * (x * right + y * up) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
        mesh = bpy.data.meshes.new("M6_067_foreground_control")
        mesh.from_pydata(corners, [], [(0,1,2,3)])
        mesh.update()
        control = bpy.data.objects.new("M6_067_owned_foreground", mesh)
        scene.collection.objects.link(control)
        bpy.context.view_layer.update()
        hit, position, _, polygon, seen, _ = scene.ray_cast(
            bpy.context.evaluated_depsgraph_get(), origin, -back, distance=20)
        if not hit or seen.original != control:
            raise ValueError("Independent generated foreground did not cover the probe")
        result = {"hit_object": seen.name, "xy": xy, "polygon": polygon,
                  "front_distance_from_subject_mm": (position-surface).length * unit*1000}
    elif mode == "frame":
        prior = scene.frame_current
        scene.frame_set(prior + 1)
        result = {"prior": prior, "current": scene.frame_current}
    else:
        raise ValueError("Unrecognized isolated negative")
    print("POINT067=" + json.dumps(result))
