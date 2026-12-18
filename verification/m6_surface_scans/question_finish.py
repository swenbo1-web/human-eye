"""Check unresolved cases where a discarded equality joined only immobile vertices."""
from fractions import Fraction as F
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import need,pin,read,save,loaded,verify_sources,ensure_isolated
from lattice import Layout
from tie_certificate import hull_witness
from question_cuts import Together
import transition_search as search
import agreement_run as driver
import cones


def relevant_only(m):
    layout=Layout(m)
    fixed=set(m.base)-set(layout.start['remaining'])
    groups=[set(v['ids'])for v in layout.enclosures.values()]
    needed={}
    ignored=[]
    for f in layout.receipt["equality_faces"]:
        tri=set(m.rows[int(f)][0])
        g,=[g for g in groups if tri<=g]
        if g<=fixed:
            ignored.append(int(f))
        else:
            witness=hull_witness(m,int(f))
            need(witness is not None,"unresolved_active_family")
            needed[f]=witness
    return layout,dict(needed=needed,all_fixed=ignored)


def finish(root,dep,part):
    cones.runtime(dep)
    origin=pin(root/'questions01/RESULTS.json')
    need(origin["sha256"]=="5dc4df823f1bb803590a760e52297a515113a5ac4aa9b289825f6cce078eddd6")
    rows=loaded(origin)
    verify_sources(loaded(rows["lock"])["code"])
    dest=root/part
    dest.mkdir()
    answer={}
    for name,p in rows["cases"].items():
        for edge in loaded(p)["unknown"]:
            jobs,_,_=driver.pair(root,*name.split('-'))
            m=Together(jobs,edge)
            layout,review=relevant_only(m)
            cert=search.outer(m,layout=layout)
            out=dict(edge=edge,equalities=review,dual=cert,source=p,
                     status=("excluded" if cert["upper"]["upper_mm"]<=.021 else "unknown"))
            label=name+'-'+'-'.join(map(str,edge))
            answer[label]=save(dest/(label+'.json'),out)
            print(label,out["status"],cert["upper"])
    return save(dest/'RESULTS.json',dict(prior=origin,method=pin(Path(__file__)),cases=answer))


if __name__=='__main__':
    ensure_isolated()
    print(finish(*(Path(v).resolve(strict=True)for v in sys.argv[1:3]),sys.argv[3]))
