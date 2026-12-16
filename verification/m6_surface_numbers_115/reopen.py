"""Cold-read the generated workspaces only. Run with --factory-startup --disable-autoexec."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_m6_reference_observation_112"))
from capture import arrays


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def checked(root, reference):
    p = Path(reference["path"]).resolve(strict=True)
    require(p.is_relative_to(root) and p.is_file(), "outside_owned_root")
    raw = p.read_bytes()
    require(sha256(raw).hexdigest() == reference["sha256"] and len(raw) == reference["bytes"], "changed")
    return p


def run(path, digest, output):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest and not output.exists(), "cold_plan")
    spec = json.loads(raw)
    root = Path(spec["root"]).resolve(strict=True)
    bpy.context.preferences.filepaths.use_auto_save_temporary_files = False
    results = []
    for key, pair in spec["cases"].items():
        source = checked(root,pair["source"])
        expect = checked(root,pair["native"])
        require(source.suffix == ".blend" and source.stem.lower() == "input", "unexpected_input")
        status = bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
        require("FINISHED" in status and not bpy.data.is_dirty, "open")
        sc = bpy.context.scene
        obj = sc.objects["Registered surface"]
        mesh = arrays(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        with np.load(expect, allow_pickle=False) as z:
            require(set(z.files) == set(mesh) and all(
                a.dtype == z[k].dtype and a.shape == z[k].shape and a.tobytes() == z[k].tobytes()
                for k,a in mesh.items()), "array_mismatch")
        require(sc.camera.name == "front" and (sc.frame_current,sc.frame_subframe) == (1,0.)
                and not obj.data.shape_keys and not bpy.data.is_dirty, "different_state")
        checked(root,pair["source"])
        results.append(dict(key=key,hash=pair["source"]["sha256"],arrays=len(mesh),
                            vertices=len(mesh["world"]),faces=len(mesh["triangles"])))
    with output.open("xb") as stream:
        stream.write(json.dumps(dict(cases=results,pid=os.getpid(),writes=0), sort_keys=True).encode("utf8"))


if __name__ == "__main__":
    plan, key, out = sys.argv[sys.argv.index("--")+1:]
    run(Path(plan),key,Path(out))
