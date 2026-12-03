"""Read one immutable source in an independently started Blender process."""
from pathlib import Path
import sys
from types import ModuleType

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fixtures071 import pin, put, read, verify


def main(job):
    plugin = ModuleType("human_eye_plugin")
    plugin.__path__ = [str(Path(job["repository"])/"human_eye_plugin")]
    sys.modules.setdefault("human_eye_plugin", plugin)
    from human_eye_plugin.local_refine_coarse_eye_native import capture, _subject
    from human_eye_plugin.local_refine_coarse_eye_rank import prepare_eye, rank_prepared

    config = job["config"]
    asset = verify(config["asset"])
    if Path(bpy.data.filepath).resolve() != Path(asset["path"]).resolve():
        raise RuntimeError("Blender opened different source")
    obj = bpy.context.scene.objects[config["object_name"]]
    scene = bpy.context.scene
    scene.frame_set(config["frame"][0], subframe=config["frame"][1])
    if scene.unit_settings.scale_length != config["units_m"]:
        raise RuntimeError("source unit differs from frame registration")
    output = Path(job["output"])
    packet = capture(obj, config)
    inp = packet.pop("rank_input")
    seeds = inp.pop("seeds")
    native = _subject(obj)
    with (output / "ARRAYS.npz").open("xb") as handle:
        np.savez_compressed(handle, **inp, **{x: native[x] for x in ("polygons","loops")})
    put(output / "VISIBILITY.json", {"seeds":seeds, **packet, "actual_asset":asset,
        "object_name":obj.name,"actual_frame":[scene.frame_current,scene.frame_subframe],
        "units_m":scene.unit_settings.scale_length, "source_after_read":pin(bpy.data.filepath),
        "material_slots":[slot.material.name if slot.material else None for slot in obj.material_slots],
        "lights":[[lamp.name,lamp.data.energy,list(lamp.data.color),[list(r) for r in lamp.matrix_world]]
                 for lamp in scene.objects if lamp.type == "LIGHT"],
        "sources":[{"name":item.name,"type":item.type,"hide_render":item.hide_render,
                    "visible":item.visible_get()} for item in scene.objects]})
    if job.get("rule_immediately"):
        put(output / "RULE_BEFORE_TRUTH.json", rank_prepared(prepare_eye({**inp,"seeds":seeds})))


if __name__ == "__main__":
    main(read(sys.argv[sys.argv.index("--")+1]))
