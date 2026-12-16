"""Create a private binding for an independently registered current document."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reader import ASSISTED, check, need, pin, put

FIELDS = ("object_name", "source", "native", "frame", "units_m", "geometry_sha256",
          "appearance_sha256", "rendered_meshes", "skin_material_slots")


def preflight_current_mesh(vertex_count, triangles):
    """Run on evaluated, ordered mesh arrays before taking either photograph.

    There is no repair here. Even opposite winding on the same vertex set
    cannot identify a unique current face. Production validates again at use.
    """
    import numpy as np

    need(type(vertex_count) is int and 3 <= vertex_count <= 16384, "current_vertex_limit")
    if not isinstance(triangles, np.ndarray):
        # Mixed booleans and integers would be coerced to one integer dtype.
        need(type(triangles) in (list, tuple) and 1 <= len(triangles) <= 32768
             and all(type(row) in (list, tuple) and len(row) == 3 and
                     all(type(i) is int or isinstance(i, np.integer) for i in row)
                     for row in triangles), "current_triangle_layout")
    faces = np.asarray(triangles)
    need(faces.ndim == 2 and faces.shape[1] == 3 and 1 <= len(faces) <= 32768
         and faces.dtype.kind in "iu", "current_triangle_layout")
    need(faces.min() >= 0 and faces.max() < vertex_count, "current_vertex_index")
    keys = np.sort(faces, axis=1)
    need(np.all(keys[:, 1:] > keys[:, :-1]) and
         len(np.unique(keys, axis=0)) == len(faces), "topology_mismatch")
    return dict(vertex_count=vertex_count, triangle_count=len(faces))


def commission(directory, source, *, capture, closed, installation, focus_policy=None, region_xyxy_px=None):
    need(focus_policy is None or (type(focus_policy) is str and
                                  focus_policy in ("horizontal_center", *ASSISTED.values())), "invalid_owner_policy")
    if focus_policy in ASSISTED.values():
        box = region_xyxy_px
        need(type(box) is list and len(box) == 4 and all(type(n) is int for n in box)
             and all(0 <= box[k] < box[k+2] <= source["views"]["front"]["full_resolution"][k]
                     for k in (0, 1)), "invalid_assisted_region")
    else:
        need(region_xyxy_px is None, "unexpected_assisted_region")
    check(installation)
    cap = json.loads(check(capture))
    end = json.loads(check(closed))
    need(cap["pid"] == end["pid"] and end["returncode"] == 0 and
         b"Blender quit" in check(end["log"]), "capture_not_closed")
    need(set(source) == set(FIELDS) | {"views"} and set(source["views"]) == {"front", "oblique"},
         "unexpected_source")
    for key in ("source", "native"):
        need(check(source[key]) == check(cap[key]), "source_changed")
    files = dict(source=cap["source"], native=cap["native"],
                 views={k: v["file"] for k, v in source["views"].items()})
    for view in files["views"].values():
        check(view)
    directory.mkdir(exist_ok=False)
    entry = directory/"reader.py"
    shutil.copyfile(HERE/"reader.py", entry)
    reg = dict(schema="m4.current_registration.v1", current=deepcopy(source),
               files=files, capture=capture, closed=closed)
    if focus_policy in ASSISTED.values():
        reg.update(schema=next(k for k, v in ASSISTED.items() if v == focus_policy), focus_policy=focus_policy,
                   region_xyxy_px=list(box))
    elif focus_policy is not None:
        reg.update(schema="m4.current_registration.v2", focus_policy=focus_policy)
    manifest = put(directory/"CURRENT.json", reg)
    return put(directory/"BINDING.json", dict(schema="m4.current_focus_owner.v1", reader=pin(entry),
               installation=installation, registration=manifest, source_sha256=source["source"]["sha256"]))
