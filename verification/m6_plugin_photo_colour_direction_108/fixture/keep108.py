"""Closure addendum. Only strengthens the local keep list for same-slot first images."""
from pathlib import Path
import sys

sys.dont_write_bytecode=True
import cleanup108 as restricted
from context108 import ROOT, pin

def stronger(root,files):
    args=restricted.assemble(root,files)
    available=set(files)
    kept=set(args.keep)
    for audit in sorted(p for p in files if p.name=="direction-audit.json" and p.is_relative_to(ROOT/"engineering")):
        assert audit.parent.parent.name==".local_refine_views"
        slot=audit.parents[3]
        kept.add(audit)
        local=[p for p in kept if p.suffix==".png" and p.is_relative_to(slot)]
        hashes={pin(p)["sha256"] for p in local}
        for key in ("front","target_angle"):
            frame=audit.parent/"candidate"/(key+".png")
            if frame not in available:
                # A failed attempt may have left no initial image. Keep all existing frames.
                kept.update(p for p in files if p.is_relative_to(audit.parent) and p.suffix==".png")
                print(slot.name,key,"first frame missing at plan time; preserving all nearby images")
                continue
            digest=pin(frame)["sha256"]
            if digest not in hashes:
                kept.add(frame)
                hashes.add(digest)
                print("Retained same-slot source",frame,digest)
    assert set(args.keep)<=kept
    args.keep=sorted(kept)
    return args

if __name__=="__main__":
    if sys.argv[1:]!=["plan"]:
        raise SystemExit("This addendum only creates a proposed plan, never applies one.")
    restricted.previous.source_inputs=stronger
    restricted.main()
