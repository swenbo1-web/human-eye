"""Post hoc P study. First screen from public priors, then only after specific earlier calls."""
from pathlib import Path
from collections import Counter
import sys,time,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,need,ensure_isolated,sources_lock,verify_sources
import proof_io as io
import prospect_protocol as pc
import prospect_check as ck
import screening as sn
import pack


def launch(root,dep,folder,keyfile,n,source=None,method=sn.run):
    need(folder.startswith('screen_')and Path(folder).name==folder)
    chart=io.unbox(HERE/'prospect.json.gz',ck.CHARTS)
    pc.ps.rt.cones.runtime(dep)
    path=root/'prospect'/folder
    path.mkdir()
    files=sources_lock(list(HERE.glob('*.py')))
    inputs=source if source else {k:{} for k in chart['ordered']}
    lock=save(path/'LOCK.json',dict(catalog=ck.CHARTS,code=files,assignments=inputs,
                     directions=n,stage='after P reveal, development only',time_ns=time.time_ns()))
    records={}
    for name,r in inputs.items():
        k=name.split('_')[0]
        j=pc.job(chart,k)
        try:
            angles=method(j,r,pc.window(j),n)
            print(name,angles['upper_mm'],flush=True)
        except Exception:
            angles=dict(error=traceback.format_exc())
            print(name,angles['error'][-250:],flush=True)
        save(path/(name+'.json'),angles)
        records[name]=angles
    verify_sources(files)
    pack.export(path/keyfile,dict(schema=1,units='metres',lock=lock['sha256'],
                                  catalog=ck.CHARTS,prices=records,directions=n))
    print(pin(path/keyfile))
    return records


if __name__=='__main__':
    ensure_isolated()
    launch(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),
           sys.argv[3],sys.argv[4],int(sys.argv[5]))
