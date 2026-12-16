"""Cold-open only the newly generated development sources and their exact working copies."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m4_m6_reference_observation_112"))
from capture import arrays


def verify(root, receipt):
    if not bpy.app.background or not root.is_absolute() or not receipt.is_absolute():
        raise ValueError("background_and_private_directories_required")
    sources = {}
    native = {}
    for f in (root/"sources_001").glob("*/SOURCE.json"):
        state = json.loads(f.read_bytes())
        data = (f.parent/"NATIVE.npz").read_bytes()
        if sha256(data).hexdigest() != state["native"]["sha256"]:
            raise ValueError("native_changed")
        key = state["source"]["sha256"]
        sources[key] = state
        native[key] = data
    opened = {}
    for path in sorted(root.glob("sources_001/*/INPUT.blend")) + sorted(
            root.glob("live*/slots/*/workspace/input.blend")):
        if not path.resolve(strict=True).is_relative_to(root):
            raise ValueError("unexpected_root")
        key = sha256(path.read_bytes()).hexdigest()
        source = sources[key]
        result = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
        sc = bpy.context.scene
        bpy.context.view_layer.update()
        if ("FINISHED" not in result or Path(bpy.data.filepath) != path or bpy.data.is_dirty
                or sc.camera.name != "front" or sc.frame_current != source["frame"][0]):
            raise ValueError("different_scene")
        obj = sc.objects[source["object_name"]]
        got = arrays(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        with np.load(BytesIO(native[key]), allow_pickle=False) as archive:
            if set(got) != set(archive) or any(got[k].tobytes() != archive[k].tobytes() for k in got):
                raise ValueError("different_native_arrays")
        if sha256(path.read_bytes()).hexdigest() != key:
            raise ValueError("changed_copy")
        opened[path.relative_to(root).as_posix()] = key
    with receipt.open("xb") as handle:
        handle.write(json.dumps(opened, sort_keys=True, indent=2).encode("ascii"))
    print("Verified fresh Blender paths", len(opened))


if __name__ == "__main__":
    verify(*(Path(arg).resolve() for arg in sys.argv[sys.argv.index("--")+1:]))
