"""Check independent reload comparisons using a deliberately ineffective new layer."""
from pathlib import Path
import sys

import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from score096 import ENABLED, LAYER

source, target = map(Path, sys.argv[sys.argv.index("--") + 1:])
bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False)
actor = bpy.context.scene.objects["SKM_Richie.001"]
key = actor.shape_key_add(name=LAYER, from_mix=False)
actor[ENABLED] = 1.
expr = key.driver_add("value").driver
expr.type = "SCRIPTED"
expr.expression = "enabled"
var = expr.variables.new()
var.name = "enabled"
var.type = "SINGLE_PROP"
var.targets[0].id = actor
var.targets[0].data_path = f'["{ENABLED}"]'
bpy.context.scene.frame_set(49)
assert not target.exists()
assert bpy.ops.wm.save_as_mainfile(filepath=str(target), compress=True) == {"FINISHED"}

