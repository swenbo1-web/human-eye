"""Check the pure geometry index on intact, divided, and ambiguous native faces."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import numpy as np


PRODUCT = Path(__file__).resolve().parents[2] / "human_eye_plugin/local_refine_material_correspondence.py"


def run():
    source = spec_from_file_location("material_index", PRODUCT)
    module = module_from_spec(source)
    source.loader.exec_module(module)
    # The facts below are synthetic public geometry. No archive or truth paths
    # are inputs to the matcher.
    vertices = np.array([[0.,0.,0.],[.01,0.,0.],[0.,.01,0.]])
    current = np.array([[0,1,2]])
    preceding = np.array([[0.,.01,0.],[0.,0.,0.],[.01,0.,0.],[.002,.005,0.]])
    intact = np.array([[0,1,2]])
    split = np.array([[1,2,3],[2,0,3],[0,1,3]])

    def check(faces, materials):
        return module.MaterialIndex(vertices,current,np.array([2]),preceding,faces,
                                    np.array(materials),1000.,lambda:None)

    one = check(intact,[2])
    three = check(split,[2,2,2])
    assert one.patch(0)[1] == {0}
    assert three.patch(0)[1] == {0,1,2}
    point = preceding[split[2]].mean(axis=0)
    parent, hit = three.old_to_current(2,point,lambda:None)
    assert parent == 0 and np.allclose(hit,point)
    assert check(split,[2,2,1]).patch(0) is None
    assert check(split[:,::-1],[2,2,2]).patch(0) is None
    assert check(np.vstack([split,intact]),[2,2,2,2]).patch(0) is None
    return {"status":"passed","intact":True,"three_native_children":True,"reverse":True,
            "wrong_material_rejected":True,"reversed_winding_rejected":True,"overlap_rejected":True}


if __name__ == "__main__":
    print(json.dumps(run(),indent=2))
