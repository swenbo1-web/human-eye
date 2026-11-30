"""Re-render the frozen follow-up's four identities via 018's native observer."""

from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import sys

import bpy

START=sys.argv.index("--")
job=Path(sys.argv[START+1]).resolve()
private=job.parent.parent
owned=private.parent
qualified=json.loads((private/"QUALIFIED.json").read_bytes())
rows=json.loads(Path(qualified["public"]["path"]).read_bytes())["slots"]
role=sys.argv[START+2] if len(sys.argv)>START+2 else 'light_only'
light=next(r for r in rows if qualified["slot_truth"][r["id"]]==role)
path=Path(bpy.data.filepath).resolve(strict=True)
assert path==Path(light["current_blend"]["path"])
assert sha256(path.read_bytes()).hexdigest()==light["current_blend"]["sha256"]
observer_file=Path(__file__).resolve().parents[3]/"m6_plugin_eye_cause_018"/"observe"/"native.py"
name="richie_frozen_018_observer"
sys.dont_write_bytecode=True
spec=importlib.util.spec_from_file_location(name,observer_file)
native=importlib.util.module_from_spec(spec)
spec.loader.exec_module(native)
native.ROOT=owned
bpy.context.preferences.filepaths.use_auto_save_temporary_files=False
config=dict(input_blend=str(path),reference_blend=light["reference_blend"]["path"],blender_pid=os.getpid(),
            atoms=["surface","normals","appearance","lighting"],
            registration={key:light[key] for key in ("camera","pixels","subject_name","reference_subject_name","principal_anchor") if key in light})
with job.open("x",encoding="utf8") as out:
    json.dump(config,out,indent=2)
native.run(job)
