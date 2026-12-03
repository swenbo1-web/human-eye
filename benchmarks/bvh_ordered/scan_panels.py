"""Independent folded-panel geometry for the 060 frozen batches and Blender field reads."""
from math import cos, sin
from pathlib import Path
import sys


def panels():
    for panel in range(8):
        angle = panel * 0.37
        points = []
        faces = []
        for row in range(6):
            for col in range(7):
                x, y = (col - 3) / 20, (row - 2.5) / 20
                z = (0.19 * (panel % 3 - 1) * x + (panel % 4 - 1.5) * abs(y) / 4
                     + 0.013 * sin(2 * row + col + panel) + (0.13 if panel == 7 else 0))
                points.append((x*cos(angle) - y*sin(angle), x*sin(angle) + y*cos(angle), z))
                if row and col:
                    i = len(points)-1
                    faces.extend(((i-8, i-7, i), (i-8, i, i-1)))
        yield 'Target' if panel == 0 else f'Panel_{panel}', points, faces


if __name__ == '__main__':
    import bpy
    output = Path(sys.argv[sys.argv.index('--')+1]).resolve()
    if output.exists():
        raise FileExistsError(output)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, points, faces in panels():
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], faces)
        mesh.update()
        bpy.context.scene.collection.objects.link(bpy.data.objects.new(name, mesh))
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)
