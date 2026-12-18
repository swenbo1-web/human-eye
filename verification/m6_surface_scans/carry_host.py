"""Render the half-area study files, switching the real relative key off and on.

The private process opens the input afresh for each role. The operator has
already verified the input hashes, coordinates and topology. No save.
"""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,loaded,pin
import mixed_host as h


def main(src,digest):
    p=pin(src)
    need(p['sha256']==digest)
    spec=loaded(p)
    roles=iter(spec['files'].items())
    setup=h.dl.setup
    start=h.probe.start
    def load(asset):
        role,expected=next(roles)
        need(asset==expected)
        obj=start(asset)
        keys=obj.data.shape_keys.key_blocks
        need(len(keys)==2 and keys[1].value==1. and keys[1].name.startswith('Research / '))
        need(role in ('before','after','repeat','goal'))
        if role in ('before','repeat'):
            keys[1].value=0.
        need(h.probe.stamps(h.probe.info(obj))==spec['stamps'][role])
        return obj
    def with_slot(obj,samples):
        import bpy
        need(len(obj.material_slots)==0)
        obj.data.materials.append(bpy.data.materials.new('Study slot'))
        return setup(obj,samples)
    h.probe.start=load
    h.dl.setup=with_slot
    h.emit(src,digest)
    need(next(roles,None)is None)


if __name__=='__main__':
    src,digest=sys.argv[sys.argv.index('--')+1:]
    main(Path(src).resolve(strict=True),digest)
