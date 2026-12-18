"""Bridge the full, unfiltered measured field to the outer proof's volume convention."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,save,pin,ensure_isolated
import gap_replay as g

fb=g.sc.fb
old=fb.volume


def volume(m):
    if not hasattr(m,'original_rows'):
        need(set(m.rows)==set(m.jobs[0].support.tolist()))
        m.original_rows=m.rows
    return old(m)


def install():
    fb.volume=volume


if __name__=='__main__':
    ensure_isolated()
    root=Path(sys.argv[1]).resolve(strict=True)
    failed=root/'prospect/gap_001'
    if not (failed/'FAULT.json').exists():
        save(failed/'FAULT.json',dict(lock=pin(failed/'LOCK.json'),prior_to_solving=True,
             stage='same_caps.optimize / future_bound.caps / volume',
             exception="AttributeError: 'Measured' object has no attribute 'original_rows'",
             repaired_by=pin(Path(__file__))))
    install()
    print(g.run(root,Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
