"""Create a private binding for an independently registered current document."""

from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reader import check, need, pin, put

FIELDS = ("object_name", "source", "native", "frame", "units_m", "geometry_sha256",
          "appearance_sha256", "rendered_meshes", "skin_material_slots")


def commission(directory, source, *, capture, closed, installation, focus_policy=None):
    need(focus_policy in (None, "compact_relief", "horizontal_center"), "invalid_owner_policy")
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
    if focus_policy is not None:
        reg.update(schema="m4.current_registration.v2", focus_policy=focus_policy)
    manifest = put(directory/"CURRENT.json", reg)
    return put(directory/"BINDING.json", dict(schema="m4.current_focus_owner.v1", reader=pin(entry),
               installation=installation, registration=manifest, source_sha256=source["source"]["sha256"]))
