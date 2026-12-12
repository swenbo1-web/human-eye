"""Independent native Blender readback from the actual ordinary Blender or App output."""
from argparse import ArgumentParser
from pathlib import Path
import sys
sys.dont_write_bytecode=True
from context104 import (ARCHIVE,ROOT,FIX,PUBLIC,HERE,OLDER,app,cold,pin,read,save,exact,rgb,decode)
from spawn104 import run as spawn
import oracle102


def attach(character,slot):
    manifest=PUBLIC
    if slot.name in ('shared','foreground'):
        manifest=ROOT/'source/CONTROLS.json'
    if 'closest' in slot.parent.name:
        manifest=ROOT/'engineering/inputs/PUBLIC.json'
    branches=read(manifest)
    registration=branches[{'artec':'cases','lee':'lee'}[character]]
    case=slot.name if slot.name in ('shared','foreground') else 'texture'
    entry=registration[case]
    if 'reduced' in slot.parent.name:
        actual=read(slot/'ARMED.json')['local_refine']['skin_appearance']['writable_polygons']
        assert set(actual)<set(entry['writable_faces'])
        entry['writable_faces']=actual
    def local(path):
        return {"cases":registration} if path==FIX/"release_001/PUBLIC.json" else read(path)
    cold.ROOT=app.ROOT=ROOT
    cold.read=app.read=local
    return manifest,entry.get('texel_interpolation','Closest')


def record(slot):
    if slot.is_relative_to(ROOT/"engineering"):
        return cold.ordinary(slot)
    assert slot.is_relative_to(ROOT/"consumer")
    return app.capture(slot)


def execute(character,leaf,label,score_only=False):
    slot=(ROOT/leaf).resolve(strict=True)
    folder=(FIX/label).resolve()
    assert folder.parent==FIX
    manifest,sampler=attach(character,slot)
    prepared=record(slot)
    width=ARCHIVE[character][3]
    if not score_only:
        job=cold.job_at(slot,prepared)
        folder.mkdir()
        save(folder/"JOB.json",job)
        save(folder/"SOURCES.json",{"ordinary":prepared["ordinary_result"],"registration":pin(manifest),
             "wire":prepared.get("raw_records"),"atlas_width":width,"source_id":character,"sampler":sampler,
             "QA_code":[pin(path) for path in (HERE/"cold104.py",HERE/"context104.py",HERE/"oracle104.py",
                 HERE/"spawn104.py",OLDER/"oracle102.py",OLDER/"cold102.py",Path(cold.__file__),Path(app.__file__))]})
        spawn(folder,folder/"JOB.json",width,sampler)
    oracle102.score(slot,folder,prepared,width)


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("character",choices=list(ARCHIVE))
    parser.add_argument("leaf")
    parser.add_argument("label")
    parser.add_argument("--score-only",action="store_true")
    execute(**vars(parser.parse_args()))
