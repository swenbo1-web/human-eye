"""Read the archived v23 mesh from Blender for review after both routes were locked."""

import sys
from pathlib import Path

import bpy
import numpy as np


output = Path(sys.argv[sys.argv.index("--") + 1])
target = bpy.context.scene.objects["1cfcd4b7-70cc-4834-815e-7c9bd3f17deb"]
mesh = target.data
coordinates = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
mesh.vertices.foreach_get("co", coordinates)
vertices = np.empty(len(mesh.loops), dtype=np.int32)
mesh.loops.foreach_get("vertex_index", vertices)
offsets = np.array([polygon.loop_start for polygon in mesh.polygons] + [len(vertices)])
np.savez(output, vertices_local=coordinates.reshape(-1, 3), poly_vertices=vertices,
         poly_offsets=offsets, matrix_world=np.array(target.matrix_world))
