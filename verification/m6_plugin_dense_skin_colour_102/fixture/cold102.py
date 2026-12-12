"""Independently open a live QA clone or ordinary delivery. Do not load product code."""
from pathlib import Path
import json
import sys

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
OLD=HERE.parents[1]/"m6_plugin_colour_surround_reference_100/fixture"
sys.path.insert(0,str(OLD))
import cold100
import optics099, prepare094, holdout_stage099
import numpy as np
import bpy


def set_size(width):
    assert width in (1024,4096)
    for mod in (prepare094,optics099,holdout_stage099):
        mod.SIZE=width


def measured_layer(skin,*args):
    image=optics099.base_image(skin.data.materials[args[-1]["material_slot"]])
    assert tuple(image.size)==(prepare094.SIZE,prepare094.SIZE)
    switches,result=optics099.validate_colour_copy(skin,*args)
    alpha={}
    pixels=np.empty(prepare094.SIZE**2*4,dtype=np.float32)
    for role,value in (("pre",switches[0].inputs[1]),("post",switches[0].inputs[2])):
        sample=value.links[0].from_node.image
        assert tuple(sample.size)==tuple(image.size)
        sample.pixels.foreach_get(pixels)
        mask=pixels[3::4]
        assert np.all(mask==1.)
        alpha[role]=int(mask.size)
    result["verified_opaque_alpha_channels"]=alpha
    return switches,result


def both(scene,entry,out,label,roles):
    assert set(roles)<=set(("front","oblique"))
    return optics099.same_render(scene,entry,out,label,("front","oblique"))


def audit(job,out,width):
    set_size(width)
    cold100.validate_colour_copy=measured_layer
    cold100.same_render=both
    cold100.audit(Path(job),Path(out))


if __name__=="__main__":
    job,out,width=sys.argv[sys.argv.index("--")+1:]
    audit(job,out,int(width))
