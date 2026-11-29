"""Compare condition-neutral Blender labels in every sealed Yanyite scene artefact."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import bpy

root = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
public = json.loads((root / "public" / "PUBLIC.json").read_bytes())
slots = [(x["id"], x["current"]) for x in public["slots"]]
slots.append(("reference", public["slots"][0]["reference"]))


def names(registry):
    return sorted(instance.name for instance in registry)


def semantic_names():
    data = bpy.data
    return {
        "scene": names(data.scenes),
        "collections": names(data.collections),
        "objects": {obj.name: [obj.type, getattr(obj.data, "name", None), sorted(obj.keys())]
                    for obj in data.objects},
        "materials": {mat.name: sorted((node.name, node.label, node.type)
                                       for node in mat.node_tree.nodes) if mat.node_tree else []
                      for mat in data.materials},
        "shader_groups": {group.name: sorted((node.name, node.label, node.type)
                                             for node in group.nodes)
                          for group in data.node_groups if group.bl_idname == "ShaderNodeTree"},
        "images": {img.name: {"path": img.filepath, "packed_paths": [item.filepath for item in img.packed_files],
                              "packed_sha256": [sha256(item.packed_file.data).hexdigest()
                                                for item in img.packed_files]}
                   for img in data.images if img.source == "FILE"},
        "texts": names(data.texts),
        "libraries": names(data.libraries),
    }


records = {}
for alias, pin in slots:
    path = Path(pin["path"]).resolve(strict=True)
    assert path.is_relative_to(root / "public")
    assert sha256(path.read_bytes()).hexdigest() == pin["sha256"]
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    observed = semantic_names()
    assert not observed["texts"] and not observed["libraries"]
    obvious_generator_labels = ("normal_angle", "tilt_custom", "light_only", "geometry_only", "mixed",
                                "p8411c", "fixture", "verity")
    # Mesh attribute presence or light values are physical observations and intentionally absent here.
    comparable = json.dumps(observed, ensure_ascii=False).casefold()
    assert not any(key in comparable for key in obvious_generator_labels), observed
    records[alias] = dict(pin=pin, observations=observed)

same = all(row["observations"] == records["reference"]["observations"] for row in records.values())
source_labels = records["reference"]["observations"]
for row in source_labels["images"].values():
    path = row["path"].replace(chr(92), "/")
    packed_paths = {value.replace(chr(92), "/") for value in row["packed_paths"]}
    assert row["packed_sha256"] and path.startswith("//textures/"), row
    assert packed_paths == {path}, row

result = dict(status="pass" if same else "fail", exact_label_parity=same, blender_pid=os.getpid(),
              scopes=list(source_labels), records=records)
destination = Path(sys.argv[sys.argv.index("--") + 2]).resolve()
assert destination.is_relative_to(root / "private")
with destination.open("x", encoding="utf-8", newline="\n") as out:
    json.dump(result, out, ensure_ascii=False, indent=2, allow_nan=False)
    out.write("\n")
assert same
