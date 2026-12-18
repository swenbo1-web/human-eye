"""After the first rounded all-sites request failed the original active-set threshold.

Restrict the stronger-information diagnostic to a subset of the support.
Only a positive construction on that superset of uncertainties is admissible
as evidence for the expanded scope. A negative does not carry over.
"""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,ensure_isolated,save,loaded,pin,verify_sources
import information as inf


def full(jobs,truth):
    mp=inf.mp
    lower=np.minimum.reduce([j.sign*(np.rint(j.target[:,2]*mp.PERIOD)/mp.PERIOD-j.xyz[:,2])*1000
                             for j in truth])
    all_ids=np.flatnonzero(jobs[0].moving&(lower>.021)).tolist()
    need(set(inf.choices(jobs))<=set(all_ids))
    return all_ids


def corrected(jobs,truth,scope):
    if scope!='whole':
        return original(jobs,truth,scope)
    keep=full(jobs,truth)
    center=inf.read_at(jobs,truth,keep)
    return keep,inf.rt.fr.reading(center,keep,inf.rt.R)


original=inf.ranges

if __name__=='__main__':
    ensure_isolated()
    base=Path(sys.argv[1]).resolve(strict=True)
    prior=pin(base/'museum/limit_001/LOCK.json')
    verify_sources(loaded(prior)['methods'])
    save(base/'museum/limit_001/HALT.json',dict(earlier=prior,updated=pin(Path(__file__)),
       reason="First whole rounded center made a fixed boundary height ineligible at .021. No changed license.",
       rule="Retain wide interval on all unregistered or newly ambiguous points. Negative not conclusive there."))
    inf.ranges=corrected
    print(inf.run(base,Path(sys.argv[2]).resolve(strict=True),'limit_002'))
