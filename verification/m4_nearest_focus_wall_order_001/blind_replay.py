"""Private held-out trials, using the installed public handler and the exact input pins."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT.parent/"M4-NEAREST-FOCUS-CHANNEL-THROAT-001/review/admin"))
import holdout_run as old
old.HERE=old.runner.HERE=old.checks.HERE=HERE
old.checks.planes=old.check_section_hits
INDEX_SHA="89488a4f49e7705707e76673014bbcc14d91fa366b1d00b0563da1e4497643db"

def frozen():
    path=HERE/"holdout_inputs/INDEX.json"
    assert sha256(path.read_bytes()).hexdigest()==INDEX_SHA
    return old.read(path)

def bind_install(site):
    import importlib
    sys.path.insert(0,str(site.resolve(strict=True)))
    mod=importlib.import_module("human_eye_plugin.observation_focus")
    assert Path(mod.__file__).resolve().is_relative_to(site.resolve())
    return mod

def calibration(site):
    bind_install(site)
    truths=old.read(HERE/"ORDER_TRUTH.json")
    checks={}
    for name,pin in frozen().items():
        if not pin["open"]:
            continue
        data=old.runner.original(name,pin)
        info=truths[name]["best_diagnostic"]
        assert info is not None and info["clear_surface_grid"]>0
        directed=dict(data,clear_direction_world=info["world_direction"])
        dest=HERE/"holdout_runs/CAL"/name
        dest.mkdir(parents=True,exist_ok=False)
        old.runner.calibrate(directed,dest)
        result=old.read(dest/"CALIBRATION.json")
        sample=result["sample"].get("sampled_pixel")
        rc=[sample["row"],sample["column"]] if sample else None
        frame=result["frame"]
        proof=old.checks.verify_frame(dest,data["capture"],frame,"Piece",0,rc)
        assert result["work"]["raster_completed"]==1 and proof["selected_pixels"]==result["sample"]["selected_surface_pixels"]
        checks[name]={"frame":proof,"verified_path":old.check_section_hits(data,frame,rc) if rc else None}
    old.runner.write(HERE/"HOLDOUT_CAL.json",checks)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode",choices=("run","verify","calibrate"))
    cli.add_argument("arm",choices=("A","B","CAL"))
    cli.add_argument("site",type=Path,nargs="?")
    opt=cli.parse_args()
    frozen()
    if opt.mode=="run" and opt.arm in ("A","B"):
        old.run(opt.arm,opt.site)
    elif opt.mode=="verify" and opt.arm in ("A","B"):
        old.checks.cases(opt.arm)
    elif opt.mode=="calibrate" and opt.arm=="CAL":
        calibration(opt.site)
    else:
        cli.error("invalid arm for action")
