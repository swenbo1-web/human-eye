"""Exercise the two independent geometric records used for the visibility gate."""
import ast
from collections import defaultdict
from pathlib import Path

import numpy as np


REPO = Path(__file__).resolve().parents[2]


def load_functions(namespace, file, *names):
    path = REPO / "human_eye_plugin" / file
    tree = ast.parse(path.read_bytes(),filename=str(path))
    selected = [node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in names]
    assert len(selected) == len(names)
    exec(compile(ast.Module(selected,[]),str(path),"exec"),namespace)


if __name__ == "__main__":
    env = {"np":np,"defaultdict":defaultdict}
    load_functions(env,"local_refine_material_correspondence.py","barycentric")
    load_functions(env,"local_refine_vertex_visibility_native.py","_connected_corner","_line_depth")
    connected, depth = (env[key] for key in ("_connected_corner","_line_depth"))
    assert connected(0,np.array([[0,1,2],[2,3,0],[0,3,4]]))
    assert not connected(0,np.array([[0,1,2],[0,3,4]]))
    assert not connected(0,np.array([[0,1,2],[0,1,2]]))
    assert not connected(0,np.array([[0,1,2],[2,1,0]]))
    assert not connected(0,np.array([[0,1,2],[0,2,3],[0,2,4]]))
    assert not connected(0,np.array([[0,1,1]]))
    triangle = np.array([[-1.,-1.,0.],[1.,-1.,0.],[0.,1.,0.]])*1e-6
    point, outward = np.zeros(3),np.array([0.,0.,1.])
    assert depth(point,outward,triangle + 4e-6*outward) == 4e-6
    assert depth(point,outward,triangle) == 0.
    assert depth(point,outward,triangle - 4e-6*outward) == -4e-6
    assert depth(point,outward,triangle + np.array([4e-6,0.,0.])) == -np.inf
    print("corner fan connectivity, duplicated faces and signed ray depth checks passed")
