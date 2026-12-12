"""104 same camera and permission. Stage only the two unchanged Closest regressions."""
from pathlib import Path
import sys

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(VERIFY/'m6_plugin_colour_file_delivery_103/engineering'))
from stage103 import PUBLIC as PRIOR, ROOT as LAST, source_pins, legacy, host, colour, old, ensure, pin, put, read
from ordinary103 import Calls, scene_read, photo

ROOT = LAST.with_name('M6-PLUGIN-LINEAR-COLOUR-SUPPORT-104')
ENG = ROOT/'engineering'
PUBLIC = ROOT/'source/PUBLIC.json'
CONTROL = ROOT/'source/CONTROLS.json'
CLOSEST = ENG/'inputs/PUBLIC.json'
A = '44c9035ea0961526dd1de1f2012d684bcf97afce'
BOXES = dict(box=dict(x1=930,y1=500,x2=1080,y2=660),
             lee_box=dict(x1=965,y1=570,x2=1065,y2=645))


def stage():
    earlier = read(PRIOR)
    current = {k:earlier[k] for k in ('box','lee_box')}
    evidence = []
    for family in ('cases','lee'):
        current[family] = {}
        for name, original in earlier[family].items():
            leaf = CLOSEST.parent/family/name
            ensure(leaf.resolve().is_relative_to(ROOT.resolve()), 'Out of scope copy')
            copy = old.old.copy_registration(original,leaf)
            ensure(copy['texel_interpolation']=='Closest', 'Expected 103 sampler')
            for src, dst in zip(source_pins(original),source_pins(copy),strict=True):
                target=Path(dst["path"])
                ensure(target.stat().st_nlink==1 and not target.samefile(src["path"])
                       and src["sha256"]==dst["sha256"], 'Unexpected alias or copy')
                evidence.append(dict(prior=src,copy=dst))
            current[family][name]=copy
    if not CLOSEST.is_file():
        put(CLOSEST,current)
        put(CLOSEST.with_name('COPIES.json'),dict(prior=pin(PRIOR),files=evidence))
    ensure(read(CLOSEST)==current,'Unexpected change')
    print(pin(CLOSEST))


if __name__=='__main__':
    stage()
