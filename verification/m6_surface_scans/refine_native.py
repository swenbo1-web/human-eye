"""Stage only the preannounced research charts. Never take live files."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import refine_select as rs
import density_native as dn
import several as ms
import numpy as np
from paths import HERE,read,save,pin,need,sources_lock,verify_sources,ensure_isolated

FILE='d2755aa79da83479220d5d5bdbadeb23e19c51a55a436ceeac5c45680089d6a8'
NAMED=('P180v-smooth','X382v-base','X282v-base')


def run(root,sub):
    out=root/sub
    need(out.resolve().parent==root)
    out.mkdir()
    book=ms.io.unbox(HERE/'refinement.json.gz',FILE)
    verify_sources(book['methods'])
    binary=read(root/'runtime/DEPLOY.json')['blender']
    cases={row[0]:row for row in ms.cases()}
    hashes=sources_lock([HERE/q for q in ['refine_native.py','density_native.py','density_host.py','native_probe.py']])
    order=save(out/'PLAN.json',dict(proof=FILE,subjects=NAMED,methods=hashes))
    answer={}
    for k in NAMED:
        row=cases[k]
        R=rs.assemble(row)
        report=book['cases'][k]
        data=report['selection']
        need(rs.product(row,R,data)==report['actual'])
        keep,t,parents,raw=rs.emit(R,data)
        z=R.base[keep]
        v=z.astype('f')
        v[:,2]=R.key[keep]
        p=R.P[keep]
        locked=R.j.protected[p].any(1)
        answer[k]=dn.submit(binary,out/k,k,k+'-selected',t,p,z,v,locked,R.y[keep],order)
        info=answer[k]
        print(k,info['held'],info['loops'],info['tested'],flush=True)
    verify_sources(hashes)
    print(save(out/'SUMMARY.json',dict(order=order,cases=answer)))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
