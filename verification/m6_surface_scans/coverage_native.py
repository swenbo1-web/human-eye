"""Build the three designated measurements from the mathematical evidence."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import verify_coverage as vc
import density_native as dn
from refine_native import NAMED
from coverage_run import rs,b,ms
from paths import save,read,pin,hashed,ensure_isolated,need,HERE,sources_lock,verify_sources


def run(root,label):
    out=root/label
    need(out.resolve().parent==root)
    out.mkdir()
    book=ms.io.unbox(HERE/'coverage.json.gz',vc.DIGEST)
    audit=read(root/'COVERAGE_RECHECK.json')
    need(audit['proof']==vc.DIGEST)
    files=sources_lock([HERE/s for s in ['coverage_native.py','verify_coverage.py',
                          'density_host.py','density_native.py','native_probe.py']])
    verify_sources(book['methods'])
    contract=save(out/'PLAN.json',dict(method=vc.DIGEST,inputs=NAMED,sources=files))
    blender=read(root/'runtime/DEPLOY.json')['blender']
    src={r[0]:r for r in ms.cases()}
    results={}
    for name in NAMED:
        row=src[name]
        rec=book['cases'][name]
        need(vc.inspect(row,rec)==audit['results'][name])
        r=rs.assemble(row)
        board=b.Board(r)
        keep,T,parent,hits,loss=board.emit(rec['plan']['sets']['joint'])
        need(loss==0 and hits==rec['score']['joint']['covered'])
        xyz=r.base[keep]
        key=xyz.astype('<f4')
        key[:,2]=r.key[keep]
        P=r.P[keep]
        control=r.j.protected[P].any(1)
        results[name]=dn.submit(blender,out/name,name,name+'-balanced',T,P,xyz,key,control,r.y[keep],contract)
        print(name,hits,results[name]['tested'],flush=True)
    verify_sources(files)
    print(save(out/'SUMMARY.json',dict(plan=contract,records=results)))


if __name__=='__main__':
    ensure_isolated()
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
