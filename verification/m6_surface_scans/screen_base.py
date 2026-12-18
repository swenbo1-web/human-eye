"""Development diagnostic for P. No true targets or measured heights are inputs here."""
from pathlib import Path
from collections import Counter
import time,sys,traceback
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import HERE,pin,save,need,ensure_isolated,sources_lock,verify_sources
import proof_io as io
import prospect_protocol as pc
import prospect_check as ck
import future_bound as fb
import pack


def run(root,dep,name):
    need(name.startswith('screen_')and Path(name).name==name)
    catalog=io.unbox(HERE/'prospect.json.gz',ck.CHARTS)
    fb.cones.runtime(dep)
    folder=root/'prospect'/name
    folder.mkdir()
    files=sources_lock(list(HERE.glob('*.py')))
    lock=save(folder/'LOCK.json',dict(catalog=ck.CHARTS,code=files,names=catalog['ordered'],
                                      stage='after P reveal, standalone only nominal',time_ns=time.time_ns()))
    records={}
    for k in catalog['ordered']:
        j=pc.job(catalog,k)
        try:
            item=fb.bound(j,{},pc.window(j))
            print(k,item['bound']['upper_mm'],flush=True)
        except Exception:
            item=dict(problem=traceback.format_exc())
            print(k,item['problem'][-150:],flush=True)
        save(folder/(k+'.json'),item)
        records[k]=item
    verify_sources(files)
    pack.export(folder/'screen.json.gz',dict(schema=1,units='metres',methods=lock,catalog=ck.CHARTS,cases=records))
    return pin(folder/'screen.json.gz')


if __name__=='__main__':
    ensure_isolated()
    print(run(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True),sys.argv[3]))
