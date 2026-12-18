"""Blender operation on copies of explicitly simulated targets. No profile tools."""
from pathlib import Path
import os,sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paths import pin,loaded,save,read,need
import response_host as host


def build(out,request):
    cases={}
    for k,r in request['jobs'].items():
        need(Path(k).name==k and k.endswith(('-base','-smooth','-split')))
        path=out/k
        path.mkdir()
        need(len(r['inputs'])==len(r['height'])==1)
        host.make(path,dict(cases=dict(U00=r['height']),eligible=r['nodes'],references=r['inputs']))
        files=read(path/'SOURCES.json')['U00']
        need(len(files)==1)
        cases[k]=files[0]
    save(out/'ISSUED.json',dict(pid=os.getpid(),cases=cases))


if __name__=='__main__':
    p,d=sys.argv[sys.argv.index('--')+1:]
    ref=pin(p)
    folder=Path(ref['path']).parent
    need(ref['sha256']==d and folder.name=='response_prospect')
    build(folder,loaded(ref))
