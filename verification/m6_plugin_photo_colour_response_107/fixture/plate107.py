"""Read controlled extra-mesh support independently of the product."""
from pathlib import Path
import sys

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from context107 import FIX, HERE, ROOT, BASE, PRIOR, folder, save, read, pin, exact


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
    for name,stamp in regs["checks"].items():
        case="shared" if name=="shared" else "foreground"
        source=read(exact(stamp))["cases"][case]
        evidence=inspect(case,source,book)
        save(output/(name+".json"),evidence)
        print(name,evidence["blocked_linear"],flush=True)


if __name__=="__main__":
    if "--" in sys.argv:
        execute(*map(Path,sys.argv[sys.argv.index("--")+1:]))
    else:
        from spawn107 import run
        from seal107 import verified
        seal=verified(sys.argv[1],sys.argv[4] if len(sys.argv)>4 else "SCORING_LOCK.json")
        out=folder(sys.argv[2])
        job=out/"JOB.json"
        support=(FIX/sys.argv[3]/"OUTPUT/NATIVE_SUPPORT.json").resolve(strict=True)
        assert support.is_relative_to(FIX)
        checks={"shared":pin(BASE/"source/CONTROLS.json"),"foreground":pin(BASE/"source/CONTROLS.json"),
                "prior_extra":pin(BASE/"source/CONTROL_EXTRA.json")}
        checks["previous_rim"]=pin(PRIOR/"source/CONTROL_EXTRA.json")
        if (ROOT/"source/CONTROL_EXTRA.json").is_file():
            checks["extra"]=pin(ROOT/"source/CONTROL_EXTRA.json")
        save(job,dict(score_lock=seal,source=pin(BASE/"source/PUBLIC_002.json"),checks=checks,support=pin(support)))
        run(out,job,"plate107.py")
