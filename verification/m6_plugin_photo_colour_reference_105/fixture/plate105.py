"""Validate both occluders and the separate shared user on the frozen estimate's actual material support."""
from pathlib import Path
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from context105 import FIX, HERE, ROOT, folder, save, read, pin, exact


def execute(job,output):
    sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_linear_colour_support_104/fixture"))
    from controls104 import inspect
    import footprint102 as fp
    regs=read(job)
    output.mkdir()
    fp.SIZE=4096
    ref=read(exact(regs["source"]))["cases"]["texture"]
    main=read(exact(regs["support"]))
    assert len(main["ordered_proposals"])==len(main["accepted_rows"])
    book={"Linear":{"registration":ref,"parts":main["pieces"],"owners":[
        {"top_left":[x,fp.SIZE-1-y]} for x,y,*_ in main["ordered_proposals"]]}}
    for name in ("shared","foreground","extra"):
        case="foreground" if name=="extra" else name
        source=read(exact(regs["extra" if name=="extra" else "controls"]))["cases"][case]
        evidence=inspect(case,source,book)
        save(output/(name+".json"),evidence)
        print(name,evidence["blocked_linear"],flush=True)


if __name__=="__main__":
    if "--" in sys.argv:
        execute(*map(Path,sys.argv[sys.argv.index("--")+1:]))
    else:
        from spawn105 import run
        out=folder(sys.argv[1])
        job=out/"JOB.json"
        save(job,dict(source=pin(ROOT/"source/PUBLIC_002.json"),extra=pin(ROOT/"source/CONTROL_EXTRA.json"),
                      controls=pin(ROOT/"source/CONTROLS.json"),support=pin(FIX/"F_artec_001/OUTPUT/NATIVE_SUPPORT.json")))
        run(out,job,"plate105.py")
