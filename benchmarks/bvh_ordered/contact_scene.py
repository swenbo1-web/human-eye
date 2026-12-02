"""Create the independent contact-rich Blender holdout in a new private file."""
from pathlib import Path
import sys


def main():
    import bpy
    path = Path(sys.argv[sys.argv.index('--')+1]).resolve()
    if path.exists():
        raise FileExistsError(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    shapes = {
        'Target': ((0,0,0),(4,0,0),(0,4,0)),
        'CrossA': ((1,1,-1),(1,1,1),(1,4,1)),
        'CrossB': ((1,1,-2),(2,1,2),(3,1,1)),
        'Endpoint': ((1,3,0),(1,4,-1),(1,4,1)),
        'Coplanar': ((0,0,0),(2,0,0),(0,2,0)),
    }
    for name, triangle in shapes.items():
        points, faces = [], []
        for i in range(192):
            x, y, z = 8*(i%16), 8*(i//16), i%3
            start = len(points)
            points.extend(((x+a)/64, (y+b)/64, (z+c)/64) for a,b,c in triangle)
            faces.append((start,start+1,start+2))
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], faces)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)


if __name__ == '__main__':
    main()
