"""Run c06 native write, independent read, single render or 016 probe batch."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "m6_local_reference_016")]

import blender_common
import blender_edit
import blender_read
import blender_render
import probe_worker

# Archive workers are read-only. Their validated output sandbox is this cycle.
blender_common.HERE = HERE


if __name__ == "__main__":
    job = Path(sys.argv[sys.argv.index("--") + 2])
    operation = json.loads(job.read_bytes())["dispatch"]
    {"write": blender_edit.main, "read": blender_read.main,
     "render": blender_render.main, "probes": probe_worker.main}[operation]()
