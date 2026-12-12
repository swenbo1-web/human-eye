"""Run the pinned 101 product on the original full Artec fixture, with no loading adaptations."""
from pathlib import Path
from functools import partial
import sys

VERIFY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VERIFY/'m6_plugin_colour_protection_choice_101/engineering'))
import ordinary101 as legacy
from ordinary101 import host, colour, old, read, put, pin, ensure

ROOT = legacy.ROOT.with_name('M6-PLUGIN-DENSE-SKIN-COLOUR-102')
PUBLIC = ROOT / 'source/primary_001/PUBLIC.json'
BASE = '144c8cc57dbdebe6d6ad38fcdd9634f6c7308291'
BOX = dict(x1=970, y1=538, x2=1032, y2=601)


def full_frame(source):
    # The 094 apparatus uses the coarse_boxes field for a legacy visual option.
    # This experiment has two complete cameras and no caller framing hints.
    return {**source, 'coarse_boxes': {view: dict(x1=0, y1=0, x2=1440, y2=1440)
                                       for view in ('front', 'oblique')}}


def stock(generation):
    entries = read(PUBLIC)['cases']
    src = full_frame(entries['texture'])
    lane = host.lee_lane(src)
    config = colour.arm(lane, src, colour.visible_reference(entries['healthy'], 'same-side-source'))
    package = old.old.export(BASE, ROOT/'product_A/PRODUCT.json')
    host.ROOT = ROOT
    result = host.run(generation,'texture', package, lane, partial(old.propose,box=BOX,action='read'),
                      candidate=config, product_commit=BASE)
    print(str(result.get('exception',''))[-600:])


if __name__ == '__main__':
    stock(sys.argv[1])
