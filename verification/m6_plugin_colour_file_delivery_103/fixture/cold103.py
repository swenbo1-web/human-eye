"""Blender-only readback. Reuse 102 optics, measure separate cold phases, decode both full packed branches."""
from pathlib import Path
from hashlib import sha256
from time import perf_counter
import sys
import json

import numpy as np

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_dense_skin_colour_102/fixture"))
import cold102
import optics099
import prepare094

job,out,width=sys.argv[sys.argv.index("--")+1:]
profile=[]
hashes={}


def record(name,start):
    end=perf_counter()
    profile.append(dict(phase=name,elapsed_s=end-start,start_s=start-initial,end_s=end-initial))


def measure(skin,*args):
    start=perf_counter()
    switches,details=cold102.measured_layer(skin,*args)
    assert len(switches)==1
    layer=switches[0]
    for label,index in (("unchanged",1),("activated",2)):
        image=layer.inputs[index].links[0].from_node.image
        actual=prepare094.read_rgb(image)
        hashes[label]=dict(rgb_top_left_sha256=sha256(np.ascontiguousarray(actual[::-1])).hexdigest(),
                           size=list(image.size),packed_sha256=optics099.image_bits(image),
                           colour_space=image.colorspace_settings.name)
    record("native_and_both_full_atlases",start)
    return switches,details


def render(scene,entry,root,label,roles):
    start=perf_counter()
    outputs=cold102.both(scene,entry,root,label,roles)
    record("render_both_"+label,start)
    return outputs


cold102.set_size(int(width))
cold102.cold100.validate_colour_copy=measure
cold102.cold100.same_render=render
initial=perf_counter()
cold102.cold100.audit(Path(job),Path(out))
wall=perf_counter()-initial
with Path(out,"STAGES.json").open("x") as output:
    json.dump({"elapsed_s":wall,"stages":profile,"unallocated_s":wall-sum(row["elapsed_s"] for row in profile),
               "cold_full_atlas":hashes},output,indent=2)
