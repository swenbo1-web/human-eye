"""Score a regular 102 close-up in a separate process using only pinned source and cold file."""
from argparse import ArgumentParser
from pathlib import Path
import inspect
import sys

sys.dont_write_bytecode=True
from check102 import ROOT, FIX, HERE, run as spawn
OLD=HERE.parents[1]/"m6_plugin_colour_surround_reference_100/fixture"
sys.path.insert(0,str(OLD))
import readback100 as cold
import formal100 as app
from freeze100 import exact,pin,read,rgb,save

PREV=ROOT.with_name("M6-PLUGIN-COLOUR-PROTECTION-CHOICE-101")
PUBLIC=ROOT/"engineering/inputs/PUBLIC.json"
LEE=PREV.with_name("M6-PLUGIN-COLOUR-SURROUND-REFERENCE-100")/"fixture/release_001/PUBLIC.json"
assert pin(LEE)["sha256"]=="c9433ac647a0ef1b2560b7105f8ec83a941124bdb50a44c3171ce10b8c9b80d4"


def score(slot,folder,prepared,width):
    # All tests of real photos, readback and predictions are the same as the prior cycle.
    # Convert y with the actual atlas dimension. Foreground uses its own optical reference.
    src=inspect.getsource(cold.assess)
    assert src.count("1023-y")==1 and src.count('prepared["case"]!="shared"')==2
    src=src.replace("1023-y",f"{width-1}-y").replace('prepared["case"]!="shared"','prepared["case"]=="texture"')
    context=dict(vars(cold))
    exec(compile(src,"readback100.assess","exec"),context)
    context["assess"](slot,folder,prepared)


def run(leaf,label,score_only=False,lee=False):
    slot=(ROOT/leaf).resolve(strict=True)
    folder=(FIX/label).resolve()
    assert folder.parent==FIX
    registration=LEE if lee else PUBLIC
    width=1024 if lee else 4096
    def public_read(path):
        return read(registration if path==FIX/"release_001/PUBLIC.json" else path)
    cold.read=app.read=public_read
    cold.ROOT=app.ROOT=ROOT
    if slot.is_relative_to(ROOT/"engineering"):
        prepared=cold.ordinary(slot)
    else:
        assert slot.is_relative_to(ROOT/"consumer")
        prepared=app.capture(slot)
    if not score_only:
        job=cold.job_at(slot,prepared)
        folder.mkdir()
        request=folder/"JOB.json"
        save(request,job)
        spawn(folder,HERE/"cold102.py",[request,folder/"OUTPUT",width])
    if not (folder/"SOURCES.json").exists():
        save(folder/"SOURCES.json",{"ordinary":prepared["ordinary_result"],"registration":pin(registration),
            "wire":prepared.get("raw_records"),"atlas_width":width,"code":[pin(p) for p in (
            HERE/"cold102.py",HERE/"oracle102.py",HERE/"check102.py",OLD/"cold100.py",OLD/"readback100.py",
            OLD/"formal100.py",OLD/"score100.py",OLD/"compare100.py",OLD/"causal100.py",OLD/"render100.py",
            HERE.parents[1]/"m6_plugin_selected_colour_footprint_099/fixture/optics099.py",
            HERE.parents[1]/"m6_plugin_skin_appearance_layer_094/fixture/prepare094.py")]})
    score(slot,folder,prepared,width)


if __name__=="__main__":
    cli=ArgumentParser()
    cli.add_argument("leaf")
    cli.add_argument("label")
    cli.add_argument("--score-only",action="store_true")
    cli.add_argument("--lee",action="store_true")
    args=cli.parse_args()
    run(**vars(args))
