"""Generate private read-only development inputs inside a disposable Blender.

The archived mesh is only translated into the field of view. No original blend
is opened. New control surfaces are mathematical graphs, unrelated to the
independently selected transfer cases. No labels reach the owner session.
"""
import hashlib
import json
import math
from pathlib import Path
import sys
from types import ModuleType

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_m6_current_point_113"))
import make_sources as fixture

PUBLIC_DIGEST = "a0b54fb1cdfd9b392adf1ee24814bc44f7b32cae53ec0d87b8e4d60d94bd4bac"
CURRENT_BOX = [144,144,496,496]


def surface(parameters):
    if "source" in parameters:
        path = fixture.verified(parameters["source"])
        fixture.need(hashlib.sha256(path.read_bytes()).hexdigest()==PUBLIC_DIGEST,"unapproved_source")
        with np.load(path,allow_pickle=False) as original:
            points = (original["world_mm"]-np.array([20.,-18.,0.]))*.001
            return points.tolist(),original["faces"].tolist()
    # Identical tessellation on the undisturbed and the two signed analytical graphs.
    h = parameters["height_mm"]
    fixture.need(h in (-2,0,2), "bad height")
    cols, rows = 63,57
    points, faces = [],[]
    for j in range(rows):
        for i in range(cols):
            x = -44.+i*88/(cols-1) + .083*math.sin(1.7*j+1.3*i)
            y = -44.+j*88/(rows-1) + .075*math.sin(2.3*j-2.1*i)
            z = .06*x-.02*y-.002*x*x+.0006*x*y-.001*y*y
            # Compact C2 profile displaced from the exact centre of the box.
            t = ((x-4.)/12.)**2+((y+4.)/10.)**2
            z += h*max(0.,1.-t)**3
            points.append((.001*x,.001*y,.001*z))
            if i*j:
                d = j*cols+i
                a,b,c = d-cols-1,d-cols,d-1
                faces.extend(((a,b,c),(b,d,c)) if (i+j)%2 else ((a,b,d),(a,d,c)))
    return points,faces


def generate(out, plan):
    installed = json.loads(fixture.verified(plan["installation"]).read_bytes())
    site = Path(installed["installation"])
    for row in installed["members"]:
        fixture.need(hashlib.sha256((site/row["path"]).read_bytes()).hexdigest()==row["sha256"],
                     "registration_helper_changed")
    package = ModuleType("m6_registration")
    package.__path__ = [str(site/"human_eye_plugin")]
    sys.modules["m6_registration"] = package
    from m6_registration import local_refine_native, local_refine_visual
    # Only the geometry source changes in the existing isolated registration fixture.
    fixture.generate = surface
    for key,parameters in plan["inputs"].items():
        fixture.need(key in ("neutral","carrier","deeper","higher"),"unplanned_source")
        fixture.acquire(out/key,parameters,local_refine_native,local_refine_visual)
    print("Development registration complete",len(plan["inputs"]))


if __name__ == "__main__":
    out = Path(sys.argv[sys.argv.index("--")+1])
    generate(out,json.loads((out/"PLAN.json").read_bytes()))
